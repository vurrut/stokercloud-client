"""Async client for the StokerCloud v16 API (the one behind v16.stokercloud.dk).

Only the authenticated (user + password) flow is supported: it yields a token
with ``credentials == "full"`` which can both read and write.

API notes (reverse engineered from the v16 web app):

* ``POST dataout2/login.php?user=..&password=..`` ->
  ``{"status":0,"credentials":"full","token":"..."}`` or
  ``{"status":1,"message":"Bad user or bad password"}``.
* ``GET dataout2/controllerdata2.php?screen=..&token=..`` -> live data.
  An invalid/expired token does **not** return 401: it returns HTTP 200 with a
  demo installation's data and ``weatherdata[0].value == "tokenexpired"``.
* ``POST dataout2/updatevalue.php?menu=<id>&name=<id>&token=..&value=..`` ->
  ``{"status":"0","onlineandsaved":1,...}``; a read-only token gets
  ``{"status":"1","message":"Bad user or password"}``.
* ``GET dataout2/getmenudata.php?menu=boiler&token=..`` -> setting values with
  their min/max, e.g. ``{"boiler.temp":{"min":0,"max":85,"val":"70"}}``.
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import logging
from typing import Any, Optional

import aiohttp

from .controller_data import ControllerData

logger = logging.getLogger(__name__)

DEFAULT_BASE_URL = "https://stokercloud.dk/v16bckbeta/dataout2"
DEFAULT_TIMEOUT = 30

# Same screen layout the web app requests by default; it controls which
# boilerdata/hopperdata/weatherdata ids are returned.
DEFAULT_SCREEN = (
    "b1,4,b2,5,b3,17,b4,6,b5,12,b6,14,b7,15,b8,16,b9,9,b10,7,"
    "d1,3,d2,4,d3,4,d4,0,d5,0,d6,0,d7,0,d8,0,d9,0,d10,0,"
    "h1,2,h2,3,h3,4,h4,7,h5,8,h6,1,h7,0,h8,0,h9,0,h10,0,"
    "w1,2,w2,3,w3,9,w4,4,w5,5"
)

BOILER_TEMP = "boiler.temp"
DHW_TEMP = "hot_water.temp"
CONTROLLER_START = "misc.start"
CONTROLLER_STOP = "misc.stop"
RESET_ALARM = "misc.resetalarm"


class StokerCloudError(Exception):
    """Base exception for Stokercloud client."""


class StokerCloudAuthError(StokerCloudError):
    """Wrong credentials or the account has no write access."""


class StokerCloudConnectionError(StokerCloudError):
    """Network / server problem."""


class StokerCloudWriteError(StokerCloudError):
    """The controller rejected or did not confirm a write."""


class _TokenExpired(Exception):
    pass


def _is_token_expired(data: Any) -> bool:
    if not isinstance(data, dict):
        return False
    weather = data.get("weatherdata")
    if isinstance(weather, list) and weather and isinstance(weather[0], dict):
        return weather[0].get("value") == "tokenexpired"
    return False


class Client:
    """Client for the StokerCloud v16 API."""

    def __init__(
        self,
        username: str,
        session: Optional[aiohttp.ClientSession] = None,
        password: Optional[str] = None,
        *,
        base_url: str = DEFAULT_BASE_URL,
        screen: str = DEFAULT_SCREEN,
        timeout: int = DEFAULT_TIMEOUT,
    ):
        if not password:
            raise StokerCloudAuthError("A password is required")
        self._username = username
        self._password = password
        self._session = session
        self._own_session = False
        self._base_url = base_url.rstrip("/")
        self._screen = screen
        self._timeout = aiohttp.ClientTimeout(total=timeout)
        self._token: Optional[str] = None
        self._credentials: Optional[str] = None
        self._login_lock = asyncio.Lock()
        self._controller_data: Optional[ControllerData] = None

    # ------------------------------------------------------------------ http
    async def _ensure_session(self) -> aiohttp.ClientSession:
        if self._session is None:
            self._session = aiohttp.ClientSession()
            self._own_session = True
        return self._session

    async def _request(self, method: str, endpoint: str, params: dict[str, Any]) -> Any:
        session = await self._ensure_session()
        url = f"{self._base_url}/{endpoint}"
        headers = None
        if method == "POST":
            headers = {"Content-Type": "application/x-www-form-urlencoded; charset=UTF-8"}
        try:
            async with session.request(
                method, url, params=params, headers=headers, timeout=self._timeout
            ) as resp:
                resp.raise_for_status()
                text = await resp.text()
        except aiohttp.ClientError as err:
            raise StokerCloudConnectionError(f"{endpoint}: {err}") from err
        except asyncio.TimeoutError as err:
            raise StokerCloudConnectionError(f"{endpoint}: timeout") from err
        if not text.strip():
            return {}
        try:
            import json

            return json.loads(text)
        except ValueError as err:
            raise StokerCloudConnectionError(
                f"{endpoint}: invalid JSON response: {text[:200]!r}"
            ) from err

    # ------------------------------------------------------------------ auth
    async def authenticate(self) -> str:
        """Log in with user + password and return the token.

        Raises :class:`StokerCloudAuthError` for bad credentials or when the
        account does not get ``full`` (write) credentials.
        """
        data = await self._request(
            "POST", "login.php", {"user": self._username, "password": self._password}
        )
        if not isinstance(data, dict) or str(data.get("status")) != "0" or not data.get("token"):
            message = data.get("message") if isinstance(data, dict) else data
            raise StokerCloudAuthError(f"Login failed: {message}")
        if data.get("credentials") != "full":
            raise StokerCloudAuthError(
                f"Login returned '{data.get('credentials')}' credentials, expected 'full'"
            )
        self._token = data["token"]
        self._credentials = data["credentials"]
        logger.debug("Authenticated %s (credentials=%s)", self._username, self._credentials)
        return self._token

    async def _ensure_token(self) -> str:
        if self._token is None:
            async with self._login_lock:
                if self._token is None:
                    await self.authenticate()
        assert self._token is not None
        return self._token

    async def _relogin(self, stale_token: Optional[str]) -> None:
        async with self._login_lock:
            # Another coroutine may already have refreshed it
            if self._token == stale_token:
                self._token = None
                await self.authenticate()

    async def _call(self, method: str, endpoint: str, params: dict[str, Any], check) -> Any:
        """Do an authenticated call, re-logging in once if the token expired."""
        for attempt in range(2):
            token = await self._ensure_token()
            data = await self._request(method, endpoint, {**params, "token": token})
            try:
                return check(data)
            except _TokenExpired:
                if attempt:
                    raise StokerCloudAuthError(f"{endpoint}: token rejected after re-login")
                logger.debug("Token expired calling %s, logging in again", endpoint)
                await self._relogin(token)
        raise AssertionError("unreachable")

    # ------------------------------------------------------------------ read
    async def async_get_data(self) -> dict:
        """Fetch live controller data (also cached for :meth:`controller_data`)."""

        def check(data):
            if _is_token_expired(data):
                raise _TokenExpired
            if not isinstance(data, dict) or "miscdata" not in data:
                raise StokerCloudConnectionError(f"Unexpected controller data: {str(data)[:200]}")
            return data

        data = await self._call(
            "GET", "controllerdata2.php", {"screen": self._screen}, check
        )
        self._controller_data = ControllerData(data)
        return data

    async def async_get_controller_data(self) -> ControllerData:
        await self.async_get_data()
        assert self._controller_data is not None
        return self._controller_data

    async def async_get_menu(self, menu: str) -> dict:
        """Return a settings menu, e.g. ``boiler`` or ``hot_water``.

        Result maps field id -> ``{"min", "max", "factor", "val"}``.
        """

        def check(data):
            if _is_token_expired(data):
                raise _TokenExpired
            if not isinstance(data, dict):
                raise StokerCloudConnectionError(f"Unexpected menu data: {str(data)[:200]}")
            return data

        return await self._call("GET", "getmenudata.php", {"menu": menu}, check)

    async def async_get_status(self) -> Optional[str]:
        """Timestamp of the controller's latest data (``getstatus.php``).

        Very cheap call: the web app polls it and only fetches the full data
        when the value changes.
        """

        def check(data):
            if _is_token_expired(data):
                raise _TokenExpired
            if not isinstance(data, dict):
                raise StokerCloudConnectionError(f"Unexpected status: {str(data)[:200]}")
            return data

        data = await self._call("GET", "getstatus.php", {}, check)
        return data.get("date")

    async def async_get_consumption(self, period: str = "hours") -> list[tuple[datetime, float]]:
        """Pellet consumption history in kg, newest first.

        ``period`` is ``hours`` (last 24), ``days`` (last 24), ``months``
        (last 12) or ``years`` (last 12); the server only accepts those counts.
        Each item is ``(bucket start as aware UTC datetime, kg)``.
        """
        counts = {"hours": 24, "days": 24, "months": 12, "years": 12}
        if period not in counts:
            raise ValueError(f"Invalid period: {period}")
        count = counts[period]

        def check(data):
            if _is_token_expired(data):
                raise _TokenExpired
            if data in ({}, []):
                return []
            if not isinstance(data, list):
                raise StokerCloudConnectionError(f"Unexpected consumption data: {str(data)[:200]}")
            return data

        data = await self._call("GET", "getconsumption.php", {period: count}, check)
        series = next(
            (s for s in data if isinstance(s, dict) and s.get("label") == "graph_consume"),
            data[0] if data and isinstance(data[0], dict) else {"data": []},
        )
        result: list[tuple[datetime, float]] = []
        for point in series.get("data", []):
            try:
                ts, kg = point
                result.append((datetime.fromtimestamp(ts / 1000, tz=timezone.utc), float(kg)))
            except (TypeError, ValueError):
                continue
        result.sort(key=lambda p: p[0], reverse=True)
        return result

    def controller_data(self) -> Optional[ControllerData]:
        """Last data fetched by :meth:`async_get_data` (None before the first fetch)."""
        return self._controller_data

    # ------------------------------------------------------------------ write
    async def async_set_value(self, field: str, value: Any, *, menu: Optional[str] = "") -> dict:
        """Write a controller setting, e.g. ``async_set_value("boiler.temp", 70)``.

        ``menu`` defaults to ``field`` (that is what the web app sends). Pass
        ``menu=None`` to omit it (used by the reset-alarm action).
        Returns the server response; raises :class:`StokerCloudWriteError`
        if the controller did not confirm the change.
        """
        if isinstance(value, float) and value.is_integer():
            value = int(value)
        params: dict[str, Any] = {"name": field, "value": str(value)}
        if menu is not None:
            params["menu"] = menu or field

        def check(data):
            if _is_token_expired(data):
                raise _TokenExpired
            if not isinstance(data, dict) or "status" not in data:
                raise StokerCloudWriteError(f"Unexpected write response: {str(data)[:200]}")
            if str(data.get("status")) != "0":
                msg = data.get("message", "")
                if "password" in str(msg).lower():
                    # Read-only/expired session: try a fresh full login once
                    raise _TokenExpired
                raise StokerCloudWriteError(f"Write {field}={value} rejected: {msg}")
            return data

        logger.info("Setting %s to %s", field, value)
        data = await self._call("POST", "updatevalue.php", params, check)
        if not data.get("onlineandsaved"):
            # Accepted by the cloud but the boiler is offline; it will be
            # applied when it reconnects.
            logger.warning("Write %s=%s queued but controller not online: %s", field, value, data)
        return data

    async def async_set_boiler_temp(self, temperature: float) -> dict:
        """Set the wanted boiler temperature (°C)."""
        return await self.async_set_value(BOILER_TEMP, int(round(temperature)))

    async def async_set_dhw_temp(self, temperature: float) -> dict:
        """Set the wanted hot water (DHW) temperature (°C)."""
        return await self.async_set_value(DHW_TEMP, int(round(temperature)))

    async def async_turn_on(self) -> dict:
        """Start the burner (same as the web app's on/off button)."""
        return await self.async_set_value(CONTROLLER_START, 1)

    async def async_turn_off(self) -> dict:
        """Stop the burner."""
        return await self.async_set_value(CONTROLLER_STOP, 1)

    async def async_reset_alarm(self) -> dict:
        """Reset an active alarm."""
        return await self.async_set_value(RESET_ALARM, 1, menu=None)

    # ------------------------------------------------------------------ misc
    async def close(self) -> None:
        """Close the HTTP session if this client created it."""
        if self._own_session and self._session:
            await self._session.close()
            self._session = None

    @property
    def username(self) -> str:
        return self._username

    @property
    def is_authenticated(self) -> bool:
        return self._token is not None

    @property
    def can_write(self) -> bool:
        return self._credentials == "full"
