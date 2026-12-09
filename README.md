# ![Maxxisun][maxxisun-ha-logo] Home Assistant Integration

[![GitHub Release][releases-shield]][releases]
[![hacs][hacsbadge]][hacs]
[![License][license-shield]](LICENSE)
[![Issues][issue-shield]](ISSUES)
[![GitHub Activity][commits-shield]][commits]
[![HacsStats][stats-shield]][ha-analytics]

A custom integration for [Maxxisun-CCUs]. This implementation focuses on reading the Maxxisun-API data and providing entities.

---

## 📦 Installation
1. Add Repository to "Custom Repositories"

2. Download and Install

[![Open your Home Assistant instance and open a repository inside the Home Assistant Community Store.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=peter-lueer&repository=Maxxisun-HA)

3. Add the integration and choose your CCU generation

[![Set up a new integration in Home Assistant](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=maxxisun)

Step-by-step guide with all dialogs, re-authentication and error messages:
[docs/setup.md](docs/setup.md) (English) · [docs/einrichtung.md](docs/einrichtung.md) (Deutsch).

### CCUv1
Enter the e-mail address and the CCU ID of your Maxxisun account. An expired token is renewed automatically.

### CCUv2
1. Enter the e-mail address of your Maxxicharge app account.
2. The backend sends a confirmation code to that address. Enter it in Home Assistant.
   If the maximum number of logins is reached, enable "Log out other sessions" (this also logs out the app).
3. If the account has several CCUv2 devices, choose one. Each device can only be added once.

When the CCUv2 session expires, Home Assistant asks you to re-authenticate (a new code is sent by e-mail).

### Options
Polling interval and "Ignore SSL" can be changed later under *Settings → Devices & services → Maxxisun → Configure*.

---

## 📊 Entities (CCUv2)

| Type | Entities |
|---|---|
| Live (every poll) | PV power, house power, grid power, CCU power, state of charge, CCU temperature |
| Today (every 60 s, kWh) | PV energy, house energy, CCU consumption / feed-in, grid consumption / feed-in – usable in the Energy dashboard |
| Batteries (every 60 s) | per battery: capacity, stored energy, SoC, charge / discharge power, voltage, software version; totals |
| Battery energy (kWh) | per battery: charge and discharge energy, integrated from the battery power with the trapezoidal rule (kept across restarts, usable in the Energy dashboard) |
| Status (every 2 min) | status messages of the CCU (e.g. offline power mode) |
| Settings | min / max SoC, offline output power, CCU output limit, power meter type, charge plan, UPS mode, automatic calibration |

Device settings are refreshed every 5 minutes and immediately after a change.
Details about the CCUv2 backend API: [docs/CCUv2-API.md](docs/CCUv2-API.md).


---
[Maxxisun-CCUs]: https://maxxisun.de/
[maxxisun-ha]: https://github.com/peter-lueer/Maxxisun-HA
[maxxisun-ha-logo]: https://raw.githubusercontent.com/peter-lueer/Maxxisun-HA/main/images/logo.png
[commits-shield]: https://img.shields.io/github/commit-activity/y/peter-lueer/Maxxisun-HA
[commits]: https://github.com/peter-lueer/Maxxisun-HA/commits/main
[hacs]: https://github.com/hacs/integration
[hacsbadge]: https://img.shields.io/badge/HACS-Custom-orange.svg
[license-shield]: https://img.shields.io/github/license/peter-lueer/Maxxisun-HA.svg
[issue-shield]: https://img.shields.io/github/issues/peter-lueer/Maxxisun-HA
[releases-shield]: https://img.shields.io/github/release/peter-lueer/Maxxisun-HA.svg
[releases]: https://github.com/peter-lueer/Maxxisun-HA/releases
[stats-shield]: https://img.shields.io/badge/dynamic/json?color=41BDF5&logo=home-assistant&label=integration%20usage&suffix=%20installs&cacheSeconds=15600&url=https://analytics.home-assistant.io/custom_integrations.json&query=$.maxxisun.total
[ha-analytics]: https://analytics.home-assistant.io/
