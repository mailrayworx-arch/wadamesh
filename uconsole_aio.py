"""AIO V2 radio setup for the standalone uConsole backend."""

import json
import os
from pathlib import Path


_RADIO_FIELDS = {"frequency", "bandwidth", "spreading_factor", "coding_rate", "tx_power"}
_PROFILE_FIELDS = _RADIO_FIELDS | {"airtime_factor", "node_name", "path_hash_mode", "flood_region"}
_LORA_BANDWIDTHS_HZ = {7800, 10400, 15600, 20800, 31250, 41700, 62500, 125000, 250000, 500000}
# The bands used by the original WADAMESH community presets.
_PRESET_BANDS_HZ = ((433_050_000, 434_790_000), (869_400_000, 869_650_000), (902_000_000, 928_000_000))


def parse_radio_profile(value):
    """Read the launcher's radio profile, without creating a preference store."""
    try:
        profile = json.loads(value)
    except ValueError:
        raise ValueError("Invalid radio profile JSON.") from None

    if not isinstance(profile, dict) or profile.keys() != _PROFILE_FIELDS:
        raise ValueError("Invalid WADAMESH startup profile fields.")

    radio = {key: profile[key] for key in _RADIO_FIELDS}
    if any(type(value) is not int for value in radio.values()):
        raise ValueError("Radio parameters must be integers in Hz, dBm or LoRa units.")
    if radio["bandwidth"] not in _LORA_BANDWIDTHS_HZ:
        raise ValueError("Unsupported SX1262 bandwidth.")
    frequency = radio["frequency"]
    bandwidth = radio["bandwidth"]
    if not any(2 * lower + bandwidth <= 2 * frequency <= 2 * upper - bandwidth
               for lower, upper in _PRESET_BANDS_HZ):
        raise ValueError("Frequency and bandwidth must fit a supported community-preset band.")
    if not 5 <= radio["spreading_factor"] <= 12 or not 5 <= radio["coding_rate"] <= 8:
        raise ValueError("Invalid LoRa spreading factor or coding rate.")
    if not -9 <= radio["tx_power"] <= 22:
        raise ValueError("Invalid SX1262 TX power.")

    airtime_factor = profile["airtime_factor"]
    if type(airtime_factor) not in (int, float) or not 0 <= airtime_factor <= 9:
        raise ValueError("The airtime factor must be between 0 and 9.")
    name = profile["node_name"]
    if not isinstance(name, str) or not name.strip() or "\0" in name:
        raise ValueError("A valid node name is required.")

    path_hash_mode = profile["path_hash_mode"]
    if type(path_hash_mode) is not int or not 0 <= path_hash_mode <= 2:
        raise ValueError("Invalid path hash mode.")
    scope = profile["flood_region"]
    if not isinstance(scope, str):
        raise ValueError("Invalid flood scope.")
    scope = scope.strip()
    if scope and not scope.startswith("#"):
        scope = "#" + scope
    if not scope.isascii() or len(scope) > 64 or "\0" in scope:
        raise ValueError("Invalid flood scope.")

    return radio, float(airtime_factor), name, path_hash_mode, "" if scope == "#" else scope


def standalone_identity_path():
    """Prefer a WADAMESH identity, falling back to an existing MeshCore identity."""
    local_share = Path.home() / ".local/share"
    local_identity = local_share / "wadamesh/identity.key"
    try:
        local_identity.lstat()
    except FileNotFoundError:
        data_home = Path(os.environ.get("XDG_DATA_HOME") or local_share)
        legacy_identity = data_home / "meshcore-uconsole/identity.key"
        try:
            legacy_identity.lstat()
        except FileNotFoundError:
            return local_identity
        return legacy_identity
    return local_identity


def create_aio_v2_radio(radio_type, radio_config):
    # Match the MeshCore-uConsole 1.14.0 hg-aiov2 preset and constructor.
    return radio_type(
        bus_id=1,
        cs_id=0,
        cs_pin=-1,
        reset_pin=25,
        busy_pin=24,
        irq_pin=26,
        txen_pin=-1,
        rxen_pin=-1,
        preamble_length=32,
        sync_word=0x1424,
        gpio_chip=0,
        is_waveshare=False,
        use_gpiod_backend=False,
        use_dio2_rf=True,
        use_dio3_tcxo=True,
        en_pins=[16],
        **radio_config,
    )
