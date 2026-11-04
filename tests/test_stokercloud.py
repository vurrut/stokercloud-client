"""Offline tests. The fake session reproduces behaviour observed on the real API."""
import asyncio
import json

import pytest

from stokercloud import (
    Client,
    ControllerData,
    PowerState,
    State,
    StokerCloudAuthError,
    StokerCloudWriteError,
    Unit,
    Value,
)

SAMPLE = {
    "weatherdata": [
        {"id": "weather-city", "value": "Sample Town", "unit": "", "name": "", "selection": ""},
        {"id": 1, "value": "13.5", "unit": "lng_degree", "name": "lng_weather_1", "selection": ""},
    ],
    "boilerdata": [
        {"id": "4", "value": "18", "unit": "lng_pct", "name": "lng_boil_4", "selection": "boiler1"},
        {"id": "5", "value": "2.8", "unit": "lng_kw", "name": "lng_boil_5", "selection": "boiler2"},
        {"id": "6", "value": "0", "unit": "", "name": "lng_boil_6", "selection": "boiler4"},
    ],
    "hopperdata": [
        {"id": "3", "value": "13.8", "unit": "lng_kg", "name": "lng_hopper_3", "selection": "hopper2"},
        {"id": "4", "value": "10370", "unit": "lng_kg", "name": "lng_hopper_4", "selection": "hopper3"},
    ],
    "dhwdata": [],
    "frontdata": [
        {"id": "boilertemp", "value": "57.7", "unit": "lng_degree"},
        {"id": "-wantedboilertemp", "value": "70.0", "unit": "lng_degree"},
        {"id": "dhw", "value": 49.7, "unit": "lng_degree"},
        {"id": "dhwwanted", "value": "60", "unit": "lng_degree"},
        {"id": "smoketemp", "value": 66.9, "unit": "lng_degree"},
        {"id": "oxygen", "value": "18.7", "unit": "lng_pct"},
        {"id": "pressure", "value": "2", "unit": "lng_pascal"},
        {"id": "hopperdistance", "value": "78", "unit": "lng_pct"},
    ],
    "miscdata": {
        "state": {"id": "state", "value": "lng_state_24"},
        "substate": {"id": "substate", "value": "lng_substate_224"},
        "alarm": 0,
        "running": 1,
        "outputpct": "0",
        "hopperdistance": "78",
    },
    "leftoutput": {
        "output-1": {"val": "OFF"},
        "output-2": {"val": "ON"},
        "output-3": {"val": "disabled"},
    },
    "weathercomp": {"zone1active": 0},
    "notconnected": 0,
    "serial": "12345",
    "alias": "someone",
    "type": "v16",
}

DEMO = json.loads(json.dumps(SAMPLE))
DEMO["weatherdata"][0]["value"] = "tokenexpired"
DEMO["serial"] = "99999"


def test_controller_data_parsing():
    cd = ControllerData(SAMPLE)
    assert cd.boilertemp == Value(57.7, Unit.DEGREE)
    assert cd.wantedboilertemp == Value(70.0, Unit.DEGREE)
    assert cd.boiler_temperature_requested is cd.wantedboilertemp
    assert cd.dhwwanted == Value(60, Unit.DEGREE)
    assert cd.boiler_kwh == Value(2.8, Unit.KW)
    assert cd.boiler_power_pct == Value(18, Unit.PERCENT)
    assert cd.consumption_total == Value(10370, Unit.KILO_GRAM)
    assert cd.consumption_day == Value(13.8, Unit.KILO_GRAM)
    assert cd.outdoor_temperature == Value(13.5, Unit.DEGREE)
    assert cd.pressure.unit is Unit.PASCAL
    assert cd.state is State.STOPPED_EXTCONTACT
    assert cd.state_label == "Stopped by external contact"
    assert cd.running is PowerState.ON
    assert cd.alarm is PowerState.OFF
    assert cd.output_pump is PowerState.ON
    assert cd.output_dhw_valve is PowerState.OFF
    assert cd.serial == "12345"


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("lng_state_5", State.POWER),
        ("state_5", State.POWER),
        ("14", State.OFF),
        ("lng_state_43", State.COMPRESSOR_CLEANING),
        ("lng_state_999", State.UNKNOWN),
        ("PROBLEMS? PLEASE LOG OUT", State.UNKNOWN),
        (None, State.UNKNOWN),
    ],
)
def test_state_parsing(raw, expected):
    data = json.loads(json.dumps(SAMPLE))
    data["miscdata"]["state"]["value"] = raw
    assert ControllerData(data).state is expected


def test_missing_sections_do_not_crash():
    cd = ControllerData({"miscdata": {}})
    assert cd.boilertemp is None
    assert cd.state is State.UNKNOWN


# ---------------------------------------------------------------- fake server
class FakeResponse:
    def __init__(self, payload, status=200):
        self._text = json.dumps(payload) if not isinstance(payload, str) else payload
        self.status = status

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    def raise_for_status(self):
        pass

    async def text(self):
        return self._text


class FakeServer:
    """Mimics stokercloud.dk/v16bckbeta/dataout2."""

    def __init__(self, password="secret", controller_online=True):
        self.password = password
        self.valid_tokens = set()
        self.calls = []
        self.writes = []
        self.online = controller_online
        self._n = 0

    def expire_tokens(self):
        self.valid_tokens.clear()

    def request(self, method, url, params=None, headers=None, timeout=None):
        endpoint = url.rsplit("/", 1)[-1]
        params = dict(params or {})
        self.calls.append((method, endpoint, params))
        token = params.get("token")
        if endpoint == "login.php":
            if params.get("password") == self.password:
                self._n += 1
                tok = f"token{self._n:010d}"
                self.valid_tokens.add(tok)
                return FakeResponse({"status": 0, "message": "OK", "credentials": "full", "token": tok, "master": 0})
            if params.get("password") in (None, ""):
                return FakeResponse({"status": 0, "message": "OK", "credentials": "readonly", "token": "ro" * 8, "master": 0})
            return FakeResponse({"status": 1, "message": "Bad user or bad password"})
        if token not in self.valid_tokens:
            return FakeResponse(DEMO)  # what the real server does
        if endpoint == "controllerdata2.php":
            return FakeResponse(SAMPLE)
        if endpoint == "getstatus.php":
            return FakeResponse({"date": "2026-11-04 18:43:14"})
        if endpoint == "getconsumption.php":
            return FakeResponse([
                {"data": [[1793736000000, 2.483], [1793739600000, 0]], "label": "graph_consume"},
                {"data": [[1793736000000, 0.5]], "label": "graph_consume setup_vvb"},
            ])
        if endpoint == "getmenudata.php":
            return FakeResponse({"boiler.temp": {"min": 0, "max": 85, "factor": 1, "val": "70"}})
        if endpoint == "updatevalue.php":
            assert method == "POST"
            self.writes.append((params.get("menu"), params["name"], params["value"]))
            return FakeResponse(
                {"status": "0", "updated_field": params["name"], "updated_value": params["value"],
                 "onlineandsaved": 1 if self.online else 0}
            )
        raise AssertionError(endpoint)


def run(coro):
    return asyncio.run(coro)


def test_password_required():
    with pytest.raises(StokerCloudAuthError):
        Client("user", FakeServer())


def test_bad_password():
    srv = FakeServer()
    client = Client("user", srv, password="nope")
    with pytest.raises(StokerCloudAuthError):
        run(client.authenticate())


def test_login_uses_post_and_reads_data():
    srv = FakeServer()
    client = Client("user", srv, password="secret")
    run(client.async_get_data())
    assert srv.calls[0][:2] == ("POST", "login.php")
    assert client.controller_data().serial == "12345"
    assert client.can_write


def test_expired_token_relogin_on_read():
    srv = FakeServer()
    client = Client("user", srv, password="secret")
    run(client.async_get_data())
    srv.expire_tokens()
    run(client.async_get_data())
    # never exposes the demo installation's data
    assert client.controller_data().serial == "12345"
    assert [c[1] for c in srv.calls].count("login.php") == 2


def test_set_boiler_temp():
    srv = FakeServer()
    client = Client("user", srv, password="secret")
    resp = run(client.async_set_boiler_temp(71.4))
    assert resp["onlineandsaved"] == 1
    assert srv.writes == [("boiler.temp", "boiler.temp", "71")]


def test_set_dhw_uses_hot_water_field():
    srv = FakeServer()
    client = Client("user", srv, password="secret")
    run(client.async_set_dhw_temp(55))
    assert srv.writes == [("hot_water.temp", "hot_water.temp", "55")]


def test_write_after_token_expiry_relogins_and_succeeds():
    srv = FakeServer()
    client = Client("user", srv, password="secret")
    run(client.authenticate())
    srv.expire_tokens()
    run(client.async_set_boiler_temp(65))
    assert srv.writes == [("boiler.temp", "boiler.temp", "65")]


def test_reset_alarm_omits_menu():
    srv = FakeServer()
    client = Client("user", srv, password="secret")
    run(client.async_reset_alarm())
    assert srv.writes == [(None, "misc.resetalarm", "1")]


def test_write_rejected_raises():
    srv = FakeServer()
    client = Client("user", srv, password="secret")

    orig = srv.request

    def reject(method, url, params=None, **kw):
        if url.endswith("updatevalue.php"):
            srv.calls.append((method, "updatevalue.php", params))
            return FakeResponse({"status": "1", "message": "Value out of range"})
        return orig(method, url, params=params, **kw)

    srv.request = reject
    with pytest.raises(StokerCloudWriteError):
        run(client.async_set_boiler_temp(200))


def test_menu():
    srv = FakeServer()
    client = Client("user", srv, password="secret")
    menu = run(client.async_get_menu("boiler"))
    assert menu["boiler.temp"]["max"] == 85


def test_status_and_consumption():
    srv = FakeServer()
    client = Client("user", srv, password="secret")
    assert run(client.async_get_status()) == "2026-11-04 18:43:14"
    hist = run(client.async_get_consumption("hours"))
    assert [kg for _, kg in hist] == [0.0, 2.483]  # newest first, total series only
    assert hist[0][0].tzinfo is not None and hist[0][0].minute == 0
    assert srv.calls[-1][2]["hours"] == 24
    with pytest.raises(ValueError):
        run(client.async_get_consumption("weeks"))
