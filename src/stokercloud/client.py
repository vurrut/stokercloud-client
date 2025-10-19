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
    
    def __init__(self, username: str, session: aiohttp.ClientSession = None, password: str = None):
        """Initialize the client.
        
        Args:
            username: Stokercloud username
            session: Optional aiohttp session (will create one if not provided)
            password: Optional password (required for write operations)
        """
        self._username = username
        self._password = password
        self._session = session
        self._own_session = False
        self._token: Optional[str] = None
        
        # Detect API version from first successful call
        self._api_base = None
        
        # Possible API bases (try in order)
        self._api_bases = [
            "http://stokercloud.dk/v16bckbeta/dataout2",
            "http://stokercloud.dk/v2/dataout2",
        ]
        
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
        
        # Try different API bases
        for api_base in self._api_bases:
            # Build login URL with password if provided
            if self._password:
                login_url = f"{api_base}/login.php?user={self._username}&password={self._password}"
            else:
                login_url = f"{api_base}/login.php?user={self._username}"
            
            try:
                async with self._session.get(login_url, timeout=aiohttp.ClientTimeout(total=30)) as response:
                    if response.status != 200:
                        continue
                    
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
                    
                    if self._token and len(self._token) >= 10:
                        self._api_base = api_base
                        auth_type = "with password" if self._password else "without password (read-only)"
                        logger.debug(f"Successfully authenticated {auth_type} using {api_base}")
                        logger.debug(f"Token: {self._token[:10]}...")
                        return self._token
                        
            except Exception as e:
                logger.debug(f"Failed to authenticate with {api_base}: {e}")
                continue
        
        raise StokerCloudAuthError("Could not authenticate with any API version")
    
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
        if not self._token or not self._api_base:
            await self.authenticate()
        
        try:
            data_url = f"{self._api_base}/controllerdata2.php?token={self._token}"
            async with self._session.get(data_url, timeout=aiohttp.ClientTimeout(total=30)) as response:
                if response.status in (401, 403):
                    # Token expired, re-authenticate
                    logger.info("Token expired, re-authenticating...")
                    await self.authenticate()
                    data_url = f"{self._api_base}/controllerdata2.php?token={self._token}"
                    async with self._session.get(data_url, timeout=aiohttp.ClientTimeout(total=30)) as retry_response:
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
    
    async def async_set_value(self, menu: str, name: str, value: float) -> bool:
        """Set a value on the controller.
        
        Args:
            menu: Menu identifier (e.g., 'boiler.temp', 'dhw.temp')
            name: Name identifier (usually same as menu)
            value: Value to set (will be converted to int for temperatures)
            
        Returns:
            True if successful
            
        Raises:
            StokerCloudAuthError: If authentication fails
            StokerCloudConnectionError: If connection fails
        """
        await self._ensure_session()
        
        # Authenticate if needed
        if not self._token or not self._api_base:
            await self.authenticate()
        
        try:
            update_url = f"{self._api_base}/updatevalue.php"
            
            # Convert to int if it's a temperature setting
            if 'temp' in menu.lower():
                value = int(round(value))
            
            params = {
                "menu": menu,
                "name": name,
                "token": self._token,
                "value": str(value)
            }
            
            logger.info(f"Setting {menu} to {value}")
            
            async with self._session.get(update_url, params=params, timeout=aiohttp.ClientTimeout(total=30)) as response:
                if response.status in (401, 403):
                    # Token expired, re-authenticate and retry
                    logger.info("Token expired, re-authenticating...")
                    await self.authenticate()
                    params["token"] = self._token
                    async with self._session.get(update_url, params=params, timeout=aiohttp.ClientTimeout(total=30)) as retry_response:
                        retry_response.raise_for_status()
                        result = await retry_response.text()
                        logger.debug(f"Set value response: {result}")
                        return True
                
                response.raise_for_status()
                result = await response.text()  # Fixed: was retry_response
                logger.debug(f"Set value response: {result}")
                return True
                
        except aiohttp.ClientError as e:
            raise StokerCloudConnectionError(f"Error setting value: {e}") from e
        except asyncio.TimeoutError as e:
            raise StokerCloudConnectionError("Connection timeout") from e
    
    async def async_set_boiler_temp(self, temperature: float) -> bool:
        """Set boiler target temperature.
        
        Args:
            temperature: Target temperature in Celsius
            
        Returns:
            True if successful
        """
        return await self.async_set_value("boiler.temp", "boiler.temp", temperature)
    
    async def async_set_dhw_temp(self, temperature: float) -> bool:
        """Set DHW (hot water) target temperature.
        
        Args:
            temperature: Target temperature in Celsius
            
        Returns:
            True if successful
        """
        return await self.async_set_value("dhw.temp", "dhw.temp", temperature)
    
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