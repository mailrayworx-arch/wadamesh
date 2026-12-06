
import argparse
import asyncio
import logging
import os
import signal
import stat
import struct
import sys
import tempfile

from openhop_core.hardware.sx1262_wrapper import SX1262Radio
from openhop_core.protocol.identity import LocalIdentity
from openhop_core.protocol.transport_keys import get_auto_key_for
from openhop_core.companion.companion_radio import CompanionRadio
from openhop_core.companion.constants import (
    CMD_EXPORT_PRIVATE_KEY,
    CMD_IMPORT_PRIVATE_KEY,
    CMD_SET_TUNING_PARAMS,
    CMD_SIGN_DATA,
    CMD_SIGN_FINISH,
    CMD_SIGN_START,
    ERR_CODE_BAD_STATE,
    ERR_CODE_ILLEGAL_ARG,
    ERR_CODE_UNSUPPORTED_CMD,
)
from openhop_core.companion.frame_server.server import CompanionFrameServer

from uconsole_aio import create_aio_v2_radio, parse_radio_profile, standalone_identity_path
from uconsole_radio_lock import RadioLockError, radio_lock, report_radio_lock_error
from uconsole_storage import PersistentStorage


class UConsoleFrameServer(CompanionFrameServer):
    """Keep the startup radio profile fixed for this Companion session."""

    _blocked_commands = frozenset((
        CMD_EXPORT_PRIVATE_KEY,
        CMD_IMPORT_PRIVATE_KEY,
        CMD_SIGN_START,
        CMD_SIGN_DATA,
        CMD_SIGN_FINISH,
        CMD_SET_TUNING_PARAMS,
    ))

    def __init__(self, *, radio_config, **kwargs):
        self._startup_radio_params = (
            radio_config["frequency"],
            radio_config["bandwidth"],
            radio_config["spreading_factor"],
            radio_config["coding_rate"],
        )
        self._startup_tx_power = radio_config["tx_power"]
        super().__init__(**kwargs)

    def _setup_push_callbacks(self) -> None:
        super()._setup_push_callbacks()
        self.bridge.add_push_callback("rx_log_data", self.push_rx_raw)

    def _teardown_push_callbacks(self) -> None:
        self.bridge.remove_push_callback("rx_log_data", self.push_rx_raw)
        super()._teardown_push_callbacks()

    async def _handle_cmd(self, payload: bytes) -> None:
        if payload and payload[0] in self._blocked_commands:
            self._write_err(ERR_CODE_UNSUPPORTED_CMD)
            return
        await super()._handle_cmd(payload)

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


def load_or_create_identity():
    key_path = standalone_identity_path()
    try:
        key_path.lstat()
    except FileNotFoundError:
        pass
    else:
        return load_existing_identity(key_path)

    identity = LocalIdentity()
    seed = identity.get_signing_key_bytes()
    if len(seed) != 32:
        raise RuntimeError("OpenHop did not generate a 32-byte identity.")

    key_path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=key_path.parent) as staged:
        os.fchmod(staged.fileno(), 0o600)
        staged.write(seed)
        staged.flush()
        os.fsync(staged.fileno())

        # An identity may have appeared while the new seed was being prepared.
        existing_path = standalone_identity_path()
        try:
            existing_path.lstat()
        except FileNotFoundError:
            pass
        else:
            return load_existing_identity(existing_path)

        # Publish only a complete file and never replace an existing identity.
        try:
            os.link(staged.name, key_path)
        except FileExistsError:
            return load_existing_identity(key_path)

        directory_fd = os.open(key_path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)
    return identity


async def main(profile):

    # Handle signals for a clean shutdown.
    loop = asyncio.get_running_loop()
    main_task = asyncio.current_task()

    loop.add_signal_handler(signal.SIGTERM, main_task.cancel)
    loop.add_signal_handler(signal.SIGINT, main_task.cancel)

    radio_config, airtime_factor, node_name, path_hash_mode, flood_region = profile
    identity = load_or_create_identity()

    radio = None
    companion = None
    server = None
    ready = False

    try:

        # Initialize the SX1262.
        print("Initializing the SX1262...")

        radio = create_aio_v2_radio(SX1262Radio, radio_config)

        if not radio.begin():
            raise RuntimeError("SX1262 initialization failed")

        # Create the MeshCore Companion.
        companion = CompanionRadio(
            radio=radio,
            identity=identity,
            node_name=node_name,
            radio_config=radio_config
        )

        companion.set_path_hash_mode(path_hash_mode)
        rx_delay, _ = companion.get_tuning_params()
        companion.set_tuning_params(rx_delay, airtime_factor)
        companion.set_client_repeat(0)

        if flood_region:
            companion.set_default_flood_scope(flood_region, get_auto_key_for(flood_region))

        # Load saved contacts and channels.
        storage = PersistentStorage(companion)
        storage.load()

        # Start the Companion.
        await asyncio.wait_for(
            companion.start(),
            timeout=20
        )

        # Start the local TCP server.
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

        print("WADAMESH backend ready: 127.0.0.1:5000")
        print("Autosave enabled")

        await storage.autosave()

    finally:

        print("Shutting down the backend...")

        try:
            try:
                if server is not None:
                    print("Stopping the TCP server...")
                    await server.stop()
            finally:
                if companion is not None:
                    print("Stopping the MeshCore Companion...")
                    await companion.stop()

        finally:
            try:
                if ready:
                    print("Saving contacts and channels...")
                    storage.save()
            finally:
                if radio is not None:
                    print("Releasing the SX1262...")
                    radio.cleanup()


if __name__ == "__main__":

    parser = argparse.ArgumentParser(description="WADAMESH uConsole radio backend.")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--standalone", action="store_true", help="Start with the radio profile on standard input.")
    mode.add_argument("--check-profile", action="store_true", help="Validate the profile without starting the radio.")
    args = parser.parse_args()
    raw_profile = sys.stdin.read(4097)
    if len(raw_profile) > 4096:
        parser.error("The radio profile exceeds 4096 characters.")
    try:
        profile = parse_radio_profile(raw_profile)
    except ValueError as error:
        parser.error(str(error))
    if args.check_profile:
        raise SystemExit(0)

    logging.basicConfig(level=logging.INFO)

    try:
        with radio_lock():
            asyncio.run(main(profile))

    except RadioLockError as error:
        report_radio_lock_error(error)
        raise SystemExit(1) from None

    except (KeyboardInterrupt, asyncio.CancelledError):
        print("Backend stopped.")
