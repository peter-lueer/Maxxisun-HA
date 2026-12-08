# Changelog

## [2.0.3] - unreleased

### Features
- Per-battery charge / discharge energy sensors for the CCUv2 (kWh, trapezoidal integral of the battery power,
  restored after restart, usable in the Energy dashboard).

## [2.0.2] - 2026-12-08

### Maintenance
- Version in `manifest.json` set to 2.0.2 (2.0.1 was tagged with manifest version 2.0.0, so no release was created).

## [2.0.1] - 2026-12-08 (tag only, no release)

### Fixes
- `pytest.ini`: added `pythonpath = .` so the pytest job in CI finds `custom_components`.

## [2.0.0] - 2026-12-08

### Features
- Support for the Maxxisun CCUv2 (command API of the Maxxicharge app): login with e-mail code, re-authentication, device selection.
- CCUv2 entities: live power values, CCU temperature, daily energy values (Energy dashboard), per-battery values, status messages.
- CCUv2 settings: min/max SoC, offline output power, CCU output limit, power meter type, charge plan, UPS mode, automatic calibration.
- Options dialog for polling interval and "Ignore SSL".
- CCUv1: expired token is renewed automatically with e-mail + CCU ID.

### Fixes
- hassfest: select translations moved from `options` to `state`.
- Removed an extra refresh timer in the sensor platform that was never cancelled.
- Config entries get a unique ID, so the same CCU cannot be added twice.
- v1 login body is sent as JSON instead of string concatenation.

### Maintenance
- One coordinator per config entry, created in `__init__` (with `config_entry`); sensors are coordinator entities.
- CCUv2: only live values are fetched on every poll; batteries (60 s), status (2 min), daily values (60 s) and settings (5 min) are cached.
- Tests for v1 and v2 (`pytest.ini`), pytest job enabled in the lint workflow.

## [0.2.0] - 2026-02-18
- Configuration entities (same as the web interface), German and English translations.

## [0.1.6] - 2026-02-06
- HACS checks, lint and validate workflows; manifest order fixed.

## [0.1.5] - 2026-01-27
- Fixed component path; images in README.

## [0.1.4] - 2026-01-26
- Release workflow.
