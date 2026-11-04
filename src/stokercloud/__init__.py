"""Stokercloud client library."""
from .client import (
    Client,
    StokerCloudAuthError,
    StokerCloudConnectionError,
    StokerCloudError,
    StokerCloudWriteError,
)
from .controller_data import STATE_LABELS, ControllerData, PowerState, State, Unit, Value

__version__ = "3.0.0"

__all__ = [
    "Client",
    "ControllerData",
    "PowerState",
    "State",
    "Unit",
    "Value",
    "StokerCloudError",
    "StokerCloudAuthError",
    "StokerCloudConnectionError",
    "StokerCloudWriteError",
    "STATE_LABELS",
]