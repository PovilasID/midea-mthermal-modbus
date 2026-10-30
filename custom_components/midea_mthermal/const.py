"""Constants for the Midea M-Thermal (Modbus) integration."""

from __future__ import annotations

from homeassistant.const import Platform

DOMAIN = "midea_mthermal"
MANUFACTURER = "Midea"

CONF_UNIT_ID = "unit_id"
CONF_PROTOCOL = "protocol"
CONF_PARAMS_SCAN_INTERVAL = "params_scan_interval"
CONF_REQUEST_GAP = "request_gap"

PROTOCOL_TCP = "tcp"
PROTOCOL_RTU_OVER_TCP = "rtu_over_tcp"
PROTOCOLS = [PROTOCOL_TCP, PROTOCOL_RTU_OVER_TCP]

DEFAULT_NAME = "Midea Heat Pump"
DEFAULT_PORT = 8899
DEFAULT_UNIT_ID = 1
DEFAULT_SCAN_INTERVAL = 30
DEFAULT_PARAMS_SCAN_INTERVAL = 300
DEFAULT_TIMEOUT = 5.0
DEFAULT_REQUEST_GAP = 0.05

MIN_SCAN_INTERVAL = 10
MIN_PARAMS_SCAN_INTERVAL = 60

PLATFORMS: list[Platform] = [
    Platform.BINARY_SENSOR,
    Platform.CLIMATE,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.SENSOR,
    Platform.SWITCH,
    Platform.WATER_HEATER,
]

SERVICE_WRITE_REGISTER = "write_register"
SERVICE_READ_REGISTER = "read_register"
ATTR_ADDRESS = "address"
ATTR_VALUE = "value"
ATTR_COUNT = "count"
ATTR_DEVICE_ID = "device_id"
