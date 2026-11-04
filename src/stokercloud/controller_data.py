"""Parser for the StokerCloud v16 ``controllerdata2.php`` payload."""
from __future__ import annotations

from enum import Enum
from typing import Any, Optional


class PowerState(Enum):
    """On/off state."""

    ON = "ON"
    OFF = "OFF"


class State(Enum):
    """Controller state (``miscdata.state``).

    The API reports ``lng_state_<n>``; the enum value is the bare ``state_<n>``.
    Names follow the English locale shipped with the StokerCloud web app.
    """

    WAIT = "state_0"
    POWER_UP = "state_1"
    IGNITION_1 = "state_2"
    IGNITION_2 = "state_4"
    POWER = "state_5"  # "Running"
    HOT_WATER = "state_7"
    ALARM_BOILER_TEMP = "state_8"
    STOPPED_TEMP_REACHED = "state_9"
    ALARM_BURNER_TEMP = "state_11"
    PLUG_DISCONNECTED = "state_12"
    FAULT_IGNITION = "state_13"
    OFF = "state_14"
    ERROR_BOILER_SENSOR = "state_15"
    ERROR_BURNER_SENSOR = "state_17"
    ERROR_AUGER = "state_19"
    ERROR_NO_FIRE = "state_20"
    STOPPED_EXT_TEMP = "state_22"
    STOPPED_TIMER = "state_23"
    STOPPED_EXTCONTACT = "state_24"
    STOPPED_WEATHER_COMP = "state_25"
    ALARM_OVERHEAT = "state_29"
    STOPPED_CASCADE = "state_30"
    ERROR_COMPRESSOR = "state_31"
    ERROR_AIRFLOW = "state_37"
    OUTLET_TEMP_TOO_HIGH = "state_38"
    ASH_BOX_DISCONNECTED = "state_39"
    ALARM_BOILER_VACUUM = "state_41"
    ERROR_OXYGEN_SENSOR = "state_42"
    COMPRESSOR_CLEANING = "state_43"
    ERROR_IGNITER = "state_44"
    ERROR_VACUUM_SENSOR = "state_45"
    STOPPED_EMPTY_HOPPER = "state_46"
    ERROR_DISTANCE_SENSOR = "state_47"
    UNKNOWN = "unknown"

    # Backwards-compatible alias (old name used state_44 for this)
    WAIT_PREHEATING = "state_0"


STATE_LABELS: dict[State, str] = {
    State.WAIT: "Wait a moment",
    State.POWER_UP: "Power up",
    State.IGNITION_1: "Ignition 1",
    State.IGNITION_2: "Ignition 2",
    State.POWER: "Running",
    State.HOT_WATER: "DHW",
    State.ALARM_BOILER_TEMP: "Alarm boiler temperature",
    State.STOPPED_TEMP_REACHED: "Stopped - temperature reached",
    State.ALARM_BURNER_TEMP: "Alarm burner temperature",
    State.PLUG_DISCONNECTED: "Plug is disconnected",
    State.FAULT_IGNITION: "Fault ignition",
    State.OFF: "Off",
    State.ERROR_BOILER_SENSOR: "Error boiler sensor",
    State.ERROR_BURNER_SENSOR: "Error burner temp. sensor",
    State.ERROR_AUGER: "Error auger output L1",
    State.ERROR_NO_FIRE: "Error no fire",
    State.STOPPED_EXT_TEMP: "Stopped by external temperature",
    State.STOPPED_TIMER: "Stopped by timer",
    State.STOPPED_EXTCONTACT: "Stopped by external contact",
    State.STOPPED_WEATHER_COMP: "Stopped by weather comp.",
    State.ALARM_OVERHEAT: "Alarm overheat",
    State.STOPPED_CASCADE: "Stopped by cascade",
    State.ERROR_COMPRESSOR: "Error compressor",
    State.ERROR_AIRFLOW: "Error airflow",
    State.OUTLET_TEMP_TOO_HIGH: "Outlet temperature too high",
    State.ASH_BOX_DISCONNECTED: "Ash box not connected",
    State.ALARM_BOILER_VACUUM: "Alarm boiler vacuum",
    State.ERROR_OXYGEN_SENSOR: "Error oxygen sensor",
    State.COMPRESSOR_CLEANING: "Compressor cleaning",
    State.ERROR_IGNITER: "Error igniter",
    State.ERROR_VACUUM_SENSOR: "Error vacuum sensor",
    State.STOPPED_EMPTY_HOPPER: "Stopped - empty hopper",
    State.ERROR_DISTANCE_SENSOR: "No reading from distance sensor",
    State.UNKNOWN: "Unknown",
}


class Unit(Enum):
    """Units reported by the API (``lng_<unit>``)."""

    DEGREE = "DEGREE"
    KW = "KW"
    KWH = "KWH"
    KILO_GRAM = "KILO_GRAM"
    GRAM = "GRAM"
    PERCENT = "PERCENT"
    METERSEC = "METERSEC"
    M3HOUR = "M3HOUR"
    PASCAL = "PASCAL"
    CENTIMETER = "CENTIMETER"


_UNIT_MAP = {
    "LNG_DEGREE": Unit.DEGREE,
    "LNG_KW": Unit.KW,
    "LNG_KWH": Unit.KWH,
    "LNG_KG": Unit.KILO_GRAM,
    "LNG_G": Unit.GRAM,
    "LNG_GRAM": Unit.GRAM,
    "LNG_PCT": Unit.PERCENT,
    "LNG_PERCENT": Unit.PERCENT,
    "LNG_METERSEC": Unit.METERSEC,
    "LNG_M3HOUR": Unit.M3HOUR,
    "LNG_PASCAL": Unit.PASCAL,
    "LNG_CM": Unit.CENTIMETER,
    "%": Unit.PERCENT,
}


def parse_unit(unit_str: Any) -> Optional[Unit]:
    """Map an API unit string (any case) to :class:`Unit`."""
    if not unit_str or not isinstance(unit_str, str):
        return None
    return _UNIT_MAP.get(unit_str.strip().upper())


def to_number(value: Any) -> Any:
    """Convert numeric strings to int/float, leave anything else untouched."""
    if isinstance(value, (int, float)) or value is None:
        return value
    if isinstance(value, str):
        text = value.strip().rstrip("%").replace(",", ".")
        try:
            return float(text) if "." in text else int(text)
        except ValueError:
            return value
    return value


class Value:
    """A reading with its unit."""

    def __init__(self, value: Any, unit: Any = None):
        self.value = value
        self.unit = unit if isinstance(unit, Unit) or unit is None else parse_unit(unit)

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Value):
            return NotImplemented
        return self.value == other.value and self.unit == other.unit

    def __str__(self) -> str:
        return str(self.value)

    def __repr__(self) -> str:
        return f"Value({self.value!r}, {self.unit})"


def parse_state(raw: Any) -> State:
    """Parse ``lng_state_24`` / ``state_24`` / ``24`` into :class:`State`."""
    if raw is None or raw == "":
        return State.UNKNOWN
    text = str(raw).strip().lower()
    if text.startswith("lng_"):
        text = text[4:]
    if text.isdigit():
        text = f"state_{text}"
    try:
        return State(text)
    except ValueError:
        return State.UNKNOWN


def _index(items: Any) -> dict[str, dict]:
    if not isinstance(items, list):
        return {}
    return {str(item.get("id")): item for item in items if isinstance(item, dict)}


class ControllerData:
    """Typed view on a ``controllerdata2.php`` response."""

    def __init__(self, raw_data: dict):
        self._raw_data = raw_data or {}
        self._parse_data()

    @property
    def raw(self) -> dict:
        """The unparsed API payload."""
        return self._raw_data

    def _value(self, section: dict[str, dict], key: str) -> Optional[Value]:
        item = section.get(key)
        if not item or item.get("value") in (None, "", "N/A"):
            return None
        return Value(to_number(item["value"]), parse_unit(item.get("unit")))

    def _parse_data(self) -> None:
        raw = self._raw_data
        front = _index(raw.get("frontdata"))
        boiler = _index(raw.get("boilerdata"))
        hopper = _index(raw.get("hopperdata"))
        weather = _index(raw.get("weatherdata"))
        misc = raw.get("miscdata") or {}

        # Front page
        self.boilertemp = self._value(front, "boilertemp")
        self.wantedboilertemp = self._value(front, "-wantedboilertemp")
        self.dhw = self._value(front, "dhw")
        self.dhwwanted = self._value(front, "dhwwanted")
        self.hoppercontent = self._value(front, "hoppercontent")
        self.refoxygen = self._value(front, "refoxygen")
        self.refair = self._value(front, "refair")
        self.smoketemp = self._value(front, "smoketemp")
        self.oxygen = self._value(front, "oxygen")
        self.pressure = self._value(front, "pressure")
        self.exhaust_fan = self._value(front, "exhaust")
        self.ash_distance = self._value(front, "ashdist")
        self.hopper_level = self._value(front, "hopperdistance")

        # Aliases kept for compatibility with older integrations
        self.boiler_temperature_current = self.boilertemp
        self.boiler_temperature_requested = self.wantedboilertemp
        self.hotwater_temperature_current = self.dhw
        self.hotwater_temperature_requested = self.dhwwanted

        # Boiler data (ids as used by the web app's screen selector)
        self.boiler_power_pct = self._value(boiler, "4")
        self.boiler_kwh = self._value(boiler, "5")  # current power output (kW)
        self.boiler_power_kw = self.boiler_kwh
        self.boiler_photosensor = self._value(boiler, "6")

        # Hopper data
        self.consumption_day = self._value(hopper, "3")
        self.consumption_total = self._value(hopper, "4")

        # Weather
        self.outdoor_temperature = self._value(weather, "1")
        city = weather.get("weather-city", {})
        self.weather_city = city.get("value")

        # Misc
        state = misc.get("state") or {}
        self.state_raw = state.get("value")
        self.state = parse_state(self.state_raw)
        self.state_label = STATE_LABELS.get(self.state, str(self.state_raw))
        substate = misc.get("substate") or {}
        self.substate_raw = substate.get("value")

        self.running = PowerState.ON if str(misc.get("running")) == "1" else PowerState.OFF
        self.alarm = PowerState.ON if str(misc.get("alarm")) == "1" else PowerState.OFF
        self.output_percentage = to_number(misc.get("outputpct"))
        self.hopper_distance = to_number(misc.get("hopperdistance"))

        # Outputs
        left = raw.get("leftoutput") or {}
        self.outputs = {k: (v or {}).get("val") for k, v in left.items()}
        self.output_dhw_valve = self._onoff(left.get("output-1"))
        self.output_pump = self._onoff(left.get("output-2"))

        # Weather compensation zone 1
        wc = raw.get("weathercomp") or {}
        self.zone1_active = str(wc.get("zone1active")) == "1"
        self.zone1_wanted = to_number((wc.get("zone1-wanted") or {}).get("val"))
        self.zone1_actual = to_number((wc.get("zone1-actual") or {}).get("val"))

        # Meta
        self.serial = str(raw.get("serial", "") or "")
        self.serial_number = self.serial
        self.alias = raw.get("alias", "")
        self.model = raw.get("model")
        self.controller_type = raw.get("type")
        self.notconnected = str(raw.get("notconnected")) == "1"
        self.infomessages = raw.get("infomessages") or []

    @staticmethod
    def _onoff(item: Any) -> Optional[PowerState]:
        if not isinstance(item, dict):
            return None
        val = str(item.get("val", "")).upper()
        if val == "DISABLED":
            return None
        return PowerState.ON if val == "ON" else PowerState.OFF

    def __repr__(self) -> str:
        return f"ControllerData(serial={self.serial}, alias={self.alias}, state={self.state})"
