# Changelog

## [2.0.5] - unreleased

### Changed
- The `last_update` attribute of the sensors was removed. It changed on every poll, so the recorder stored a new
  row for every sensor on every poll even when the value itself was unchanged. The time is now available as one
  diagnostic sensor "Last Update" per device. Templates or automations that read the attribute must be switched
  to the new sensor.
- CCUv1: number entities have limits per setting instead of 0-1000 for all of them: min / max SoC 0-100 %,
  number of batteries 0-16. The power settings keep 0-1000 W.

### Features
- CCUv1: state of charge and Wi-Fi signal have a device class and state class, so they get long-term statistics.
- Documentation: setup and login guide in English ([docs/setup.md](docs/setup.md)) and German
  ([docs/einrichtung.md](docs/einrichtung.md)).

### Fixes
- Timestamps from the backend are converted timezone aware (UTC), and a timestamp that is not a number no longer
  breaks the state update of a sensor.
- CCUv2: battery energy sensors also integrate with a polling interval of 600 s (the gap limit of 600 s was
  exceeded by every regular sample before, so the value stayed at 0).
- CCUv2: re-authentication stays on the account of the entry. A failed code request is shown on the re-auth
  dialog instead of the setup form with an editable e-mail address, and a token of an account that does not
  contain the device is not stored.
- CCUv2: in a cluster an empty battery list of the device is no longer replaced by the batteries of another CCU.
- CCUv1: all requests have a timeout of 30 s (the default was 5 minutes); a timeout during setup is reported as
  "Cannot connect".
- CCUv1: if the backend does not report a device ID, the CCU ID of the entry is used instead of "unknown"
  (which collided when several CCUs were set up).
- Number and select entities no longer swallow errors that can no longer occur there; errors while changing a
  setting are shown in the UI.

### Maintenance
- Release workflow: `softprops/action-gh-release` updated from v1 to v2.
- Tests for re-authentication (success, other account, failed code request), device selection with several
  CCUv2 devices, cluster battery answers, the last update sensor, v1 entity metadata and the battery energy
  with a long polling interval.

## [2.0.4] - unreleased

### Fixes
- Settings: writes are serialized and always based on the current device settings, which are read from the backend
  right before writing. A change made in the app since the last poll is no longer overwritten with its old value,
  and two quick changes in Home Assistant no longer overwrite each other (CCUv1 and CCUv2).
- CCUv1: an expired token while changing a setting triggers a re-login and the write is repeated once
  (previously the change failed with "HTTP 401").
- CCUv1: a failed re-login is no longer repeated on every poll. The next attempt is made after 60 s, doubled on
  every further failure up to 1 hour.
- CCUv1: connection errors while changing a setting are reported as a proper error message.
- CCUv2: battery sensors are added as soon as the batteries are reported. They no longer stay missing until a
  reload when the battery request failed during startup, and batteries added later get their sensors automatically.

### Maintenance
- Tests for the v1 re-login backoff, the v1 write with an expired token, the v2 write based on current settings
  and battery sensors added after setup.

## [2.0.3] - 2026-12-08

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
