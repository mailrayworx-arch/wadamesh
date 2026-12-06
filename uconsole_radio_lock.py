"""Coordinate SX1262 access between the supported uConsole launch paths."""

import errno
import fcntl
import os
import shutil
import stat
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path


class RadioLockError(RuntimeError):
    pass


@contextmanager
def radio_lock():
    directory = Path.home() / ".local/share/wadamesh"
    try:
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        fd = os.open(directory / "sx1262.lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    except OSError:
        raise RadioLockError("Could not open the shared SX1262 radio lock.") from None

    try:
        try:
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                raise RadioLockError("The shared SX1262 radio lock must be a regular file.")
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            if error.errno in (errno.EACCES, errno.EAGAIN):
                raise RadioLockError(
                    "The SX1262 radio is in use. Close WADAMESH or Meshcore Console and try again."
                ) from None
            raise RadioLockError("Could not acquire the shared SX1262 radio lock.") from None
        yield fd
    finally:
        os.close(fd)


def report_radio_lock_error(error):
    print(error, file=sys.stderr)
    notify = shutil.which("notify-send")
    if notify and os.environ.get("DBUS_SESSION_BUS_ADDRESS"):
        try:
            result = subprocess.run(
                [notify, "uConsole radio", str(error)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=2,
                check=False,
            )
            if result.returncode == 0:
                return
        except (OSError, subprocess.TimeoutExpired):
            pass
    dialog = shutil.which("zenity")
    if dialog and (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY")):
        try:
            subprocess.Popen(
                [dialog, "--error", "--title=uConsole radio", f"--text={error}"],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
        except OSError:
            pass


def launch_meshcore_console(args):
    with radio_lock() as fd:
        # Keep the lock across exec, so it follows the original process lifetime.
        os.set_inheritable(fd, True)
        executable = "/usr/bin/meshcore-console"
        try:
            os.execv(executable, [executable, *args])
        except OSError:
            raise RadioLockError("Could not start the installed Meshcore Console.") from None


if __name__ == "__main__":
    try:
        launch_meshcore_console(sys.argv[1:])
    except RadioLockError as error:
        report_radio_lock_error(error)
        sys.exit(1)
