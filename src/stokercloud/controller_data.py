"""Controller data parser for Stokercloud V2 API."""
from enum import Enum
from typing import Optional, Any


class PowerState(Enum):
    """Power state enum."""
    ON = "ON"
    OFF = "OFF"


class State(Enum):
    """Controller state enum."""
    POWER = 'state_5'
    HOT_WATER = 'state_7'
    IGNITION_1 = 'state_2'
    IGNITION_2 = 'state_4'
    FAULT_IGNITION = 'state_44'
    STOPPED_EXTCONTACT = 'state_24'
    WAIT_PREHEATING = 'state_0'
    OFF = 'state_14'
    UNKNOWN = "unknown"


class Unit(Enum):
    """Unit enum."""
    DEGREE = "DEGREE"
    KW = "KW"
    KWH = "KWH"
    KILO_GRAM = "KILO_GRAM"
    GRAM = "GRAM"
    PERCENT = "PERCENT"
    METERSEC = "METERSEC"
    M3HOUR = "M3HOUR"


class Value:
    """Represents a value with unit."""
    
    def __init__(self, value: Any, unit: str = None):
        """Initialize value."""
        self.value = value
        self.unit = self._parse_unit(unit)
    
    def _parse_unit(self, unit_str: str) -> Optional[Unit]:
        """Parse unit string to Unit enum."""
        if not unit_str:
            return None
        
        unit_map = {
            "LNG_DEGREE": Unit.DEGREE,
            "LNG_KW": Unit.KW,
            "LNG_KWH": Unit.KWH,
            "LNG_KG": Unit.KILO_GRAM,
            "LNG_GRAM": Unit.GRAM,
            "LNG_PERCENT": Unit.PERCENT,
            "LNG_METERSEC": Unit.METERSEC,
            "LNG_M3HOUR": Unit.M3HOUR,
        }
        return unit_map.get(unit_str)
    
    def __str__(self):
        """String representation."""
        return str(self.value)
    
    def __repr__(self):
        """Repr."""
        return f"Value({self.value}, {self.unit})"


class ControllerData:
    """Parsed controller data from V2 API."""
    
    def __init__(self, raw_data: dict):
        """Initialize with raw API data."""
        self._raw_data = raw_data
        self._parse_data()
    
    def _parse_data(self):
        """Parse the raw API data."""
        # Parse frontdata
        frontdata = {item['id']: item for item in self._raw_data.get('frontdata', [])}
        
        # Boiler temperatures
        self.boilertemp = self._create_value(frontdata.get('boilertemp'))
        self.boiler_temperature_current = self.boilertemp  # Alias for compatibility
        
        self.wantedboilertemp = self._create_value(frontdata.get('-wantedboilertemp'))
        self.boiler_temperature_requested = self.wantedboilertemp  # Alias
        
        # DHW (Domestic Hot Water)
        self.dhw = self._create_value(frontdata.get('dhw'))
        self.hotwater_temperature_current = self.dhw  # Alias
        
        self.dhwwanted = self._create_value(frontdata.get('dhwwanted'))
        self.hotwater_temperature_requested = self.dhwwanted  # Alias
        
        # Hopper
        self.hoppercontent = self._create_value(frontdata.get('hoppercontent'))
        
        # Reference values
        self.refoxygen = self._create_value(frontdata.get('refoxygen'))
        self.refair = self._create_value(frontdata.get('refair'))
        
        # Parse boilerdata
        boilerdata = {item['id']: item for item in self._raw_data.get('boilerdata', [])}
        self.boiler_kwh = self._create_value(boilerdata.get('5'))  # Power output
        self.boiler_photosensor = self._create_value(boilerdata.get('6'))
        
        # Parse hopperdata
        hopperdata = {item['id']: item for item in self._raw_data.get('hopperdata', [])}
        self.consumption_total = self._create_value(hopperdata.get('4'))  # Total consumption
        
        # Parse miscdata
        miscdata = self._raw_data.get('miscdata', {})
        
        # State
        state_data = miscdata.get('state', {})
        self.state = self._parse_state(state_data.get('value', ''))
        
        # Running and alarm status
        self.running = PowerState.ON if miscdata.get('running') == 1 else PowerState.OFF
        self.alarm = miscdata.get('alarm', 0) == 1
        
        # Output values
        self.output_percentage = miscdata.get('outputpct', '0')
        self.hopper_distance = miscdata.get('hopperdistance', '0')
        
        # Parse outputs
        leftoutput = self._raw_data.get('leftoutput', {})
        
        # Output pump (output-2)
        output_2 = leftoutput.get('output-2', {})
        output_2_val = output_2.get('val', 'OFF')
        self.output_pump = PowerState.ON if output_2_val == 'ON' else PowerState.OFF
        
        # Serial and alias
        self.serial = self._raw_data.get('serial', '')
        self.alias = self._raw_data.get('alias', '')
    
    def _create_value(self, item: Optional[dict]) -> Optional[Value]:
        """Create a Value object from API item."""
        if not item or item.get('value') is None:
            return None
        
        value = item.get('value')
        unit = item.get('unit')
        
        # Convert value to appropriate type
        if isinstance(value, str):
            try:
                if '.' in value:
                    value = float(value)
                else:
                    value = int(value)
            except (ValueError, TypeError):
                pass  # Keep as string
        
        return Value(value, unit)
    
    def _parse_state(self, state_str: str) -> State:
        """Parse state string to State enum."""
        if not state_str:
            return State.UNKNOWN
        
        # Try to find the State enum by its value
        for state in State:
            if state.value == state_str:
                return state
        
        # If no match found, return UNKNOWN
        return State.UNKNOWN
    
    def __repr__(self):
        """Repr."""
        return f"ControllerData(serial={self.serial}, alias={self.alias})"