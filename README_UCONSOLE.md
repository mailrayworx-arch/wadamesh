# WADAMESH - uConsole Edition

An experimental native Linux adaptation of WADAMESH for
the ClockworkPi uConsole with HackerGadgets AIO V2.

This is an unofficial community adaptation.

## Beta 1.1

This source beta targets the ClockworkPi uConsole with a Raspberry Pi
CM5 and HackerGadgets AIO V2 on Debian 13 ARM64. It builds a native
SDL2 desktop application.

Beta 1.1 restores individual repeater hashes and known repeater names in
**Message Info → Route** for received flood messages. The backend forwards
raw receive packets over the existing Companion protocol. A passive hardware
test confirmed the hashes and the name of a known repeater.

WADAMESH installs its own Python environment and can reuse an existing
MeshCore identity. Meshcore Console is optional. Live radio configuration
is on the roadmap.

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

The backend reads WADAMESH's saved radio settings at startup and
uses OpenHop to drive the SX1262. It can reuse an existing MeshCore
node identity.

GPS data is obtained from the local GPSD service.
Notification sounds are generated using SDL2 audio.

## Prerequisites

- REX Debian 13 ARM64
- Configured HackerGadgets AIO V2 board
- SPI and GPIO access for the current user
- Enabled LoRa radio
- Running GPSD service for GPS functionality

The installer does not configure the kernel, device tree,
hardware drivers or third-party APT repositories.

## Installation

From the extracted Beta 1.1 source or a checkout of `uconsole-beta-1.1`:

    ./install_uconsole.sh

Run the installer as a regular user, not as root.

Missing Debian dependencies can be installed after confirmation. The
installer checks for Git, CMake, Ninja, build-essential, pkg-config,
Python 3 with development headers and venv support, libsdl2-dev,
libgps-dev, GPSD, util-linux and iproute2.

The installer creates a user-local environment at
`~/.local/share/wadamesh/venv`. The pinned runtime in
[`requirements-uconsole.txt`](requirements-uconsole.txt) uses OpenHop
Core 1.1.3, spidev 3.8 and python-periphery 2.5.0. The requirements file
also pins the transitive Python dependencies.

The installer enables these CMake options:

    -DWADA_GPSD=ON
    -DWADA_AUDIO=ON

Launch WADAMESH from the desktop application menu
or use:

    ./start_wadamesh.sh

Close any other application that uses the AIO V2 radio before starting
WADAMESH. On first run, if the radio settings are missing or invalid,
WADAMESH opens in configuration mode. Choose a suitable preset or save
manual settings, then close and reopen WADAMESH to start the radio.

### Node identity

On the first radio start, WADAMESH uses a valid existing identity at
`~/.local/share/wadamesh/identity.key`, or reuses the original Meshcore
Console identity in place if it exists. If neither exists, OpenHop
generates a new identity and WADAMESH saves it as a 32-byte file with
mode `0600`. An invalid identity stops startup and is kept intact.

### Optional Meshcore Console coordination

For coordinated access, start the original Meshcore Console
through the wrapper below, from this repository, if it is installed:

    "$HOME/.local/share/wadamesh/venv/bin/python" ./uconsole_radio_lock.py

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
substituting your absolute paths:

    Exec="/home/USER/.local/share/wadamesh/venv/bin/python" "/absolute/path/to/wadamesh/uconsole_radio_lock.py"

To restore the packaged menu entry, rename the user override:

    mv -n ~/.local/share/applications/meshcore-console.desktop \
      ~/.local/share/applications/meshcore-console.desktop.disabled

The stock menu entry and direct calls to `meshcore-console`
bypass the lock. The lock coordinates launches by the same
Linux user through the supported entry points.

## Radio configuration

In **Settings > Radio & Mesh**, choose an original community preset
or enter the radio parameters manually and select **Save for next start**.
WADAMESH validates the selection before saving manual values, importing radio
settings from a backup, and starting the radio. The page shows the active
settings separately from the editable settings for the next start.

The beta retains the existing preset windows (433.05–434.79 MHz,
869.4–869.65 MHz and 902–928 MHz) and checks that the occupied bandwidth fits
inside a window. All 21 original community presets are available.
HackerGadgets lists 860–960 MHz in the
[AIO V2 product specifications](https://hackergadgets.com/products/uconsole-aio-v2).
Its [combined AIO V1/V2 setup guide](https://hackergadgets.com/pages/hackergadgets-uconsole-rtl-sdr-lora-gps-rtc-usb-hub-all-in-one-extension-board-setup-guide)
also mentions a 433/915 MHz antenna. The antenna listing alone does not
establish 433 MHz support for the AIO V2 RF path. The current preset windows
are compatibility limits, not a hardware certification of each range.

The operator is responsible for selecting settings that comply with
local rules for frequency, transmit power, antenna gain and duty cycle.
Technical validation does not certify a community preset or a manual
configuration for use at a particular location.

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

Existing Meshcore Console files remain in their original locations.
The radio settings used by WADAMESH come from its own preferences.

Back up both applications' data before major updates.

Never commit private keys, channel secrets, messages
or personal configuration files to Git.

## Updates

For this beta, follow the installation instructions for each new source
release. `update_uconsole.sh` is a developer tool for maintaining the
`uconsole-edition` branch against the original WADAMESH repository configured
as `origin`. It checks or merges `origin/main`.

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
The interface is not authenticated. Local clients can access ordinary
Companion features. Use the beta only on a trusted host.

Do not expose port 5000 to external networks.

The uConsole backend disables Companion requests to export or import the
private identity, sign arbitrary data, or change radio tuning at runtime.

Application data, logs and backups may contain sensitive
information, including private keys and channel secrets.

## Known limitations

- Experimental implementation.
- Route replay on the map still awaits visual validation on hardware.
- During overlapping reception, WADAMESH's existing route matching can
  associate a repeater path with the wrong message or leave a route missing.
- Fresh operating system installation is untested.
- Actual upstream merge and update is untested.
- GPSD connectivity is verified, but a valid satellite
  fix still requires validation.
- The notification volume preview was tested. The full audio notification
  matrix has not yet been verified.
- Not all original WADAMESH hardware features are available.
- Battery status integration is not implemented.
- Backend runtime settings and queued messages are
  not fully persistent.
- Abrupt power loss may cause recent changes to be lost.

## Project structure

    uconsole_backend.py     Radio backend
    uconsole_radio_lock.py  Shared radio lock and Meshcore Console wrapper
    uconsole_storage.py     Persistent storage
    requirements-uconsole.txt  Pinned Python runtime dependencies
    start_wadamesh.sh       Application launcher
    install_uconsole.sh     Installation script
    update_uconsole.sh      Upstream update script
    README_UCONSOLE.md      Documentation

## Credits & AI Transparency

Thank you to Kaj Schittecat and the original WADAMESH developers and
contributors for building and maintaining the application this port is based
on. [WADAMESH project](https://github.com/ALLFATHER-BV/wadamesh)

Thank you to the MeshCore, MeshCore-uConsole and OpenHop Core developers and
contributors for the mesh protocol and the software that made the radio
integration possible. Thanks also to HackerGadgets for the AIO V2 hardware.
[MeshCore](https://github.com/meshcore-dev/MeshCore),
[MeshCore-uConsole](https://github.com/cwill747/meshcore-uconsole),
[OpenHop Core](https://github.com/openhop-dev/openhop-core),
[HackerGadgets](https://hackergadgets.com/)

OpenAI Codex and ChatGPT provided extensive assistance with code analysis,
implementation, simulated testing, review, and documentation. The human
maintainer led the project, defined its requirements, made release decisions,
and validated the port on a physical uConsole.

WADAMESH uConsole Edition is an unofficial, independently maintained port
of WADAMESH for the ClockworkPi uConsole.

## License

WADAMESH is licensed under GPL-3.0-or-later.
See LICENSE, NOTICE, and individual source file notices.

MeshCore-uConsole and OpenHop Core are MIT-licensed.

Third-party components retain their respective licenses
and copyright notices.
