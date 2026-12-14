"""Sabiana CB-Touch BLE protocol, without Home Assistant imports."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
import hashlib

SERVICE_UUID = "3350091a-ccc4-7799-994a-67623d4bffdc"
CHAR_UUID = "ed751d41-3a1b-f9a8-7342-c3e145e4b6bd"

PAIR_REQUEST = bytes([0x05, 0x05, 0x05])
KEY_LENGTH = 10

CMD_READ_STATUS = bytes.fromhex("010308000014")
CMD_WRITE_SETTINGS_PREFIX = bytes.fromhex("0110090000050A")

MODE_COOL = 0
MODE_HEAT = 1
MODE_AUTO = 2
MODE_FAN_ONLY = 3
MODE_OFF = 4

FAN_AUTO = 4
FAN_LINEAR_MIN = 20
FAN_LINEAR_MAX = 110
FAN_LINEAR_STEP = 5

MODEL_NAMES = {
    "5020": "Whisper CFF-ECM Touch",
    "5021": "Whisper CFF-ECM ECO",
    "5022": "Whisper CFF-ECM",
    "5023": "Whisper CFF-ECM",
    "5025": "Whisper CFF-ECM",
}

ALARM_BITS = {
    0: "t1_fault",
    1: "t2_fault",
    2: "t3_fault",
    3: "condensate",
    5: "tmb_probe",
    6: "clock_fault",
    7: "frost",
    8: "cooling_not_possible",
}


class ProtocolError(Exception):
    """A reply from the unit could not be understood."""


def sign(cmd: bytes, key: bytes) -> bytes:
    """Return the 8-byte tag: the last 8 bytes of SHA-256(cmd + key)."""
    return hashlib.sha256(cmd + key).digest()[24:32]


def wrap(cmd: bytes, key: bytes) -> bytes:
    """Build the GATT write value for a Modbus frame (without CRC)."""
    body = cmd + sign(cmd, key)
    return bytes([0x06, len(body), 0x00]) + body


def unwrap_reply(value: bytes) -> bytes:
    """Return the Modbus reply (with CRC) from a GATT read value."""
    if len(value) < 3 or value[0] != 0x06:
        raise ProtocolError(f"unexpected reply {value.hex()}")
    length = value[1]
    body = value[3 : 3 + length]
    if len(body) != length:
        raise ProtocolError(f"short reply {value.hex()}")
    return body


def modbus_crc(data: bytes) -> int:
    crc = 0xFFFF
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ 0xA001 if crc & 1 else crc >> 1
    return crc


def status_from_reply(value: bytes) -> bytes:
    """Return the 40-byte status block from the reply to CMD_READ_STATUS."""
    body = unwrap_reply(value)
    if len(body) < 45 or body[0:3] != bytes([0x01, 0x03, 0x28]):
        raise ProtocolError(f"not a status reply {value.hex()}")
    frame, crc = body[:43], int.from_bytes(body[43:45], "little")
    if modbus_crc(frame) != crc:
        raise ProtocolError(f"bad CRC in {value.hex()}")
    return frame[3:43]


def check_write_reply(value: bytes) -> None:
    body = unwrap_reply(value)
    if len(body) < 6 or body[0:2] != bytes([0x01, 0x10]):
        raise ProtocolError(f"write refused {value.hex()}")


def _word(block: bytes, n: int) -> int:
    """Word n (1-based), big-endian, unsigned."""
    return int.from_bytes(block[2 * n - 2 : 2 * n], "big")


def _bits(value: int) -> list[bool]:
    return [bool(value >> i & 1) for i in range(16)]


def _signed(value: int) -> int:
    return value - 0x10000 if value >= 0x8000 else value


def _fw(value: int) -> str:
    return f"{value >> 8}.{value & 0xFF:02d}"


def pack_clock(now: datetime) -> int:
    """Pack weekday (Mon = 1 … Sun = 7), hour and minute like the app."""
    return (now.isoweekday() & 0x7) | (now.hour & 0x1F) << 3 | (now.minute & 0x3F) << 8


def unpack_clock(value: int) -> tuple[int, int, int]:
    return value & 0x7, value >> 3 & 0x1F, value >> 8 & 0x3F


def fan_to_level(fan: int) -> float | None:
    """Fan byte → app level 1.0 … 10.0, None for auto."""
    if fan == FAN_AUTO:
        return None
    if fan >= FAN_LINEAR_MIN:
        return (fan - 10) / 10
    # old 3-speed values, mapped the way the app maps them for 1–10 units
    return {1: 1.0, 2: 5.0, 3: 10.0}.get(fan, 1.0)


def level_to_fan(level: float | None) -> int:
    if level is None:
        return FAN_AUTO
    fan = int(round(level * 10)) + 10
    fan = max(FAN_LINEAR_MIN, min(FAN_LINEAR_MAX, fan))
    return fan - (fan - FAN_LINEAR_MIN) % FAN_LINEAR_STEP


@dataclass
class Status:
    """Decoded 40-byte status block (decode() of the app's "vent" class)."""

    raw: bytes
    model: str
    fw_main: str
    fw_ble: str
    fw_ext: str
    mode: int
    fan: int
    on: bool
    thermo_request: bool
    auto_available: bool
    night: bool
    remote_on_off: bool
    remote_season: bool
    electric_heater: bool
    timer: bool
    window_open: bool
    room_temp: float
    setpoint_cool: float
    setpoint_heat: float
    setpoint_auto: float
    range_cool: tuple[float, float]
    range_heat: tuple[float, float]
    alarms: list[str] = field(default_factory=list)
    clock: tuple[int, int, int] = (0, 0, 0)

    @property
    def model_name(self) -> str:
        return MODEL_NAMES.get(self.model, f"Sabiana {self.model}")

    def setpoint_for(self, mode: int) -> float | None:
        if mode == MODE_COOL:
            return self.setpoint_cool
        if mode == MODE_HEAT:
            return self.setpoint_heat
        if mode == MODE_AUTO:
            return self.setpoint_auto
        return None


def decode_status(block: bytes) -> Status:
    if len(block) < 34:
        raise ProtocolError(f"status block too short: {block.hex()}")
    model = f"{_word(block, 1):04X}"
    w3 = _word(block, 3)
    flags = _bits(_word(block, 4))
    on = flags[0]
    if model in ("500B", "500C"):
        remote_on_off = flags[8]
    else:
        remote_on_off = not flags[8]
    if on and remote_on_off:
        on = False
    w10, w11 = _word(block, 10), _word(block, 11)
    alarm_bits = _bits(_word(block, 13))
    return Status(
        raw=bytes(block),
        model=model,
        fw_main=_fw(_word(block, 2)),
        fw_ble=_fw(_word(block, 15)),
        fw_ext=_fw(_word(block, 16)),
        mode=w3 & 0xFF,
        fan=w3 >> 8,
        on=on,
        thermo_request=flags[1],
        auto_available=flags[2],
        night=flags[7],
        remote_on_off=remote_on_off,
        remote_season=flags[9],
        electric_heater=flags[11],
        timer=flags[12],
        window_open=flags[14],
        room_temp=_signed(_word(block, 6)) / 10,
        setpoint_cool=_signed(_word(block, 7)) / 10,
        setpoint_heat=_signed(_word(block, 8)) / 10,
        setpoint_auto=_signed(_word(block, 9)) / 10,
        range_cool=(((w10 & 0xFF) + 100) / 10, ((w10 >> 8) + 100) / 10),
        range_heat=(((w11 & 0xFF) + 100) / 10, ((w11 >> 8) + 100) / 10),
        alarms=[name for bit, name in ALARM_BITS.items() if alarm_bits[bit]],
        clock=unpack_clock(_word(block, 14)),
    )


@dataclass
class Settings:
    """What the settings command carries (doSendCmd of the app)."""

    on: bool
    mode: int
    fan: int
    setpoint: float | None
    night: bool
    timer: bool


def encode_settings(settings: Settings, now: datetime) -> bytes:
    """Return the full Modbus frame that writes the settings."""
    mode = settings.mode if settings.on else MODE_OFF
    w1 = (settings.fan & 0xFF) << 8 | (mode & 0xFF)
    setpoint = settings.setpoint if settings.mode != MODE_FAN_ONLY else None
    w2 = int(round((setpoint or 0) * 10)) & 0xFFFF
    w3 = 0xFF00  # no flap on these units
    w4 = pack_clock(now)
    w5 = (1 if settings.timer else 0) | (2 if settings.night else 0)
    data = b"".join(w.to_bytes(2, "big") for w in (w1, w2, w3, w4, w5))
    return CMD_WRITE_SETTINGS_PREFIX + data


def settings_from_status(status: Status) -> Settings:
    return Settings(
        on=status.on,
        mode=status.mode,
        fan=status.fan,
        setpoint=status.setpoint_for(status.mode),
        night=status.night,
        timer=status.timer,
    )
