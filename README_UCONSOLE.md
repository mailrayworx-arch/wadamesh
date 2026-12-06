# WADAMESH - uConsole Edition

An experimental native Linux adaptation of WADAMESH for
the ClockworkPi uConsole with HackerGadgets AIO V2.

This is an unofficial community adaptation.

## Features

- Native SDL2 desktop application
- AIO V2 SX1262 LoRa radio integration
- MeshCore companion protocol over local TCP
- Persistent contacts and channels
- Local message history
- GPSD integration
- SDL2 notification sounds and volume control
- Desktop application launcher
- Installation and upstream update scripts

## Tested platform

| Component | Tested version |
| --- | --- |
| Device | ClockworkPi uConsole |
| Compute module | Raspberry Pi CM5 |
| Expansion board | HackerGadgets AIO V2 |
| OS | REX Debian 13 Trixie |
| Architecture | ARM64 |
| AIO board package | 1.41 |
| MeshCore-uConsole | 1.14.0 |
| OpenHop Core | 1.1.3 |
| Python | 3.13.5 |
| SDL2 | 2.32.4 |
| GPSD | 3.25 |
| WADAMESH base | beta_111 |

Other configurations have not been validated.

## Architecture

    WADAMESH native SDL2 application
                 |
          TCP 127.0.0.1:5000
                 |
         uConsole Python backend
                 |
            OpenHop Core
                 |
          SPI / GPIO interface
                 |
         AIO V2 SX1262 radio

The backend uses the existing MeshCore-uConsole Python
environment, radio configuration and node identity.

GPS data is obtained from the local GPSD service.
Notification sounds are generated using SDL2 audio.

## Prerequisites

- REX Debian 13 ARM64
- Configured HackerGadgets AIO V2 board
- Working MeshCore-uConsole installation
- Existing MeshCore node identity
- SPI and GPIO access for the current user
- Enabled LoRa radio
- Running GPSD service for GPS functionality

The installer does not configure the kernel, device tree,
hardware drivers or third-party APT repositories.

## Installation

From the repository root, with the uconsole-edition
branch checked out:

    ./install_uconsole.sh

Run the installer as a regular user, not as root.

Missing build dependencies can be installed after confirmation.

The installer enables these CMake options:

    -DWADA_GPSD=ON
    -DWADA_AUDIO=ON

Launch WADAMESH from the desktop application menu
or use:

    ./start_wadamesh.sh

Do not run WADAMESH and MeshCore-uConsole simultaneously.
Both applications require exclusive radio access.

For coordinated access, start the original Meshcore Console
through the wrapper below, from this repository:

    /opt/venvs/meshcore-uconsole/bin/python ./uconsole_radio_lock.py

The wrapper and the WADAMESH backend use the same per-user
lock. The second application exits with a message if the
lock is already held. Desktop notifications are shown when
`notify-send` and a desktop session bus are available. In a
graphical session, Zenity can show an error dialog as a fallback.
If you started WADAMESH from the menu, its backend log also
records the error.

To use the wrapper from the desktop menu, copy the packaged
`/usr/share/applications/meshcore-console.desktop` to
`~/.local/share/applications/meshcore-console.desktop`, preserving
any existing user override. In the copy, set `Exec` to the following,
substituting the absolute path to this repository:

    Exec=/opt/venvs/meshcore-uconsole/bin/python "/absolute/path/to/wadamesh/uconsole_radio_lock.py"

To restore the packaged menu entry, rename the user override:

    mv -n ~/.local/share/applications/meshcore-console.desktop \
      ~/.local/share/applications/meshcore-console.desktop.disabled

The stock menu entry and direct calls to `meshcore-console`
bypass the lock. The lock coordinates launches by the same
Linux user through the supported entry points.

## Radio configuration

The backend uses the existing MeshCore-uConsole radio
configuration and node identity.

The initial radio frequency is restricted to
869.400-869.650 MHz.

Users must comply with local regulations regarding
frequency, transmit power, antenna gain and duty cycle.

## GPS

The application connects to the local GPSD service:

    127.0.0.1:2947

Enable GPS in the WADAMESH settings.

Check the connection using:

    ss -tn | grep ':2947'

An active GPSD connection does not guarantee a valid
satellite fix.

## Audio

Notification tones are generated directly using SDL2.
No external audio files are required.

The implementation supports adjustable volume and
distinct tones for channel messages, direct messages
and mentions.

## Data storage

Application data:

    ~/.local/share/wadamesh/

Backend contacts and channels:

    ~/.local/share/wadamesh/backend/

Application logs:

    ~/.local/share/wadamesh/logs/

Contacts and channels are saved periodically and
during normal backend shutdown.

The original MeshCore identity and configuration
remain in their existing locations.

Back up both applications' data before major updates.

Never commit private keys, channel secrets, messages
or personal configuration files to Git.

## Updates

Check for upstream changes:

    ./update_uconsole.sh --check

Apply upstream changes:

    ./update_uconsole.sh --apply

The updater requires a clean working tree on the
uconsole-edition branch.

A local recovery branch is created before merging
upstream changes.

Merge conflicts require manual resolution.
Failed builds are not automatically rolled back.

Recovery branches protect source code, not application
data or compiled binaries.

## Security

The companion TCP server listens on localhost only.
The interface is not authenticated.

Do not expose port 5000 to external networks.

Application data, logs and backups may contain sensitive
information, including private keys and channel secrets.

## Known limitations

- Experimental implementation.
- Fresh operating system installation is untested.
- Actual upstream merge and update is untested.
- GPSD connectivity is verified, but a valid satellite
  fix still requires validation.
- Not all original WADAMESH hardware features are available.
- Battery status integration is not implemented.
- Backend runtime settings and queued messages are
  not fully persistent.
- Abrupt power loss may cause recent changes to be lost.

## Project structure

    uconsole_backend.py     Radio backend
    uconsole_storage.py     Persistent storage
    start_wadamesh.sh       Application launcher
    install_uconsole.sh     Installation script
    update_uconsole.sh      Upstream update script
    README_UCONSOLE.md      Documentation

## Credits

WADAMESH:
https://github.com/ALLFATHER-BV/wadamesh

MeshCore-uConsole:
https://github.com/cwill747/meshcore-uconsole

OpenHop Core:
https://github.com/openhop-dev/openhop-core

HackerGadgets:
https://hackergadgets.com/

## License

The original WADAMESH project is licensed under GPLv3.
See LICENSE and individual source file notices.

MeshCore-uConsole and OpenHop Core are MIT-licensed.

Third-party components retain their respective licenses
and copyright notices.
