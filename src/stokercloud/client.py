"""Stokercloud Client for V2 API."""
import aiohttp
import asyncio
from typing import Optional
import logging

from .controller_data import ControllerData

logger = logging.getLogger(__name__)


class StokerCloudError(Exception):
    """Base exception for Stokercloud client."""
    pass


class StokerCloudAuthError(StokerCloudError):
    """Authentication error."""
    pass


class StokerCloudConnectionError(StokerCloudError):
    """Connection error."""
    pass


class Client:
    """Client for Stokercloud V2 API."""
    
    def __init__(self, username: str, session: aiohttp.ClientSession = None):
        """Initialize the client.
        
        Args:
            username: Stokercloud username
            session: Optional aiohttp session (will create one if not provided)
        """
        self._username = username
        self._session = session
        self._own_session = False
        self._token: Optional[str] = None
        self._login_url = f"http://stokercloud.dk/v2/dataout2/login.php?user={username}"
        self._data_url = "http://stokercloud.dk/v2/dataout2/controllerdata2.php"
        self._controller_data: Optional[ControllerData] = None
    
    async def _ensure_session(self):
        """Ensure we have an aiohttp session."""
        if self._session is None:
            self._session = aiohttp.ClientSession()
            self._own_session = True
    
    async def authenticate(self) -> str:
        """Authenticate and get token.
        
        Returns:
            Authentication token
            
        Raises:
            StokerCloudAuthError: If authentication fails
            StokerCloudConnectionError: If connection fails
        """
        await self._ensure_session()
        
        try:
            async with self._session.get(self._login_url, timeout=aiohttp.ClientTimeout(total=30)) as response:
                response.raise_for_status()
                
                # Token can be JSON or plain text
                token_data = await response.text()
                token_data = token_data.strip()
                
                # Try JSON first
                try:
                    import json
                    token_json = json.loads(token_data)
                    if isinstance(token_json, dict) and "token" in token_json:
                        self._token = token_json["token"]
                    else:
                        self._token = token_data
                except json.JSONDecodeError:
                    self._token = token_data
                
                if not self._token or len(self._token) < 10:
                    raise StokerCloudAuthError(f"Invalid token received")
                
                logger.debug(f"Successfully authenticated, token: {self._token[:10]}...")
                return self._token
                
        except aiohttp.ClientError as e:
            raise StokerCloudConnectionError(f"Connection error: {e}") from e
        except asyncio.TimeoutError as e:
            raise StokerCloudConnectionError("Connection timeout") from e
    
    async def async_get_data(self) -> dict:
        """Get data from Stokercloud.
        
        Returns:
            Dictionary with all system data
            
        Raises:
            StokerCloudAuthError: If authentication fails
            StokerCloudConnectionError: If connection fails
        """
        await self._ensure_session()
        
        # Authenticate if needed
        if not self._token:
            await self.authenticate()
        
        try:
            url = f"{self._data_url}?token={self._token}"
            async with self._session.get(url, timeout=aiohttp.ClientTimeout(total=30)) as response:
                if response.status in (401, 403):
                    # Token expired, re-authenticate
                    logger.info("Token expired, re-authenticating...")
                    await self.authenticate()
                    url = f"{self._data_url}?token={self._token}"
                    async with self._session.get(url, timeout=aiohttp.ClientTimeout(total=30)) as retry_response:
                        retry_response.raise_for_status()
                        data = await retry_response.json()
                        self._controller_data = ControllerData(data)
                        return data
                
                response.raise_for_status()
                data = await response.json()
                self._controller_data = ControllerData(data)
                return data
                
        except aiohttp.ClientError as e:
            raise StokerCloudConnectionError(f"Error fetching data: {e}") from e
        except asyncio.TimeoutError as e:
            raise StokerCloudConnectionError("Connection timeout") from e
    
    def controller_data(self) -> Optional[ControllerData]:
        """Get the controller data synchronously (for compatibility).
        
        This should be called after async_get_data() has been called.
        For new code, prefer using async_get_data() directly.
        """
        if self._controller_data is None:
            # For backwards compatibility, try to fetch synchronously
            # This is not ideal but maintains compatibility with old code
            try:
                loop = asyncio.get_event_loop()
                if loop.is_running():
                    # Can't do sync call in running loop
                    logger.warning("controller_data() called in async context, returning cached data")
                    return self._controller_data
                else:
                    loop.run_until_complete(self.async_get_data())
            except Exception as e:
                logger.error(f"Error fetching data: {e}")
                return None
        
        return self._controller_data
    
    async def close(self):
        """Close the client session if we own it."""
        if self._own_session and self._session:
            await self._session.close()
    
    @property
    def username(self) -> str:
        """Get username."""
        return self._username
    
    @property
    def is_authenticated(self) -> bool:
        """Check if authenticated."""
        return self._token is not None