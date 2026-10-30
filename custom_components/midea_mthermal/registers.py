"""Register map, encodings and lookup tables for the Midea M-Thermal wired controller.

Source: Midea Modbus mapping table V4.7 (wired controller) plus field notes from
https://github.com/mkroiss/midea-thermal-artic-r290-modbus.

Layout
------
0-22     control registers, read/write, bulk read works
100-199  operating parameters, read only, bulk read works
200-290  parameter settings, 200-208 read only, 209+ read/write;
         bulk reads are rejected by some firmware, the coordinator falls back
         to single-register reads automatically.

Encodings
---------
* Negative values are 16-bit two's complement.
* Several registers pack two bytes: Zone 1 in the low byte, Zone 2 in the high byte.
* 32-bit counters are split over two registers: (high << 16 | low) / 100.
* Register 189 bit 8 selects the temperature resolution. 0 = 1 C steps,
  1 = 0.1 C steps for the temperature sensors / temperature parameters
  (marked "temp" in the entity tables) and x2 for the setpoint registers
  2 and 277 (marked "half_res").
* 0x7F (1 C mode) / 0x7FFF (0.1 C mode) mark an invalid temperature. Some
  sensors also report 0xFFFF or 0xFF when not fitted.
"""

from __future__ import annotations

# --- Control registers (0-22) -------------------------------------------------
REG_POWER = 0  # bit0 room thermostat, bit1 zone 1, bit2 DHW, bit3 zone 2
REG_MODE = 1  # 1 auto, 2 cooling, 3 heating
REG_T1S_PACKED = 2  # zone 1 low byte, zone 2 high byte
REG_TAS = 3  # room air setpoint, protocol value = actual * 2
REG_T5S = 4  # DHW setpoint
REG_FUNCTION = 5  # bit field, see FUNCTION_BITS
REG_CURVE_PACKED = 6
REG_FORCED_DHW = 7
REG_FORCED_TBH = 8
REG_FORCED_IBH = 9
REG_SPECIAL_FUNCTION = 10
REG_T1S_ZONE1 = 11
REG_T1S_ZONE2 = 12
REG_T_ANTILOCK = 13
REG_POWER_ZONE2 = 14
REG_POWER_DHW = 15
REG_POWER_ZONE1 = 16
REG_POWER_ROOM = 17
REG_CURVE_ZONE1 = 18
REG_CURVE_ZONE2 = 19
REG_SILENT_LEVEL = 20
REG_FUNCTION_INQUIRY = 21

POWER_BIT_ROOM = 0
POWER_BIT_ZONE1 = 1
POWER_BIT_DHW = 2
POWER_BIT_ZONE2 = 3

MODE_AUTO = 1
MODE_COOLING = 2
MODE_HEATING = 3

# --- Operating parameters (100-199) --------------------------------------------
REG_COMPRESSOR_FREQ = 100
REG_OPERATING_STATE = 101  # 0 off, 2 cooling, 3 heating
REG_TW_IN = 104
REG_TW_OUT = 105
REG_T4_OUTDOOR = 107
REG_T1_OUTLET = 110
REG_TW2 = 111
REG_TA_ROOM = 114
REG_T5_DHW = 115
REG_ERROR = 124
REG_STATUS1 = 128
REG_LOAD_OUTPUT = 129
REG_IDU_VERSION = 130
REG_HMI_VERSION = 131
REG_UNIT_CAPACITY = 123
REG_PROTOCOL_VERSION = 187
REG_ERROR2 = 188
REG_STATUS2 = 189  # bit7 three phase, bit8 temperature resolution 0.1 C
REG_SUBMODEL = 190
REG_STATUS3 = 198
REG_OPERATION_MODE = 199  # 0 off, 2 cooling, 3 heating, 5 DHW

# --- Parameter settings (200-290) ----------------------------------------------
REG_T1S_COOL_MAX = 201
REG_T1S_COOL_MIN = 202
REG_T1S_HEAT_MAX = 203
REG_T1S_HEAT_MIN = 204
REG_TAS_MAX = 205  # protocol value = actual * 2
REG_TAS_MIN = 206
REG_T5S_MAX = 207
REG_T5S_MIN = 208
REG_PARAM1 = 210
REG_PARAM2 = 211
REG_EMISSION_TYPE = 272
REG_SOLAR = 273

PARAM1_BIT_DHW_PRIORITY = 0
PARAM1_BIT_HEATING_ENABLE = 7
PARAM1_BIT_COOLING_ENABLE = 9
PARAM1_BIT_ROOM_TEMP_FUNC = 4
PARAM1_BIT_ROOM_THERMOSTAT = 3
PARAM1_BIT_DHW_FUNC = 15
PARAM2_BIT_TBT = 1
PARAM2_BIT_DOUBLE_ZONE = 3
PARAM2_BIT_SOLAR_KIT = 9
STATUS3_BIT_IBH = 10
STATUS3_BIT_AHS = 14
STATUS3_BIT_TBH = 15

CONTROL_BLOCK = (0, 23)
OPERATING_BLOCK = (100, 100)
PARAMS_RANGE = (200, 290)

TEMP_INVALID_LOW_RES = 0x7F
TEMP_INVALID_HIGH_RES = 0x7FFF
NOT_FITTED_16 = 0xFFFF
NOT_FITTED_8 = 0xFF

# Fallback setpoint limits when registers 201-208 are not readable.
DEFAULT_T1S_COOL = (5, 25)
DEFAULT_T1S_HEAT = (25, 55)
DEFAULT_TAS = (17, 30)
DEFAULT_T5S = (20, 70)


def to_signed(value: int) -> int:
    """Convert a 16-bit register value to a signed integer."""
    return value - 0x10000 if value & 0x8000 else value


def to_unsigned(value: int) -> int:
    """Convert a signed integer to a 16-bit register value."""
    return value & 0xFFFF


# --- Lookup tables -------------------------------------------------------------
OPERATING_STATE_NAMES = {0: "idle", 2: "cooling", 3: "heating"}
OPERATION_MODE_NAMES = {0: "off", 2: "cooling", 3: "heating", 5: "dhw"}
MODE_NAMES = {MODE_AUTO: "auto", MODE_COOLING: "cooling", MODE_HEATING: "heating"}
SILENT_LEVEL_NAMES = {0: "level_1", 1: "level_2", 2: "boost"}
FORCED_NAMES = {0: "normal", 1: "forced_on", 2: "forced_off"}
EMISSION_NAMES = {0: "underfloor", 1: "fan_coil", 2: "radiator"}
SOLAR_FUNCTION_NAMES = {0: "none", 1: "solar_and_heat_pump", 2: "solar_only"}
CURVE_NAMES = {i: str(i) for i in range(1, 10)}

HYDRAULIC_SUBMODELS = {
    0: "R32-P",
    1: "Aqua",
    2: "C-R32-P",
    3: "R290-A",
    4: "R290-N",
    5: "C-R290-A",
    6: "C-R290-N",
    7: "R32-A",
    8: "C-R32-A",
    9: "R290-M",
    10: "R32-H",
}

# Error code table 1 (register 124): value -> (display code, description)
ERROR_CODES: dict[int, tuple[str, str]] = {
    0: ("OK", "No error"),
    1: ("E0", "Water flow fault (E8 displayed 3 times)"),
    2: ("E1", "Phase loss or neutral/live wire reversed (three phase unit)"),
    3: ("E2", "Communication fault between controller and hydraulic module"),
    4: ("E3", "Final outlet water temperature sensor (T1) fault"),
    5: ("E4", "Water tank temperature sensor (T5) fault"),
    6: ("E5", "Condenser outlet refrigerant temperature sensor (T3) fault"),
    7: ("E6", "Ambient temperature sensor (T4) fault"),
    8: ("E7", "Buffer tank upper temperature sensor (Tbt1) fault"),
    9: ("E8", "Water flow failure"),
    10: ("E9", "Suction temperature sensor (Th) fault"),
    11: ("EA", "Discharge temperature sensor (Tp) fault"),
    12: ("Eb", "Solar temperature sensor (Tsolar) fault"),
    13: ("Ec", "Buffer tank lower temperature sensor (Tbt2) fault"),
    14: ("Ed", "Inlet water temperature sensor (Tw_in) malfunction"),
    15: ("EE", "Hydraulic module EEPROM failure"),
    20: ("P0", "Low pressure switch protection"),
    21: ("P1", "High pressure switch protection"),
    23: ("P3", "Compressor overcurrent protection"),
    24: ("P4", "High discharge temperature protection"),
    25: ("P5", "|Tw_out - Tw_in| too big protection"),
    26: ("P6", "Inverter module protection"),
    31: ("Pb", "Anti-freeze mode"),
    33: ("Pd", "High temperature protection of condenser refrigerant outlet"),
    38: ("PP", "Tw_out - Tw_in unusual protection"),
    39: ("H0", "Communication fault between PCB B and hydraulic module main board"),
    40: ("H1", "Communication fault between inverter PCB A and main control PCB B"),
    41: ("H2", "Refrigerant liquid temperature sensor (T2) fault"),
    42: ("H3", "Refrigerant gas temperature sensor (T2B) fault"),
    43: ("H4", "Three times P6 (L0/L1) protection"),
    44: ("H5", "Room temperature sensor (Ta) fault"),
    45: ("H6", "DC fan motor fault"),
    46: ("H7", "Voltage protection"),
    47: ("H8", "Pressure sensor fault"),
    48: ("H9", "Zone 2 outlet water temperature sensor (Tw2) fault"),
    49: ("HA", "Outlet water temperature sensor (Tw_out) fault"),
    50: ("Hb", "3 times PP protection and Tw_out < 7 C"),
    52: ("Hd", "Communication fault between parallel hydraulic modules"),
    53: ("HE", "Communication error between main board and thermostat transfer board"),
    54: ("HF", "Inverter module board EEPROM fault"),
    55: ("HH", "H6 displayed 10 times in 2 hours"),
    57: ("HP", "Low pressure protection (Pe < 0.6) occurred 3 times in 1 hour"),
    65: ("C7", "Transducer module temperature too high protection"),
    112: ("bH", "PED PCB fault"),
    116: ("F1", "Low DC bus voltage protection"),
    134: ("L0", "Module protection"),
    135: ("L1", "DC bus low voltage protection"),
    136: ("L2", "DC bus high voltage protection"),
    138: ("L4", "MCE fault"),
    139: ("L5", "Zero speed protection"),
    141: ("L7", "Phase sequence fault"),
    142: ("L8", "Speed difference > 15 Hz between front and back clock"),
    143: ("L9", "Speed difference > 15 Hz between real and set speed"),
}

# Error code table 2 (register 188): groups of 20 codes share a letter.
_ERROR2_LETTERS = "AbCEFHLJnPrtU"
_ERROR2_DIGITS = "0123456789ABCDEFHLPU"


def decode_error_code_2(value: int) -> str | None:
    """Decode register 188 into a display code such as 'C7' or None if no error."""
    code = value & 0xFF
    if code == 0:
        return None
    group, index = divmod(code - 1, 20)
    if group >= len(_ERROR2_LETTERS):
        return f"?{code}"
    return f"{_ERROR2_LETTERS[group]}{_ERROR2_DIGITS[index]}"


def error_text(value: int | None) -> str | None:
    """Return a human readable text for register 124."""
    if value is None:
        return None
    if value in ERROR_CODES:
        code, text = ERROR_CODES[value]
        return text if value == 0 else f"{code}: {text}"
    return f"Unknown error {value}"


def error_code(value: int | None) -> str | None:
    """Return the short display code (E0, P1, ...) for register 124."""
    if value is None:
        return None
    if value in ERROR_CODES:
        return ERROR_CODES[value][0]
    return str(value)
