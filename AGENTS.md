# Naga Control Agent Guide

Read before changing product code:
`docs/naga-linux-control-agent-starter.md`, `docs/integration-findings.md`,
`docs/architecture.md`, `docs/implementation-plan.md`,
`docs/hardware-validation.md`, and `docs/development.md`.

## Non-Negotiable Constraints

- Support only Razer Naga V3 Pro `1532:00E7` (wired) and `1532:00E8`
  (HyperSpeed) in v0.1. Never attach/control both transports at once.
- Use OpenRazer for hardware operations. Do not add raw HID commands.
- Keep Qt/GUI outside `domain/`, `ports/`, `application/`, `service/`, and
  `adapters/`. Keep `domain/` and `ports/` free of adapters, IPC, evdev,
  pyudev, OpenRazer, and D-Bus imports; `gui/` must use IPC, not hardware.
  These boundaries are enforced by
  `buildpython/config/architecture_rules.json` (Architecture Validation).
- Keep all Python files at or below 400 physical lines, including `tests/`.
  The LOC Check gates the 401+ buckets.
- Keep the evdev read and forwarding path free of filesystem, GUI, and blocking
  OpenRazer calls.
- Never discover input devices by `eventN`, display name, or a virtual-device
  name alone. Require a matching physical USB ancestor.
- Never grab an evdev node before its forwarding uinput device is ready.
- On an unsafe state or write failure, release grabs and generated held keys.
- Resolve a mapping on key-down and retain that action until key-up, even if the
  active profile changes while the key is held.
- Do not run the GUI or service as root. Do not copy code from Polychromatic or
  Input Remapper.
- `silent_broad_except` is ratcheted at zero; coverage floors and other debt
  budgets live in `buildpython/config/debt_baselines.json`.
- Do not parallelize changes that touch the same event-state machine.

## Layout And Entrypoints

- `src/naga_control/`: `domain/` + `ports/` (pure), `adapters/` (evdev,
  uinput, openrazer, config), `application/`, `service/`, `ipc/`, `gui/`.
- CLI entrypoints from `pyproject.toml`: `naga-control-service`,
  `naga-control-gui`, `naga-control-capture`, `naga-control-integration`.
- `buildpython/` is the repo-local validation/build runner (not shipped).
  Config, steps, AppImage packaging, OpenRazer native build recipes.
- Host templates: `system/`; icons: `assets/icons/hicolor/`; release scripts:
  `scripts/`.

## Setup And Checks

```bash
python -m venv --system-site-packages .venv
.venv/bin/python -m pip install -e '.[dev]'
.venv/bin/python -m buildpython --profile full   # CI + LOC/import/repo/architecture
.venv/bin/python -m buildpython --profile ci     # compile, lint, format, pyright, pytest
.venv/bin/python -m buildpython --profile quick  # compile, ruff, format only
.venv/bin/python -m buildpython --run-steps "Ruff,Type Check" --verbose
```

Direct baseline checks:

```bash
.venv/bin/ruff check .
.venv/bin/ruff format --check .
.venv/bin/pyright        # strict mode over src and tests
.venv/bin/pytest
.venv/bin/pytest tests/test_x.py::test_name
```

- Tests use fakes and must never read, grab, or write real device nodes, start a
  live service/GUI, or touch the real session bus/hardware. Qt tests need
  `QT_QPA_PLATFORM=offscreen` in headless runs. Fake archive tests need
  `bsdtar` (`libarchive-tools` on Debian/Ubuntu).
- Hardware tests are opt-in only and marked `hardware`; default pytest excludes
  them. Follow `docs/hardware-validation.md` before running, e.g.
  `.venv/bin/pytest -m hardware -s tests/hardware/test_first_slice.py`.
- AppImage build: `.venv/bin/python -m buildpython --run-steps AppImage --verbose`
  (writes `dist/Naga-Control-<version>-<arch>.AppImage`); release profile adds
  Docker smoke checks. `--profile debt` runs static-analysis reports.
- Keep first-slice event paths working:
  `F13/F14 -> action dispatcher -> OpenRazer DPI stage change` and
  `F17 down/up -> uinput KEY_LEFTALT down/up`.
