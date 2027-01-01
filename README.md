# Naga Control

Naga Control is a native Linux control service and Qt application for the
Razer Naga V3 Pro, limited to wired `1532:00E7` and HyperSpeed `1532:00E8`.
It uses OpenRazer for hardware operations plus evdev and uinput for button
remapping. It is not a generic Razer frontend.

This is a fork of the original
[Naga Control](https://github.com/Rainexn0b/naga-control) repository, built for
my own Razer Naga V3 Pro on Linux. I needed some improvements and additional
features, so I did a bit of vibecoding to add them; hopefully they are useful to
others too. Bug reports, feedback, and contributions are welcome.

Hardware support in this fork requires two repositories together:

- `keteflips/naga-control` (this repository): the Naga Control installer,
  AppImage, service, and GUI.
- [keteflips/openrazer](https://github.com/keteflips/openrazer), branch
  `scroll-level-controls`, commit
  `60d312d4511563016b2eede94bf1a5d50663cbc0`: the required OpenRazer kernel
  module, daemon, and Python client.

Neither repository is complete alone: the AppImage does not bundle OpenRazer,
and upstream OpenRazer packages do not provide the Naga V3 Pro controls this
fork uses.

### Autonomous repositories

This fork is self-contained: its install/update commands, release checks,
documentation links, and helper downloads point to `keteflips/naga-control` and
the companion `keteflips/openrazer` fork, not to the original author's
repositories. That is intentional: this fork carries extra features and depends
on the modified OpenRazer fork for Naga V3 Pro controls that the original does
not provide. The link to the original Naga Control repository above is kept
only as attribution.

### Why a separate OpenRazer fork?

The original OpenRazer project (and the original Naga V3 Pro compatibility
baseline) does not expose every Naga V3 Pro control this version uses. The
companion fork `keteflips/openrazer` (branch `scroll-level-controls`, pinned at
commit `60d312d4511563016b2eede94bf1a5d50663cbc0`) is based on that compatibility
work and adds Naga V3 Pro functions the original does not have - most notably
five-level scroll acceleration strength and Smart Reel trigger sensitivity.
Naga Control depends on those extra capabilities so these settings can be
saved, applied, and reported back from the mouse.

![Settings tab with DPI stages, polling rate, scroll behavior, and lighting](assets/screenshots/Settings.png)

<details>
<summary>More screenshots</summary>

![Device tab with connection status, profiles, and application controls](assets/screenshots/Device.png)

![Buttons tab with side-plate button mappings](assets/screenshots/Buttons.png)

</details>

## Features

- Button remapping across the 12-, 6-, and 2-button side plates with manual
  plate selection.
- Hold-to-repeat actions: keep a mapped button pressed to repeat a key or key
  combination at an adjustable interval.
- DPI stages (F13/F14 stage up/down), polling rate, scroll modes, five-level
  scroll acceleration and Smart Reel sensitivity, and power settings via OpenRazer.
- Per-zone lighting for the thumb grid, logo, and scroll wheel, exposing only
  supported effects.
- Application (software) profiles with manual selection; mappings keep working
  when the GUI is closed.
- User systemd service, or session service on non-systemd desktops, with
  session D-Bus control and a PySide6 panel. See
  [non-systemd sessions](docs/non-systemd.md).

## Install

Requires Linux x86_64, FUSE2 runtime support (`libfuse.so.2` plus
`/dev/fuse`), `curl`, and `sudo` for scoped operations only, plus a
desktop session with session D-Bus: either a user systemd manager
(systemd backend) or the session fallback (`dbus-send` plus `sleep` for
status checks, no `systemctl`/`busctl` required). See
[installer prerequisites](docs/troubleshooting.md#installer-prerequisites).
The AppImage targets the Ubuntu 22.04/glibc 2.35 floor on x86_64; this is a
build floor, not certification of every distribution.

Hardware use additionally needs the companion modified OpenRazer kernel module,
daemon, and host Python client installed separately from
[keteflips/openrazer](https://github.com/keteflips/openrazer) (branch
`scroll-level-controls`, pinned at commit
`60d312d4511563016b2eede94bf1a5d50663cbc0`); the bundled runtime does not include
the backend. See [required OpenRazer](docs/release-notes.md#required-openrazer)
for exact manual build and install commands and why this fork is required.

### Install both components (copy and paste)

**Arch/CachyOS with user systemd:** this single command installs the Naga
Control AppImage and, when no compatible OpenRazer backend is present, locally
builds and installs the pinned `keteflips/openrazer` fork. The installer asks
before building/changing packages and pacman shows its own transaction prompts:

```bash
curl -fsSL https://raw.githubusercontent.com/keteflips/naga-control/main/install.sh -o install.sh && bash install.sh --install-openrazer
```

The local build resolves the current `scroll-level-controls` commit and accepts
it only after verifying it is a clean descendant of the pinned baseline. Install
the build prerequisites first: `base-devel`, `git`, `dkms`, `bsdtar` (libarchive),
system Python 3, and headers/toolchain matching the running kernel
(`linux-headers`, plus `clang`, `llvm`, and `lld` on Clang kernels). FUSE2 and a
normal user systemd desktop session are also required. Never run the installer,
GUI, or service as root. Reboot and log in again after OpenRazer packages are
installed, then verify the backend before relying on the mouse.

**Ubuntu/Debian/Fedora/openSUSE and other distributions:** the Naga Control
installer is app-only outside Arch/CachyOS. Follow the copy-and-paste
[manual OpenRazer backend instructions](docs/release-notes.md#required-openrazer)
to build and install the three matching packages from the pinned fork, then
install the Naga Control AppImage with the stable command below. Session-mode
desktops also use this manual backend path; the same guide has an unprivileged
source-staging route for other distributions.

### Recommended: Stable release

Download the installer to a file, then run it. Do not pipe it into bash:

```bash
curl -fsSL https://raw.githubusercontent.com/keteflips/naga-control/main/install.sh -o install.sh && bash install.sh
```

This installs the latest published stable AppImage. Rerun it to update. It is
app-only unless `--install-openrazer` is passed or the interactive Arch/CachyOS
backend offer is accepted; on other distributions install the manual backend
first (see above). Use this command to move from v0.6.3 to v0.6.4. The
prerelease channel can select an older version.

### Opt-in: Latest published prerelease

Use the same downloaded dispatcher with `--prerelease`:

```bash
curl -fsSL https://raw.githubusercontent.com/keteflips/naga-control/main/install.sh -o install.sh && bash install.sh --prerelease
```

Prerelease selection requires `curl` and Python 3 (stdlib only; no `jq`).
It selects the most recently published non-draft prerelease by RFC3339 UTC
`published_at`, bounded to GitHub's 100 most recent releases
(`per_page=100`). It validates the selected tag before downloading that tag's
installer and uses the same tag for source bootstrap and app version, even when
run from a checkout. Network/API errors, no candidate, malformed release data,
or an unsafe tag abort without falling back to Stable. Safe tags use the
existing installer version grammar (including `rc1` and `+build` forms) and
reject `..`, path, and query characters.

Each command follows its own release channel on rerun; prerelease lookup runs
again each time. In `--prerelease` mode, explicit `--ref` and `--version` pins
are rejected before network access because the selected tag controls both
source and app version. Environment overrides `NAGA_CONTROL_BOOTSTRAP_REF` and
`NAGA_CONTROL_VERSION` cannot split that selection. To pin a stable release
or prerelease to an exact tag, see the [installation guide](docs/installation.md).
Review the selected tag's
[release notes](docs/release-notes.md) and [GitHub release](https://github.com/keteflips/naga-control/releases)
before installing.

OpenRazer installation is separate and requires consent. In v0.6.4, eligible
Arch/CachyOS desktops with user systemd can opt into the local build of
`keteflips/openrazer` (branch `scroll-level-controls`, commit `60d312d4...`).
Other hosts get an app-only install and need the manual matching backend. If
`lsusb` shows the mouse but Naga Control cannot detect it, check the driver,
daemon and Python client. See
[required OpenRazer and manual build instructions](docs/release-notes.md#required-openrazer).

For reproducible installation, updates, and recovery, see the
[installation guide](docs/installation.md) and [upgrades and
recovery](docs/troubleshooting.md#installer-upgrades-and-rollback).

Before upgrading, select **Quit** in the tray and release held controls; remapping pauses
briefly during a consented service stop. Never run the installer, GUI, or
service as root. For a managed install leave `APPIMAGE_EXTRACT_AND_RUN`
unset (or `0`).
Non-systemd desktops use the same managed installer with
`--service-manager session`; see [non-systemd sessions](docs/non-systemd.md).

If activation was deferred, reboot and check OpenRazer first. Finish with
the snapshot and F13/F14/F17 checks in
[upgrades and recovery](docs/troubleshooting.md#installer-upgrades-and-rollback).

## Run

Start the panel from your app menu or from a terminal:

```bash
~/.local/bin/naga-control
```

`naga-control` alone works when `~/.local/bin` is in `PATH`. Closing the GUI
does not stop mappings; the background service keeps running. Under Device >
Application you can start at login (tray) or restart only the Naga background
service after confirmation; that restart never touches OpenRazer. See
[desktop startup controls](docs/desktop-startup-controls.md).

## Safety and limitations

New two-button profiles use front = Forward and rear = Back. Saved profiles
keep their assignments. For the mapping steps and horizontal scroll behavior,
see [Back, Forward and wheel tilt](docs/navigation-and-wheel-tilt.md).

- Connect only one transport at a time: wired `1532:00E7` or HyperSpeed
  `1532:00E8`. Attaching both causes an OpenRazer identity conflict.
- Select the attached side plate manually under Device > Profiles. The 6- and
  2-button plates are HyperSpeed-only signatures; wired 6/2 plates are
  uncaptured and not enabled.
- Natural sleep/wake acceptance on the exact pinned backend is still pending;
  see [hardware validation](docs/hardware-validation.md).
- Profiles are software profiles, not onboard slots; onboard binding upload
  is not supported. Desired settings are applied to the hardware through
  OpenRazer. Firmware/driver mode switching stays gated pending safety
  validation.
- Driver mode `3:0` is required for mapped events. uinput access is a
  security-sensitive permission. Design details: [architecture](docs/architecture.md).

## Documentation

- [Installation guide](docs/installation.md): detailed install, pinning,
  updates, FUSE references, AppImage integration, uninstall.
- [Development](docs/development.md): source setup, checks, builds, and safe
  diagnostics.
- [Troubleshooting](docs/troubleshooting.md): prerequisites, upgrades and
  recovery, service checks.
- [Non-systemd sessions](docs/non-systemd.md): session service manager,
  login entry, helper, and lifecycle notes.
- [Release notes](docs/release-notes.md): required OpenRazer baseline,
  hardware limits, and history ([changelog](changelog.md)).
- [Architecture](docs/architecture.md) and
  [implementation plan](docs/implementation-plan.md).
- [Hardware validation](docs/hardware-validation.md) and
  [integration findings](docs/integration-findings.md).

## Uninstall

Quit the GUI and release held controls first, then:

```bash
curl -fsSL https://raw.githubusercontent.com/keteflips/naga-control/main/uninstall.sh -o uninstall.sh && bash uninstall.sh
```

Profiles stay unless `--purge-config` is passed; OpenRazer packages, group
membership, and daemon stay. Details: [installation guide](docs/installation.md).

## License

Naga Control is licensed under the [GNU General Public License v2.0 (GPL-2.0-only)](LICENSE),
matching OpenRazer which the project uses for all hardware operations, and is provided
without warranty as described in the license.
