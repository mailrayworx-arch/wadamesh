
import asyncio
import logging
import os
import signal
import stat
import struct

from meshcore_console.radio_cli import load_saved_runtime_config
from meshcore_console.meshcore.runtime import create_radio
from meshcore_console.meshcore.paths import identity_key_path

from openhop_core.hardware.sx1262_wrapper import SX1262Radio
from openhop_core.protocol.identity import LocalIdentity
from openhop_core.companion.companion_radio import CompanionRadio
from openhop_core.companion.constants import ERR_CODE_BAD_STATE, ERR_CODE_ILLEGAL_ARG
from openhop_core.companion.frame_server.server import CompanionFrameServer

from uconsole_radio_lock import RadioLockError, radio_lock, report_radio_lock_error
from uconsole_storage import PersistentStorage


class UConsoleFrameServer(CompanionFrameServer):
    """Keep the startup radio profile fixed for this Companion session."""

    def __init__(self, *, radio_config, **kwargs):
        self._startup_radio_params = (
            radio_config["frequency"],
            radio_config["bandwidth"],
            radio_config["spreading_factor"],
            radio_config["coding_rate"],
        )
        self._startup_tx_power = radio_config["tx_power"]
        super().__init__(**kwargs)

    async def _cmd_set_radio_params(self, data: bytes) -> None:
        if len(data) not in (10, 11):
            self._write_err(ERR_CODE_ILLEGAL_ARG)
            return

        freq_khz, bandwidth, spreading_factor, coding_rate = struct.unpack_from("<IIBB", data)
        params = (freq_khz * 1000, bandwidth, spreading_factor, coding_rate)
        if params != self._startup_radio_params or (len(data) == 11 and data[10] != 0):
            self._write_err(ERR_CODE_BAD_STATE)
            return
        self._write_ok()

    async def _cmd_set_tx_power(self, data: bytes) -> None:
        if len(data) != 1:
            self._write_err(ERR_CODE_ILLEGAL_ARG)
            return

        (power_dbm,) = struct.unpack("<b", data)
        if power_dbm != self._startup_tx_power:
            self._write_err(ERR_CODE_BAD_STATE)
            return
        self._write_ok()


def load_existing_identity(key_path):
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_NOCTTY
    try:
        fd = os.open(key_path, flags)
        try:
            metadata = os.fstat(fd)
            if not stat.S_ISREG(metadata.st_mode):
                raise RuntimeError("MeshCore identity must be a regular file.")
            if metadata.st_uid != os.geteuid():
                raise RuntimeError("MeshCore identity must be owned by the backend user.")
            if stat.S_IMODE(metadata.st_mode) != 0o600:
                raise RuntimeError("MeshCore identity file permissions must be 0600.")
            if metadata.st_size != 32:
                raise RuntimeError("MeshCore identity file must contain exactly 32 bytes.")

            with open(fd, "rb", buffering=0, closefd=False) as key_file:
                key = key_file.read(33)
        finally:
            os.close(fd)
    except FileNotFoundError:
        raise RuntimeError("Existing MeshCore identity file was not found.") from None
    except OSError:
        raise RuntimeError("Could not safely read the MeshCore identity file.") from None

    if len(key) != 32:
        raise RuntimeError("MeshCore identity file must contain exactly 32 bytes.")

    try:
        return LocalIdentity(key)
    except Exception:
        raise RuntimeError("Could not load the existing MeshCore identity.") from None


async def main():

    # Signale fuer sauberes Beenden behandeln
    loop = asyncio.get_running_loop()
    main_task = asyncio.current_task()

    loop.add_signal_handler(signal.SIGTERM, main_task.cancel)
    loop.add_signal_handler(signal.SIGINT, main_task.cancel)

    # Bestehende MeshCore-Konfiguration laden
    config = load_saved_runtime_config()
    hw = config.hardware

    if hw is None:
        raise RuntimeError("Keine Hardwarekonfiguration gefunden")

    if not 869_400_000 <= hw.frequency <= 869_650_000:
        raise RuntimeError("Unerwartete Funkfrequenz")

    identity = load_existing_identity(identity_key_path())

    radio = None
    companion = None
    server = None
    ready = False

    try:

        # SX1262 initialisieren
        print("Initialisiere SX1262...")

        radio = create_radio(SX1262Radio, hw, print)

        if not radio.begin():
            raise RuntimeError("SX1262 Initialisierung fehlgeschlagen")

        radio_config = {
            "frequency": hw.frequency,
            "bandwidth": hw.bandwidth,
            "spreading_factor": hw.spreading_factor,
            "coding_rate": hw.coding_rate,
            "tx_power": hw.tx_power
        }

        # MeshCore Companion erstellen
        companion = CompanionRadio(
            radio=radio,
            identity=identity,
            node_name=config.node_name,
            radio_config=radio_config
        )

        companion.set_path_hash_mode(config.path_hash_mode)
        companion.set_client_repeat(0)

        # Flood-Region uebernehmen
        if config.flood_region:

            from meshcore_console.meshcore.region import (
                normalize_region_scope,
                region_transport_key
            )

            region = normalize_region_scope(config.flood_region)

            if region:
                companion.set_default_flood_scope(
                    region,
                    region_transport_key(region)
                )

        # Gespeicherte Kontakte und Kanaele laden
        storage = PersistentStorage(companion)
        storage.load()

        # Companion starten
        await asyncio.wait_for(
            companion.start(),
            timeout=20
        )

        # Lokalen TCP-Server starten
        server = UConsoleFrameServer(
            radio_config=radio_config,
            bridge=companion,
            companion_hash=str(identity.get_public_key()[0]),
            port=5000,
            bind_address="127.0.0.1",
            device_model="uConsole AIO V2"
        )

        await server.start()
        ready = True

        print("WADAMESH Backend bereit: 127.0.0.1:5000")
        print("Automatische Speicherung aktiv")

        await storage.autosave()

    finally:

        print("Backend wird heruntergefahren...")

        try:
            try:
                if server is not None:
                    print("TCP-Server stoppen...")
                    await server.stop()
            finally:
                if companion is not None:
                    print("MeshCore Companion stoppen...")
                    await companion.stop()

        finally:
            try:
                if ready:
                    print("Saving contacts and channels...")
                    storage.save()
            finally:
                if radio is not None:
                    print("SX1262 freigeben...")
                    radio.cleanup()


if __name__ == "__main__":

    logging.basicConfig(level=logging.INFO)

    try:
        with radio_lock():
            asyncio.run(main())

    except RadioLockError as error:
        report_radio_lock_error(error)
        raise SystemExit(1) from None

    except (KeyboardInterrupt, asyncio.CancelledError):
        print("Backend beendet.")
