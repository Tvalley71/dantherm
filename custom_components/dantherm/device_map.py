"""The device mapping."""

from collections.abc import Collection
from dataclasses import dataclass
from typing import Any, Final

from homeassistant.components.binary_sensor import BinarySensorEntityDescription
from homeassistant.components.button import ButtonEntityDescription
from homeassistant.components.calendar import CalendarEntityDescription
from homeassistant.components.climate import ClimateEntityDescription
from homeassistant.components.cover import (
    CoverDeviceClass,
    CoverEntityDescription,
    CoverEntityFeature,
)
from homeassistant.components.event import EventEntityDescription
from homeassistant.components.fan import FanEntityDescription, FanEntityFeature
from homeassistant.components.number import (
    NumberDeviceClass,
    NumberEntityDescription,
    NumberMode,
)
from homeassistant.components.select import SelectEntityDescription
from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.components.switch import SwitchDeviceClass, SwitchEntityDescription
from homeassistant.components.text import TextEntityDescription, TextMode
from homeassistant.const import EntityCategory
from homeassistant.helpers.entity import EntityDescription

from .const import DOMAIN
from .modbus import (
    MODBUS_REGISTER_FAN1_SPEED,
    MODBUS_REGISTER_FAN2_SPEED,
    MODBUS_REGISTER_INTERNAL_PREHEATER_DUTYCYCLE,
    MODBUS_REGISTER_WORK_TIME,
    DataClass,
    Hac1ComponentClass,
)

REQUIRED_PYMODBUS_VERSION = "3.8.3"

REQUIRED_FIRMWARE_2 = 2.70
REQUIRED_FIRMWARE_3 = 3.08

# Polling interval constants
SCAN_INTERVAL_FAST = 10  # Fast polling - legacy default, good for real-time monitoring
SCAN_INTERVAL_NORMAL = 30  # Normal polling - current default for new installations
SCAN_INTERVAL_SLOW = 60  # Slow polling - conserves bandwidth

# Minimum milliseconds that must pass after a write is executed before pending
# is cleared. If a read arrives before this time, clearing is deferred.
ACTION_PENDING_MIN_READ_DELAY_MILLISECONDS = 3000

# For config flow options
CONF_MANUFACTURER: Final = "manufacturer"
CONF_USE_DISCOVERY: Final = "use_discovery"
CONF_POLLING_SPEED: Final = "polling_speed"
POLLING_OPTIONS = {
    "fast": SCAN_INTERVAL_FAST,
    "normal": SCAN_INTERVAL_NORMAL,
    "slow": SCAN_INTERVAL_SLOW,
}

USE_MANUFACTURER_MAP = (
    DOMAIN == "dantherm"
)  # Only use manufacturer map for the dantherm domain, not for pluggit

MANUFACTURER_MAP = {
    "Bosch": {},
    "Dantherm": {
        1: "WG200",
        2: "WG300",
        3: "WG500",
        4: "HCC 2",
        5: "HCC 2 ALU",
        6: "HCV300 ALU",
        7: "HCV500 ALU",
        8: "HCV700 ALU",
        9: "HCV400 P2",
        10: "HCV400 E1",
        11: "HCV400 P1",
        12: "HCC 2 E1",
        14: "HCV400 P1-E1",
        15: "HCV460 P2",
        19: "HCV460 E1",
        21: "RCV320 P2",
        23: "HCH 5 MKII",
        26: "RCV320 P1",
        27: "RCC220 P2",
    },
    "Fränkische": {},
    "Pluggit": {
        1: "AP190",
        2: "AP310",
        3: "AP460",
        4: "AD160",
    },
}

POLLING_OPTIONS_LIST = ["fast", "normal", "slow"]

SERVICE_SET_STATE: Final = "set_state"
SERVICE_SET_CONFIGURATION: Final = "set_configuration"
SERVICE_SET_CONFIGURATION_2: Final = "set_configuration_2"
SERVICE_SET_CONFIGURATION_3: Final = "set_configuration_3"
SERVICE_FILTER_RESET: Final = "filter_reset"
SERVICE_ALARM_RESET: Final = "alarm_reset"
SERVICE_CLEAR_ADAPTIVE_EVENT_STACK: Final = "clear_adaptive_event_stack"
ATTR_DEVICE_ID: Final = "device_id"

ATTR_BYPASS_DAMPER: Final = "bypass_damper"

ATTR_CALENDAR: Final = "calendar"
CONF_LINK_TO_PRIMARY_CALENDAR: Final = "link_calendar_to_primary"

ATTR_OPERATION_SELECTION: Final = "operation_selection"
STATE_STANDBY: Final = "standby"
STATE_AUTOMATIC: Final = "automatic"
STATE_MANUAL: Final = "manual"
STATE_WEEKPROGRAM: Final = "week_program"
STATE_AWAY: Final = "away"
STATE_SUMMER: Final = "summer"
STATE_FIREPLACE: Final = "fireplace"
STATE_NIGHT: Final = "night"
STATE_BOOST: Final = "boost"
STATE_ECO: Final = "eco"
STATE_HOME: Final = "home"

ATTR_VENTILATION: Final = "ventilation"

ATTR_FAN_LEVEL_SELECTION: Final = "fan_level_selection"
ATTR_FAN_LEVEL: Final = "fan_level"
STATE_FAN_LEVEL_0: Final = "0"
STATE_FAN_LEVEL_1: Final = "1"
STATE_FAN_LEVEL_2: Final = "2"
STATE_FAN_LEVEL_3: Final = "3"
STATE_FAN_LEVEL_4: Final = "4"

STATE_LEVEL_0: Final = "level_0"
STATE_LEVEL_1: Final = "level_1"
STATE_LEVEL_2: Final = "level_2"
STATE_LEVEL_3: Final = "level_3"
STATE_LEVEL_4: Final = "level_4"

ATTR_WEEK_PROGRAM_SELECTION: Final = "week_program_selection"
STATE_WEEK_PROGRAM_1: Final = "0"
STATE_WEEK_PROGRAM_2: Final = "1"
STATE_WEEK_PROGRAM_3: Final = "2"
STATE_WEEK_PROGRAM_4: Final = "3"
STATE_WEEK_PROGRAM_5: Final = "4"
STATE_WEEK_PROGRAM_6: Final = "5"
STATE_WEEK_PROGRAM_7: Final = "6"
STATE_WEEK_PROGRAM_8: Final = "7"
STATE_WEEK_PROGRAM_9: Final = "8"
STATE_WEEK_PROGRAM_10: Final = "9"
STATE_WEEK_PROGRAM_11: Final = "10"

ATTR_BOOST_OPERATION_SELECTION: Final = "boost_operation_selection"

ATTR_ECO_OPERATION_SELECTION: Final = "eco_operation_selection"

ATTR_HOME_OPERATION_SELECTION: Final = "home_operation_selection"

ATTR_DEFAULT_OPERATION_SELECTION: Final = "default_operation_selection"

ATTR_OPERATION_MODE: Final = "operation_mode"

ATTR_ALARM: Final = "alarm"

ATTR_FAN1_SPEED: Final = "fan1_speed"
ATTR_FAN2_SPEED: Final = "fan2_speed"

ATTR_HUMIDITY = "humidity"
ATTR_HUMIDITY_LEVEL = "humidity_level"
ATTR_HUMIDITY_SETPOINT: Final = "humidity_setpoint"
ATTR_HUMIDITY_SETPOINT_SUMMER: Final = "humidity_setpoint_summer"

ATTR_AIR_QUALITY: Final = "air_quality"
ATTR_AIR_QUALITY_LEVEL: Final = "air_quality_level"
ATTR_AIR_QUALITY_LOW_THRESHOLD: Final = "air_quality_low_threshold"
ATTR_AIR_QUALITY_MIDDLE_THRESHOLD: Final = "air_quality_middle_threshold"
ATTR_AIR_QUALITY_HIGH_THRESHOLD: Final = "air_quality_high_threshold"

ATTR_EXHAUST_TEMPERATURE: Final = "exhaust_temperature"

ATTR_EXTRACT_TEMPERATURE: Final = "extract_temperature"

ATTR_SUPPLY_TEMPERATURE: Final = "supply_temperature"

ATTR_OUTDOOR_TEMPERATURE: Final = "outdoor_temperature"

ATTR_ROOM_TEMPERATURE: Final = "room_temperature"

CONF_DISABLE_TEMPERATURE_UNKNOWN: Final = "disable_temperature_unknown"

ATTR_AWAY_MODE: Final = "away_mode"

ATTR_SUMMER_MODE: Final = "summer_mode"

CONF_BOOST_MODE_TRIGGER: Final = "boost_mode_trigger"
ATTR_BOOST_MODE: Final = "boost_mode"
ATTR_BOOST_MODE_TIMEOUT: Final = "boost_mode_timeout"

CONF_ECO_MODE_TRIGGER: Final = "eco_mode_trigger"
ATTR_ECO_MODE: Final = "eco_mode"
ATTR_ECO_MODE_TIMEOUT: Final = "eco_mode_timeout"

CONF_HOME_MODE_TRIGGER: Final = "home_mode_trigger"
ATTR_HOME_MODE: Final = "home_mode"
ATTR_HOME_MODE_TIMEOUT: Final = "home_mode_timeout"

ATTR_FIREPLACE_MODE: Final = "fireplace_mode"

ATTR_NIGHT_MODE: Final = "night_mode"
ATTR_NIGHT_MODE_START_TIME: Final = "night_mode_start_time"
ATTR_NIGHT_MODE_END_TIME: Final = "night_mode_end_time"

ATTR_MANUAL_BYPASS_MODE: Final = "manual_bypass_mode"
ATTR_MANUAL_BYPASS_DURATION: Final = "manual_bypass_duration"
ATTR_BYPASS_MINIMUM_TEMPERATURE: Final = "bypass_minimum_temperature"
ATTR_BYPASS_MAXIMUM_TEMPERATURE: Final = "bypass_maximum_temperature"
ATTR_BYPASS_MINIMUM_TEMPERATURE_SUMMER: Final = "bypass_minimum_temperature_summer"
ATTR_BYPASS_MAXIMUM_TEMPERATURE_SUMMER: Final = "bypass_maximum_temperature_summer"
ATTR_DISABLE_BYPASS: Final = "disable_bypass"
ATTR_BYPASS_AVAILABLE: Final = "bypass_available"

ATTR_SENSOR_FILTERING: Final = "sensor_filtering"

ATTR_FILTER_LIFETIME: Final = "filter_lifetime"
ATTR_FILTER_REMAIN: Final = "filter_remain"
ATTR_FILTER_REMAIN_LEVEL: Final = "filter_remain_level"

ATTR_WORK_TIME: Final = "work_time"

ATTR_ADAPTIVE_STATE: Final = "adaptive_state"
STATE_NONE: Final = "none"

ATTR_INTERNAL_PREHEATER: Final = "internal_preheater"
ATTR_INTERNAL_PREHEATER_DUTYCYCLE: Final = "internal_preheater_dutycycle"

ATTR_FILTER_RESET: Final = "filter_reset"

ATTR_ALARM_RESET: Final = "alarm_reset"

ATTR_ACTIONS_PENDING: Final = "actions_pending"

ATTR_ALARM_EVENT: Final = "alarm_event"
ATTR_FILTER_EVENT: Final = "filter_event"
ALARM_EVENT_TYPE_BY_CODE: Final = {
    1: "alarm_exhaust_air_fan",
    2: "alarm_supply_air_fan",
    3: "alarm_bypass_damper",
    4: "alarm_outdoor_air",
    5: "alarm_supply_air",
    6: "alarm_extract_air",
    7: "alarm_exhaust_air",
    8: "alarm_room_air",
    9: "alarm_rh",
    10: "alarm_outdoor_temperature",
    11: "alarm_supply_temperature",
    12: "alarm_overtemperature",
    13: "alarm_communication_error",
    14: "alarm_fire",
    15: "alarm_high_waterlevel",
    16: "alarm_fire_protection",
}
ALARM_EVENT_TYPES: Final = list(ALARM_EVENT_TYPE_BY_CODE.values())

ATTR_CARBON_DIOXIDE: Final = "carbon_dioxide"
ATTR_CARBON_DIOXIDE_LOW_THRESHOLD: Final = "carbon_dioxide_low_threshold"
ATTR_CARBON_DIOXIDE_MIDDLE_THRESHOLD: Final = "carbon_dioxide_middle_threshold"
ATTR_CARBON_DIOXIDE_HIGH_THRESHOLD: Final = "carbon_dioxide_high_threshold"
ATTR_AFTER_HEATER_ACTIVE: Final = "after_heater_active"
ATTR_AFTER_HEATER_SUPPLY_SETPOINT: Final = "after_heater_supply_setpoint"
ATTR_AFTER_HEATER_EXTRACT_SETPOINT: Final = "after_heater_extract_setpoint"
ATTR_AFTER_HEATER_ROOM_SETPOINT: Final = "after_heater_room_setpoint"

ATTR_AFTER_HEATER_SUPPLY_CONTROL: Final = "after_heater_supply_control"
ATTR_AFTER_HEATER_EXTRACT_CONTROL: Final = "after_heater_extract_control"
ATTR_AFTER_HEATER_ROOM_CONTROL: Final = "after_heater_room_control"

ATTR_FEATURES: Final = "features"

CONF_DISABLE_NOTIFICATIONS: Final = "disable_notifications"
CONF_ENABLE_SENSOR_FILTERING: Final = "enable_sensor_filtering"
CONF_ENABLE_TIME_SYNCHRONIZATION: Final = "enable_time_synchronization"

OPERATION_SELECTIONS = [
    STATE_STANDBY,
    STATE_AUTOMATIC,
    STATE_MANUAL,
    STATE_WEEKPROGRAM,
    STATE_AWAY,
    STATE_SUMMER,
    STATE_FIREPLACE,
    STATE_NIGHT,
]

PRESET_MODES = [
    STATE_AUTOMATIC,
    STATE_MANUAL,
    STATE_WEEKPROGRAM,
    STATE_AWAY,
    STATE_SUMMER,
    STATE_FIREPLACE,
]

FAN_LEVEL_SELECTIONS = [
    STATE_FAN_LEVEL_0,
    STATE_FAN_LEVEL_1,
    STATE_FAN_LEVEL_2,
    STATE_FAN_LEVEL_3,
    STATE_FAN_LEVEL_4,
]

WEEK_PROGRAM_SELECTIONS = [
    STATE_WEEK_PROGRAM_1,
    STATE_WEEK_PROGRAM_2,
    STATE_WEEK_PROGRAM_3,
    STATE_WEEK_PROGRAM_4,
    STATE_WEEK_PROGRAM_5,
    STATE_WEEK_PROGRAM_6,
    STATE_WEEK_PROGRAM_7,
    STATE_WEEK_PROGRAM_8,
    STATE_WEEK_PROGRAM_9,
    STATE_WEEK_PROGRAM_10,
    STATE_WEEK_PROGRAM_11,
]

ADAPTIVE_TRIGGERS = [
    CONF_BOOST_MODE_TRIGGER,
    CONF_ECO_MODE_TRIGGER,
    CONF_HOME_MODE_TRIGGER,
]

BOOST_OPERATION_SELECTIONS = [STATE_LEVEL_2, STATE_LEVEL_3, STATE_LEVEL_4]

ECO_OPERATION_SELECTIONS = [STATE_STANDBY, STATE_LEVEL_1, STATE_LEVEL_2]

HOME_OPERATION_SELECTIONS = [
    STATE_AUTOMATIC,
    STATE_LEVEL_1,
    STATE_LEVEL_2,
    STATE_LEVEL_3,
    STATE_WEEKPROGRAM,
]

DEFAULT_OPERATION_SELECTIONS = [
    STATE_AUTOMATIC,
    STATE_LEVEL_1,
    STATE_LEVEL_2,
    STATE_LEVEL_3,
    STATE_WEEKPROGRAM,
]

STATE_PRIORITIES = {
    STATE_WEEKPROGRAM: 0,
    STATE_AUTOMATIC: 1,
    STATE_STANDBY: 2,
    STATE_LEVEL_0: 2,
    STATE_LEVEL_1: 3,
    STATE_LEVEL_2: 4,
    STATE_LEVEL_3: 5,
    STATE_LEVEL_4: 6,
    STATE_ECO: 7,
    STATE_HOME: 8,
    STATE_NIGHT: 9,
    STATE_BOOST: 10,
    STATE_AWAY: 11,
}

EVENT_WORDS = STATE_PRIORITIES


class ComponentClass(int):
    """Danterm components."""

    FP1 = 0x0001
    Week = 0x0002
    Bypass = 0x0004
    LRSwitch = 0x0008
    Internal_preheater = 0x0010
    Servo_flow = 0x0020
    RH_Senser = 0x0040
    VOC_sensor = 0x0080
    Ext_Override = 0x0100
    HAC1 = 0x0200
    HRC2 = 0x0400
    PC_Tool = 0x0800
    Apps = 0x1000
    ZeegBee = 0x2000
    DI1_Override = 0x4000
    DI2_Override = 0x8000


class CurrentUnitMode(int):
    """Dantherm current unit mode class."""

    Standby = 0
    Manual = 1
    Automatic = 2
    WeekProgram = 3
    Away = 5
    Summer = 6
    Fireplace = 9
    Night = 16


class ActiveUnitMode(int):
    """Dantherm active unit mode class."""

    Automatic = 0x0002
    Manual = 0x0004
    WeekProgram = 0x0008

    Away = StartAway = 0x0010
    EndAway = 0x8010

    Night = NightEnable = 0x0020
    NightDisable = 0x8020

    Fireplace = StartFireplace = 0x0040
    EndFireplace = 0x8040

    ManualBypass = SelectManualBypass = 0x0080
    DeselectManualBypass = 0x8080

    Summer = StartSummer = 0x0800
    EndSummer = 0x8800


class BypassDamperState(int):
    """Dantherm bypass damper state class."""

    InProgress = 1
    Opening = 64
    Opened = 255
    Closing = 32
    Closed = 0


@dataclass(frozen=True)
class DanthermEntityDescription(EntityDescription):
    """Dantherm Base Entity Description."""

    data_setaddress: int | None = None
    data_setinternal: str | None = None
    data_setclass: DataClass | None = None

    data_address: int | None = None
    data_getinternal: str | None = None
    data_default: Any | None = None
    data_allow_none: bool = False
    data_linked_state: str | None = None
    data_class: DataClass = DataClass.UInt32

    icon_zero: str | None = None

    data_exclude_if: int | float | None = None
    data_exclude_if_above: int | float | None = None
    data_exclude_if_below: int | float | None = None

    firmware_exclude_if_below: float | None = None

    data_getavailable: str | None = None
    data_getunknown: str | None = None

    component_class: int | None = None
    not_component_class: int | None = None

    hac1_component_class: Hac1ComponentClass | None = None

    entity_exclude_if: str | Collection[str] | None = None


@dataclass(frozen=True)
class DanthermButtonEntityDescription(
    DanthermEntityDescription, ButtonEntityDescription
):
    """Dantherm Button Entity Description."""


@dataclass(frozen=True)
class DanthermCalendarEntityDescription(
    DanthermEntityDescription, CalendarEntityDescription
):
    """Dantherm Calendar Entity Description."""


@dataclass(frozen=True)
class DanthermClimateEntityDescription(
    DanthermEntityDescription, ClimateEntityDescription
):
    """Dantherm Climate Entity Description."""


@dataclass(frozen=True)
class DanthermCoverEntityDescription(DanthermEntityDescription, CoverEntityDescription):
    """Dantherm Cover Entity Description."""

    supported_features: CoverEntityFeature | None = None

    state_open: int | None = None
    state_close: int | None = None
    state_stop: int | None = None

    state_opening: int | None = None
    state_opened: int | None = None
    state_closing: int | None = None
    state_closed: int | None = None


@dataclass(frozen=True)
class DanthermFanEntityDescription(DanthermEntityDescription, FanEntityDescription):
    """Dantherm Fan Entity Description."""

    supported_features: FanEntityFeature | None = None

    speed_range: tuple[int, int] | None = None
    speed_on: int | None = None
    preset_modes: list[str] | None = None


@dataclass(frozen=True)
class DanthermNumberEntityDescription(
    DanthermEntityDescription, NumberEntityDescription
):
    """Dantherm Number Entity Description."""

    data_precision: float | None = None


@dataclass(frozen=True)
class DanthermSelectEntityDescription(
    DanthermEntityDescription, SelectEntityDescription
):
    """Dantherm Select Entity Description."""

    data_bitwise_and: int | None = None


@dataclass(frozen=True)
class DanthermSensorEntityDescription(
    DanthermEntityDescription, SensorEntityDescription
):
    """Dantherm Sensor Entity Description."""

    data_precision: int | None = None


@dataclass(frozen=True)
class DanthermSwitchEntityDescription(
    DanthermEntityDescription, SwitchEntityDescription
):
    """Dantherm Switch Entity Description."""

    state_seton: int | None = None
    state_setoff: int | None = None

    state_on: int | bool = True
    icon_on: str | None = None
    state_off: int | bool = False
    icon_off: str | None = None


@dataclass(frozen=True)
class DanthermBinarySensorEntityDescription(
    DanthermEntityDescription, BinarySensorEntityDescription
):
    """Dantherm Binary Sensor Entity Description."""


@dataclass(frozen=True)
class DanthermEventEntityDescription(DanthermEntityDescription, EventEntityDescription):
    """Dantherm Event Entity Description."""

    event_types: list[str] | None = None


@dataclass(frozen=True)
class DanthermTimeTextEntityDescription(
    DanthermEntityDescription, TextEntityDescription
):
    """Dantherm Time Text Entity Description."""


BINARY_SENSORS: tuple[DanthermBinarySensorEntityDescription, ...] = (
    DanthermBinarySensorEntityDescription(
        key=ATTR_ACTIONS_PENDING,
        icon="mdi:clock-alert",
        data_getinternal=ATTR_ACTIONS_PENDING,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
    ),
    DanthermBinarySensorEntityDescription(
        key=ATTR_AFTER_HEATER_ACTIVE,
        icon="mdi:heat-wave",
        data_getinternal=ATTR_AFTER_HEATER_ACTIVE,
        component_class=ComponentClass.HAC1,
        hac1_component_class=Hac1ComponentClass.AfterHeater,
    ),
)

BUTTONS: tuple[DanthermButtonEntityDescription, ...] = (
    DanthermButtonEntityDescription(
        key=ATTR_FILTER_RESET,
        icon="mdi:restore",
        data_setinternal="filter_reset",
        data_class=DataClass.UInt32,
    ),
    DanthermButtonEntityDescription(
        key=ATTR_ALARM_RESET,
        icon="mdi:restore-alert",
        data_setinternal="alarm_reset",
        data_class=DataClass.UInt32,
    ),
)

CALENDAR: DanthermCalendarEntityDescription = DanthermCalendarEntityDescription(
    key=ATTR_CALENDAR,
    icon="mdi:calendar",
    data_getinternal=ATTR_CALENDAR,
    data_allow_none=True,
)

CLIMATES: tuple[DanthermClimateEntityDescription, ...] = (
    DanthermClimateEntityDescription(
        key=ATTR_AFTER_HEATER_SUPPLY_CONTROL,
        data_setinternal=ATTR_AFTER_HEATER_SUPPLY_CONTROL,
        data_getinternal=ATTR_AFTER_HEATER_SUPPLY_CONTROL,
        data_linked_state=ATTR_AFTER_HEATER_SUPPLY_SETPOINT,
        component_class=ComponentClass.HAC1,
        hac1_component_class=Hac1ComponentClass.AfterHeater,
    ),
    DanthermClimateEntityDescription(
        key=ATTR_AFTER_HEATER_EXTRACT_CONTROL,
        data_setinternal=ATTR_AFTER_HEATER_EXTRACT_CONTROL,
        data_getinternal=ATTR_AFTER_HEATER_EXTRACT_CONTROL,
        data_linked_state=ATTR_AFTER_HEATER_EXTRACT_SETPOINT,
        component_class=ComponentClass.HAC1,
        hac1_component_class=Hac1ComponentClass.AfterHeater,
    ),
    DanthermClimateEntityDescription(
        key=ATTR_AFTER_HEATER_ROOM_CONTROL,
        data_setinternal=ATTR_AFTER_HEATER_ROOM_CONTROL,
        data_getinternal=ATTR_AFTER_HEATER_ROOM_CONTROL,
        data_linked_state=ATTR_AFTER_HEATER_ROOM_SETPOINT,
        component_class=ComponentClass.HAC1 | ComponentClass.HRC2,
        hac1_component_class=Hac1ComponentClass.AfterHeater,
        entity_exclude_if=(
            ATTR_AFTER_HEATER_ROOM_SETPOINT,
            ATTR_ROOM_TEMPERATURE,
        ),
    ),
)

COVERS: tuple[DanthermCoverEntityDescription, ...] = (
    DanthermCoverEntityDescription(
        key=ATTR_BYPASS_DAMPER,
        icon="mdi:valve",
        supported_features=CoverEntityFeature.OPEN | CoverEntityFeature.CLOSE,
        data_getavailable=ATTR_BYPASS_AVAILABLE,
        data_setinternal=ATTR_BYPASS_DAMPER,
        data_getinternal=ATTR_BYPASS_DAMPER,
        state_opening=BypassDamperState.Opening,
        state_opened=BypassDamperState.Opened,
        state_closing=BypassDamperState.Closing,
        state_closed=BypassDamperState.Closed,
        component_class=ComponentClass.Bypass,
        device_class=CoverDeviceClass.DAMPER,
    ),
)

EVENTS: tuple[DanthermEventEntityDescription, ...] = (
    DanthermEventEntityDescription(
        key=ATTR_ALARM_EVENT,
        icon="mdi:alert-circle",
        event_types=ALARM_EVENT_TYPES,
    ),
    DanthermEventEntityDescription(
        key=ATTR_FILTER_EVENT,
        icon="mdi:air-filter",
        event_types=["filter_warning", "filter_expired"],
    ),
)

FANS: tuple[DanthermFanEntityDescription, ...] = (
    DanthermFanEntityDescription(
        key=ATTR_VENTILATION,
        icon="mdi:fan",
        supported_features=FanEntityFeature.SET_SPEED
        | FanEntityFeature.PRESET_MODE
        | FanEntityFeature.TURN_OFF
        | FanEntityFeature.TURN_ON,
        data_setinternal=ATTR_VENTILATION,
        data_getinternal=ATTR_VENTILATION,
        speed_range=(1, 4),
        speed_on=2,
        preset_modes=PRESET_MODES,
    ),
)

NUMBERS: tuple[DanthermNumberEntityDescription, ...] = (
    DanthermNumberEntityDescription(
        key=ATTR_FILTER_LIFETIME,
        icon="mdi:air-filter",
        data_setinternal=ATTR_FILTER_LIFETIME,
        data_getinternal=ATTR_FILTER_LIFETIME,
        native_max_value=360,
        native_min_value=0,
        device_class=NumberDeviceClass.DURATION,
        native_unit_of_measurement="d",
        mode=NumberMode.BOX,
        entity_registry_visible_default=True,
        entity_registry_enabled_default=False,
        entity_category=EntityCategory.CONFIG,
        not_component_class=ComponentClass.Servo_flow,
    ),
    DanthermNumberEntityDescription(
        key=ATTR_HUMIDITY_SETPOINT,
        icon="mdi:water-percent",
        data_setinternal=ATTR_HUMIDITY_SETPOINT,
        data_getinternal=ATTR_HUMIDITY_SETPOINT,
        firmware_exclude_if_below=REQUIRED_FIRMWARE_2,
        native_max_value=65,
        native_min_value=35,
        native_step=1,
        native_unit_of_measurement="%",
        mode=NumberMode.SLIDER,
        entity_registry_visible_default=True,
        entity_registry_enabled_default=False,
        entity_category=EntityCategory.CONFIG,
        component_class=ComponentClass.RH_Senser,
    ),
    DanthermNumberEntityDescription(
        key=ATTR_HUMIDITY_SETPOINT_SUMMER,
        icon="mdi:water-percent",
        data_setinternal=ATTR_HUMIDITY_SETPOINT_SUMMER,
        data_getinternal=ATTR_HUMIDITY_SETPOINT_SUMMER,
        firmware_exclude_if_below=REQUIRED_FIRMWARE_3,
        native_max_value=65,
        native_min_value=35,
        native_step=1,
        native_unit_of_measurement="%",
        mode=NumberMode.SLIDER,
        entity_registry_visible_default=True,
        entity_registry_enabled_default=False,
        entity_category=EntityCategory.CONFIG,
        component_class=ComponentClass.RH_Senser,
    ),
    DanthermNumberEntityDescription(
        key=ATTR_BYPASS_MINIMUM_TEMPERATURE,
        icon="mdi:thermometer-minus",
        data_getavailable=ATTR_BYPASS_AVAILABLE,
        data_setinternal=ATTR_BYPASS_MINIMUM_TEMPERATURE,
        data_getinternal=ATTR_BYPASS_MINIMUM_TEMPERATURE,
        firmware_exclude_if_below=REQUIRED_FIRMWARE_2,
        native_max_value=15,
        native_min_value=12,
        native_step=0.1,
        device_class=NumberDeviceClass.TEMPERATURE,
        native_unit_of_measurement="°C",
        mode=NumberMode.SLIDER,
        entity_registry_visible_default=True,
        entity_registry_enabled_default=False,
        entity_category=EntityCategory.CONFIG,
        component_class=ComponentClass.Bypass,
    ),
    DanthermNumberEntityDescription(
        key=ATTR_BYPASS_MAXIMUM_TEMPERATURE,
        icon="mdi:thermometer-plus",
        data_getavailable=ATTR_BYPASS_AVAILABLE,
        data_setinternal=ATTR_BYPASS_MAXIMUM_TEMPERATURE,
        data_getinternal=ATTR_BYPASS_MAXIMUM_TEMPERATURE,
        firmware_exclude_if_below=REQUIRED_FIRMWARE_2,
        native_max_value=27,
        native_min_value=21,
        native_step=0.1,
        device_class=NumberDeviceClass.TEMPERATURE,
        native_unit_of_measurement="°C",
        mode=NumberMode.SLIDER,
        entity_registry_visible_default=True,
        entity_registry_enabled_default=False,
        entity_category=EntityCategory.CONFIG,
        component_class=ComponentClass.Bypass,
    ),
    DanthermNumberEntityDescription(
        key=ATTR_MANUAL_BYPASS_DURATION,
        data_getavailable=ATTR_BYPASS_AVAILABLE,
        data_setinternal=ATTR_MANUAL_BYPASS_DURATION,
        data_getinternal=ATTR_MANUAL_BYPASS_DURATION,
        firmware_exclude_if_below=REQUIRED_FIRMWARE_2,
        native_max_value=480,
        native_min_value=60,
        native_step=15,
        device_class=NumberDeviceClass.DURATION,
        native_unit_of_measurement="min",
        mode=NumberMode.BOX,
        entity_registry_visible_default=True,
        entity_registry_enabled_default=False,
        entity_category=EntityCategory.CONFIG,
        component_class=ComponentClass.Bypass,
    ),
    DanthermNumberEntityDescription(
        key=ATTR_BYPASS_MINIMUM_TEMPERATURE_SUMMER,
        icon="mdi:thermometer-minus",
        data_getavailable=ATTR_BYPASS_AVAILABLE,
        data_setinternal=ATTR_BYPASS_MINIMUM_TEMPERATURE_SUMMER,
        data_getinternal=ATTR_BYPASS_MINIMUM_TEMPERATURE_SUMMER,
        firmware_exclude_if_below=REQUIRED_FIRMWARE_3,
        native_max_value=17,
        native_min_value=12,
        native_step=0.1,
        device_class=NumberDeviceClass.TEMPERATURE,
        native_unit_of_measurement="°C",
        mode=NumberMode.SLIDER,
        entity_registry_visible_default=True,
        entity_registry_enabled_default=False,
        entity_category=EntityCategory.CONFIG,
        component_class=ComponentClass.Bypass,
    ),
    DanthermNumberEntityDescription(
        key=ATTR_BYPASS_MAXIMUM_TEMPERATURE_SUMMER,
        icon="mdi:thermometer-plus",
        data_getavailable=ATTR_BYPASS_AVAILABLE,
        data_setinternal=ATTR_BYPASS_MAXIMUM_TEMPERATURE_SUMMER,
        data_getinternal=ATTR_BYPASS_MAXIMUM_TEMPERATURE_SUMMER,
        firmware_exclude_if_below=REQUIRED_FIRMWARE_3,
        native_max_value=30,
        native_min_value=21,
        native_step=0.1,
        device_class=NumberDeviceClass.TEMPERATURE,
        native_unit_of_measurement="°C",
        mode=NumberMode.SLIDER,
        entity_registry_visible_default=True,
        entity_registry_enabled_default=False,
        entity_category=EntityCategory.CONFIG,
        component_class=ComponentClass.Bypass,
    ),
    DanthermNumberEntityDescription(
        key=ATTR_AIR_QUALITY_LOW_THRESHOLD,
        icon="mdi:molecule",
        data_setinternal=ATTR_AIR_QUALITY_LOW_THRESHOLD,
        data_getinternal=ATTR_AIR_QUALITY_LOW_THRESHOLD,
        native_max_value=65535,
        native_min_value=0,
        native_step=1,
        native_unit_of_measurement="ppm",
        mode=NumberMode.BOX,
        entity_registry_visible_default=True,
        entity_registry_enabled_default=False,
        entity_category=EntityCategory.CONFIG,
        component_class=ComponentClass.VOC_sensor,
    ),
    DanthermNumberEntityDescription(
        key=ATTR_AIR_QUALITY_MIDDLE_THRESHOLD,
        icon="mdi:molecule",
        data_setinternal=ATTR_AIR_QUALITY_MIDDLE_THRESHOLD,
        data_getinternal=ATTR_AIR_QUALITY_MIDDLE_THRESHOLD,
        native_max_value=65535,
        native_min_value=0,
        native_step=1,
        native_unit_of_measurement="ppm",
        mode=NumberMode.BOX,
        entity_registry_visible_default=True,
        entity_registry_enabled_default=False,
        entity_category=EntityCategory.CONFIG,
        component_class=ComponentClass.VOC_sensor,
    ),
    DanthermNumberEntityDescription(
        key=ATTR_AIR_QUALITY_HIGH_THRESHOLD,
        icon="mdi:molecule",
        data_setinternal=ATTR_AIR_QUALITY_HIGH_THRESHOLD,
        data_getinternal=ATTR_AIR_QUALITY_HIGH_THRESHOLD,
        native_max_value=65535,
        native_min_value=0,
        native_step=1,
        native_unit_of_measurement="ppm",
        mode=NumberMode.BOX,
        entity_registry_visible_default=True,
        entity_registry_enabled_default=False,
        entity_category=EntityCategory.CONFIG,
        component_class=ComponentClass.VOC_sensor,
    ),
    DanthermNumberEntityDescription(
        key=ATTR_BOOST_MODE_TIMEOUT,
        data_default=5,
        data_precision=0,
        native_max_value=30,
        native_min_value=3,
        device_class=NumberDeviceClass.DURATION,
        native_unit_of_measurement="min",
        mode=NumberMode.BOX,
        entity_category=EntityCategory.CONFIG,
    ),
    DanthermNumberEntityDescription(
        key=ATTR_ECO_MODE_TIMEOUT,
        data_default=15,
        data_precision=0,
        native_max_value=600,
        native_min_value=15,
        device_class=NumberDeviceClass.DURATION,
        native_unit_of_measurement="min",
        mode=NumberMode.BOX,
        entity_category=EntityCategory.CONFIG,
    ),
    DanthermNumberEntityDescription(
        key=ATTR_HOME_MODE_TIMEOUT,
        data_default=60,
        data_precision=0,
        native_max_value=600,
        native_min_value=30,
        device_class=NumberDeviceClass.DURATION,
        native_unit_of_measurement="min",
        mode=NumberMode.BOX,
        entity_category=EntityCategory.CONFIG,
    ),
    DanthermNumberEntityDescription(
        key=ATTR_CARBON_DIOXIDE_LOW_THRESHOLD,
        icon="mdi:molecule-co2",
        data_setinternal=ATTR_CARBON_DIOXIDE_LOW_THRESHOLD,
        data_getinternal=ATTR_CARBON_DIOXIDE_LOW_THRESHOLD,
        native_max_value=65535,
        native_min_value=0,
        native_step=1,
        native_unit_of_measurement="ppm",
        mode=NumberMode.BOX,
        entity_registry_visible_default=True,
        entity_registry_enabled_default=False,
        entity_category=EntityCategory.CONFIG,
        component_class=ComponentClass.HAC1,
        hac1_component_class=Hac1ComponentClass.CO2Sensor,
    ),
    DanthermNumberEntityDescription(
        key=ATTR_CARBON_DIOXIDE_MIDDLE_THRESHOLD,
        icon="mdi:molecule-co2",
        data_setinternal=ATTR_CARBON_DIOXIDE_MIDDLE_THRESHOLD,
        data_getinternal=ATTR_CARBON_DIOXIDE_MIDDLE_THRESHOLD,
        native_max_value=65535,
        native_min_value=0,
        native_step=1,
        native_unit_of_measurement="ppm",
        mode=NumberMode.BOX,
        entity_registry_visible_default=True,
        entity_registry_enabled_default=False,
        entity_category=EntityCategory.CONFIG,
        component_class=ComponentClass.HAC1,
        hac1_component_class=Hac1ComponentClass.CO2Sensor,
    ),
    DanthermNumberEntityDescription(
        key=ATTR_CARBON_DIOXIDE_HIGH_THRESHOLD,
        icon="mdi:molecule-co2",
        data_setinternal=ATTR_CARBON_DIOXIDE_HIGH_THRESHOLD,
        data_getinternal=ATTR_CARBON_DIOXIDE_HIGH_THRESHOLD,
        native_max_value=65535,
        native_min_value=0,
        native_step=1,
        native_unit_of_measurement="ppm",
        mode=NumberMode.BOX,
        entity_registry_visible_default=True,
        entity_registry_enabled_default=False,
        entity_category=EntityCategory.CONFIG,
        component_class=ComponentClass.HAC1,
        hac1_component_class=Hac1ComponentClass.CO2Sensor,
    ),
    DanthermNumberEntityDescription(
        key=ATTR_AFTER_HEATER_SUPPLY_SETPOINT,
        icon="mdi:water-percent",
        data_setinternal=ATTR_AFTER_HEATER_SUPPLY_SETPOINT,
        data_getinternal=ATTR_AFTER_HEATER_SUPPLY_SETPOINT,
        native_max_value=30,
        native_min_value=0,
        native_step=1,
        native_unit_of_measurement="°C",
        mode=NumberMode.SLIDER,
        entity_registry_visible_default=True,
        entity_registry_enabled_default=False,
        entity_category=EntityCategory.CONFIG,
        component_class=ComponentClass.HAC1,
        hac1_component_class=Hac1ComponentClass.AfterHeater,
    ),
    DanthermNumberEntityDescription(
        key=ATTR_AFTER_HEATER_EXTRACT_SETPOINT,
        icon="mdi:water-percent",
        data_setinternal=ATTR_AFTER_HEATER_EXTRACT_SETPOINT,
        data_getinternal=ATTR_AFTER_HEATER_EXTRACT_SETPOINT,
        native_max_value=30,
        native_min_value=0,
        native_step=1,
        native_unit_of_measurement="°C",
        mode=NumberMode.SLIDER,
        entity_registry_visible_default=True,
        entity_registry_enabled_default=False,
        entity_category=EntityCategory.CONFIG,
        component_class=ComponentClass.HAC1,
        hac1_component_class=Hac1ComponentClass.AfterHeater,
    ),
    DanthermNumberEntityDescription(
        key=ATTR_AFTER_HEATER_ROOM_SETPOINT,
        icon="mdi:water-percent",
        data_setinternal=ATTR_AFTER_HEATER_ROOM_SETPOINT,
        data_getinternal=ATTR_AFTER_HEATER_ROOM_SETPOINT,
        native_max_value=30,
        native_min_value=0,
        native_step=1,
        native_unit_of_measurement="°C",
        mode=NumberMode.SLIDER,
        entity_registry_visible_default=True,
        entity_registry_enabled_default=False,
        entity_exclude_if=ATTR_ROOM_TEMPERATURE,
        entity_category=EntityCategory.CONFIG,
        component_class=ComponentClass.HAC1 | ComponentClass.HRC2,
        hac1_component_class=Hac1ComponentClass.AfterHeater,
    ),
)

SELECTS: tuple[DanthermSelectEntityDescription, ...] = (
    DanthermSelectEntityDescription(
        key=ATTR_OPERATION_SELECTION,
        icon="mdi:state-machine",
        data_setinternal=ATTR_OPERATION_SELECTION,
        data_getinternal=ATTR_OPERATION_SELECTION,
        options=OPERATION_SELECTIONS,
    ),
    DanthermSelectEntityDescription(
        key=ATTR_FAN_LEVEL_SELECTION,
        icon="mdi:fan",
        data_setinternal=ATTR_FAN_LEVEL,
        data_getinternal=ATTR_FAN_LEVEL,
        options=FAN_LEVEL_SELECTIONS,
    ),
    DanthermSelectEntityDescription(
        key=ATTR_WEEK_PROGRAM_SELECTION,
        icon="mdi:clock-edit",
        data_setinternal=ATTR_WEEK_PROGRAM_SELECTION,
        data_getinternal=ATTR_WEEK_PROGRAM_SELECTION,
        options=WEEK_PROGRAM_SELECTIONS,
        component_class=ComponentClass.Week,
        entity_category=EntityCategory.CONFIG,
        entity_registry_visible_default=True,
        entity_registry_enabled_default=False,
    ),
    DanthermSelectEntityDescription(
        key=ATTR_BOOST_OPERATION_SELECTION,
        icon="mdi:state-machine",
        data_default=STATE_LEVEL_3,
        options=BOOST_OPERATION_SELECTIONS,
        entity_category=EntityCategory.CONFIG,
    ),
    DanthermSelectEntityDescription(
        key=ATTR_ECO_OPERATION_SELECTION,
        icon="mdi:state-machine",
        data_default=STATE_LEVEL_1,
        options=ECO_OPERATION_SELECTIONS,
        entity_category=EntityCategory.CONFIG,
    ),
    DanthermSelectEntityDescription(
        key=ATTR_HOME_OPERATION_SELECTION,
        icon="mdi:state-machine",
        data_default=STATE_AUTOMATIC,
        options=HOME_OPERATION_SELECTIONS,
        entity_category=EntityCategory.CONFIG,
    ),
)

SENSORS: tuple[DanthermSensorEntityDescription, ...] = (
    DanthermSensorEntityDescription(
        key=ATTR_OPERATION_MODE,
        data_getinternal="current_unit_mode",
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    DanthermSensorEntityDescription(
        key=ATTR_ALARM,
        icon="mdi:alert-circle",
        icon_zero="mdi:alert-circle-check",
        data_getinternal=ATTR_ALARM,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    DanthermSensorEntityDescription(
        key=ATTR_FAN_LEVEL,
        icon_zero="mdi:fan-off",
        data_getinternal=ATTR_FAN_LEVEL,
    ),
    DanthermSensorEntityDescription(
        key=ATTR_FAN1_SPEED,
        icon="mdi:fan",
        icon_zero="mdi:fan-off",
        data_class=DataClass.Float32,
        data_address=MODBUS_REGISTER_FAN1_SPEED,
        native_unit_of_measurement="rpm",
        data_precision=0,
        state_class=SensorStateClass.MEASUREMENT,
        entity_registry_visible_default=True,
        entity_registry_enabled_default=False,
    ),
    DanthermSensorEntityDescription(
        key=ATTR_FAN2_SPEED,
        icon="mdi:fan",
        icon_zero="mdi:fan-off",
        data_class=DataClass.Float32,
        data_address=MODBUS_REGISTER_FAN2_SPEED,
        native_unit_of_measurement="rpm",
        data_precision=0,
        state_class=SensorStateClass.MEASUREMENT,
        entity_registry_visible_default=True,
        entity_registry_enabled_default=False,
    ),
    DanthermSensorEntityDescription(
        key=ATTR_HUMIDITY,
        data_getinternal=ATTR_HUMIDITY,
        data_exclude_if=0,
        native_unit_of_measurement="%",
        device_class=SensorDeviceClass.HUMIDITY,
        state_class=SensorStateClass.MEASUREMENT,
        component_class=ComponentClass.RH_Senser,
    ),
    DanthermSensorEntityDescription(
        key=ATTR_HUMIDITY_LEVEL,
        data_getinternal=ATTR_HUMIDITY_LEVEL,
        icon="mdi:water-percent",
        entity_registry_visible_default=True,
        entity_registry_enabled_default=False,
        component_class=ComponentClass.RH_Senser,
    ),
    DanthermSensorEntityDescription(
        key=ATTR_AIR_QUALITY,
        data_getinternal=ATTR_AIR_QUALITY,
        icon="mdi:molecule",
        data_exclude_if=0,
        native_unit_of_measurement="ppm",
        device_class=SensorDeviceClass.CO2,
        state_class=SensorStateClass.MEASUREMENT,
        component_class=ComponentClass.VOC_sensor,
    ),
    DanthermSensorEntityDescription(
        key=ATTR_AIR_QUALITY_LEVEL,
        data_getinternal=ATTR_AIR_QUALITY_LEVEL,
        icon="mdi:molecule",
        entity_registry_visible_default=True,
        entity_registry_enabled_default=False,
        component_class=ComponentClass.VOC_sensor,
    ),
    DanthermSensorEntityDescription(
        key=ATTR_EXHAUST_TEMPERATURE,
        data_getinternal=ATTR_EXHAUST_TEMPERATURE,
        data_getunknown=ATTR_EXHAUST_TEMPERATURE,
        native_unit_of_measurement="°C",
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    DanthermSensorEntityDescription(
        key=ATTR_EXTRACT_TEMPERATURE,
        data_getinternal=ATTR_EXTRACT_TEMPERATURE,
        native_unit_of_measurement="°C",
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    DanthermSensorEntityDescription(
        key=ATTR_SUPPLY_TEMPERATURE,
        data_getinternal=ATTR_SUPPLY_TEMPERATURE,
        data_getunknown=ATTR_SUPPLY_TEMPERATURE,
        native_unit_of_measurement="°C",
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    DanthermSensorEntityDescription(
        key=ATTR_OUTDOOR_TEMPERATURE,
        data_getinternal=ATTR_OUTDOOR_TEMPERATURE,
        data_getunknown=ATTR_OUTDOOR_TEMPERATURE,
        native_unit_of_measurement="°C",
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    DanthermSensorEntityDescription(
        key=ATTR_ROOM_TEMPERATURE,
        data_getinternal=ATTR_ROOM_TEMPERATURE,
        data_exclude_if_above=70,
        data_exclude_if_below=-40,
        native_unit_of_measurement="°C",
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        entity_registry_visible_default=True,
        entity_registry_enabled_default=False,
        component_class=ComponentClass.HRC2,
    ),
    DanthermSensorEntityDescription(
        key=ATTR_FILTER_REMAIN,
        icon="mdi:air-filter",
        data_getinternal=ATTR_FILTER_REMAIN,
        native_unit_of_measurement="d",
        suggested_display_precision=0,
        suggested_unit_of_measurement="d",
        device_class=SensorDeviceClass.DURATION,
        not_component_class=ComponentClass.Servo_flow,
    ),
    DanthermSensorEntityDescription(
        key=ATTR_FILTER_REMAIN_LEVEL,
        icon="mdi:air-filter",
        data_getinternal=ATTR_FILTER_REMAIN_LEVEL,
        entity_registry_visible_default=True,
        # Entity will be enabled by default if Servo_flow is present, see sensor.py
        entity_registry_enabled_default=False,
    ),
    DanthermSensorEntityDescription(
        key=ATTR_WORK_TIME,
        icon="mdi:progress-clock",
        data_class=DataClass.UInt32,
        data_address=MODBUS_REGISTER_WORK_TIME,
        native_unit_of_measurement="h",
        suggested_display_precision=0,
        suggested_unit_of_measurement="h",
        device_class=SensorDeviceClass.DURATION,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_visible_default=True,
        entity_registry_enabled_default=False,
    ),
    DanthermSensorEntityDescription(
        key=ATTR_INTERNAL_PREHEATER_DUTYCYCLE,
        icon="mdi:heating-coil",
        data_address=MODBUS_REGISTER_INTERNAL_PREHEATER_DUTYCYCLE,
        data_class=DataClass.UInt32,
        device_class=NumberDeviceClass.POWER_FACTOR,
        native_unit_of_measurement="%",
        entity_registry_visible_default=True,
        entity_registry_enabled_default=False,
        component_class=ComponentClass.Internal_preheater,
    ),
    DanthermSensorEntityDescription(
        key=ATTR_ADAPTIVE_STATE,
        icon="mdi:information",
        data_getinternal=ATTR_ADAPTIVE_STATE,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    DanthermSensorEntityDescription(
        key=ATTR_CARBON_DIOXIDE,
        icon="mdi:molecule-co2",
        data_getinternal=ATTR_CARBON_DIOXIDE,
        data_exclude_if=0,
        native_unit_of_measurement="ppm",
        device_class=SensorDeviceClass.CO2,
        state_class=SensorStateClass.MEASUREMENT,
        component_class=ComponentClass.HAC1,
        hac1_component_class=Hac1ComponentClass.CO2Sensor,
    ),
    # DanthermSensorEntityDescription(
    #    key=ATTR_FEATURES,
    #    icon="mdi:function",
    #    data_getinternal=ATTR_FEATURES,
    #    entity_category=EntityCategory.DIAGNOSTIC,
    # ),
)

SWITCHES: tuple[DanthermSwitchEntityDescription, ...] = (
    DanthermSwitchEntityDescription(
        key=ATTR_AWAY_MODE,
        data_setinternal="active_unit_mode",
        data_getinternal=ATTR_AWAY_MODE,
        state_on=ActiveUnitMode.StartAway,
        icon_on="mdi:bag-suitcase",
        state_off=ActiveUnitMode.EndAway,
        icon_off="mdi:bag-suitcase-off",
        device_class=SwitchDeviceClass.SWITCH,
    ),
    DanthermSwitchEntityDescription(
        key=ATTR_NIGHT_MODE,
        data_setinternal="active_unit_mode",
        data_getinternal="active_unit_mode",
        state_on=ActiveUnitMode.NightEnable,
        icon_on="mdi:sleep",
        state_off=ActiveUnitMode.NightDisable,
        icon_off="mdi:sleep-off",
        device_class=SwitchDeviceClass.SWITCH,
        entity_category=EntityCategory.CONFIG,
    ),
    DanthermSwitchEntityDescription(
        key=ATTR_FIREPLACE_MODE,
        data_setinternal="active_unit_mode",
        data_getinternal=ATTR_FIREPLACE_MODE,
        state_seton=ActiveUnitMode.StartFireplace,
        icon_on="mdi:fireplace",
        state_setoff=ActiveUnitMode.EndFireplace,
        icon_off="mdi:fireplace-off",
        entity_exclude_if=ATTR_FIREPLACE_MODE,
        device_class=SwitchDeviceClass.SWITCH,
    ),
    DanthermSwitchEntityDescription(
        key=ATTR_MANUAL_BYPASS_MODE,
        data_getavailable=ATTR_BYPASS_AVAILABLE,
        data_setinternal="active_unit_mode",
        data_getinternal="active_unit_mode",
        state_on=ActiveUnitMode.SelectManualBypass,
        icon_on="mdi:hand-back-right",
        state_off=ActiveUnitMode.DeselectManualBypass,
        icon_off="mdi:hand-back-right-off",
        component_class=ComponentClass.Bypass,
        device_class=SwitchDeviceClass.SWITCH,
    ),
    DanthermSwitchEntityDescription(
        key=ATTR_SUMMER_MODE,
        data_setinternal="active_unit_mode",
        data_getinternal=ATTR_SUMMER_MODE,
        state_seton=ActiveUnitMode.StartSummer,
        icon_on="mdi:weather-sunny",
        state_setoff=ActiveUnitMode.EndSummer,
        icon_off="mdi:weather-sunny-off",
        device_class=SwitchDeviceClass.SWITCH,
    ),
    DanthermSwitchEntityDescription(
        key=ATTR_BOOST_MODE,
        data_default=False,
        icon_on="mdi:rocket-launch",
        icon_off="mdi:rocket",
        device_class=SwitchDeviceClass.SWITCH,
    ),
    DanthermSwitchEntityDescription(
        key=ATTR_ECO_MODE,
        data_default=False,
        icon_on="mdi:leaf",
        icon_off="mdi:leaf-off",
        device_class=SwitchDeviceClass.SWITCH,
    ),
    DanthermSwitchEntityDescription(
        key=ATTR_HOME_MODE,
        data_default=False,
        icon_on="mdi:home",
        icon_off="mdi:home-off",
        device_class=SwitchDeviceClass.SWITCH,
    ),
    DanthermSwitchEntityDescription(
        key=ATTR_DISABLE_BYPASS,
        data_setinternal=ATTR_DISABLE_BYPASS,
        data_getinternal=ATTR_DISABLE_BYPASS,
        firmware_exclude_if_below=REQUIRED_FIRMWARE_2,
        icon_on="mdi:repeat-off",
        icon_off="mdi:repeat",
        component_class=ComponentClass.Bypass,
        device_class=SwitchDeviceClass.SWITCH,
        entity_category=EntityCategory.CONFIG,
        entity_registry_visible_default=True,
        entity_registry_enabled_default=False,
    ),
)

TIMETEXTS: tuple[DanthermTimeTextEntityDescription, ...] = (
    DanthermTimeTextEntityDescription(
        key=ATTR_NIGHT_MODE_START_TIME,
        icon="mdi:clock-start",
        data_setinternal=ATTR_NIGHT_MODE_START_TIME,
        data_getinternal=ATTR_NIGHT_MODE_START_TIME,
        mode=TextMode.TEXT,
        entity_category=EntityCategory.CONFIG,
        entity_registry_visible_default=True,
        entity_registry_enabled_default=False,
    ),
    DanthermTimeTextEntityDescription(
        key=ATTR_NIGHT_MODE_END_TIME,
        icon="mdi:clock-end",
        data_setinternal=ATTR_NIGHT_MODE_END_TIME,
        data_getinternal=ATTR_NIGHT_MODE_END_TIME,
        mode=TextMode.TEXT,
        entity_category=EntityCategory.CONFIG,
        entity_registry_visible_default=True,
        entity_registry_enabled_default=False,
    ),
)
