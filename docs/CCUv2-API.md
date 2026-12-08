# CCUv2-API (aus der Maxxicharge-App 1.5.0 abgeleitet)

Quelle: `de.maxxisun.maxxichargeapp.apk`, Capacitor/Angular-App, Build 2026-11-26, Git-ID `e3e6416`.
Alles hier steht so im JS-Bundle (`assets/public/main.*.js`), außer wo **(Annahme)** steht.

## Unterschied zu CCUv1 (bisherige Integration)

| | CCUv1 (Integration bisher) | CCUv2 (App) |
|---|---|---|
| Host | `https://maxxisun.app:3000` | `https://api.maxxisun.app:3000` |
| Pfad | REST: `/api/authentication/log-in`, `/api/device/last`, `/api/device/config` | immer `POST` auf die Root-URL, kein Pfad |
| Befehl | über Pfad + HTTP-Methode | Header `cmd: <BEFEHL>` |
| Auth | `Authorization: Bearer <jwt>` | Header `token: <token>` |
| Zusätzliche Header | – | `api: ff83180d-b551-4763-b245-8f08c70f5df3` (fester App-Key), `app-version: 1.5.0 (e3e6416)`, `platform: <WebView-User-Agent>`, `Content-Type: application/json` |
| Login | E-Mail + CCU-ID → JWT | 2-stufig: `LOGIN` (E-Mail) → Code per Mail → `CONFIRM` (Code) → Token |
| Antwort | Daten direkt | immer JSON `{error, token?, data?, user?}`; `error: 0` = OK |
| Settings schreiben | `PUT /api/device/config` mit Teilobjekt | `cmd: UPDATE_DEVICE` mit dem **kompletten** Geräteobjekt |

## Fehlercodes (`error`)

`0` OK · `1` unbekannt · `3` existiert bereits · `4` nicht gefunden (Login: Konto unbekannt) · `6`, `30`, `111` zeigen jeweils einen Dialog (Bedeutung unklar) · `7`, `8` geräte-/codebezogene Fehler · `90` maximale Anzahl Logins erreicht (App fragt dann, ob andere Sitzungen abgemeldet werden sollen, und schickt `CONFIRM` erneut mit `clearTokens: true`) · `91` Token ungültig → Logout.

HTTP-Status muss 200 sein. Enthält eine Antwort ein `token`, übernimmt die App es (z. B. bei `GET_USER`).

## Login

1. `cmd: LOGIN`, Body `{"email": "...", "lpv": 2}` → `{error: 0, token: "<vorläufiges Token>"}`; Code geht per Mail raus.
2. `cmd: CONFIRM`, Header `token: <vorläufiges Token>`, Body `{"code": "123456", "clearTokens": false, "lpv": 2}` → `{error: 0, confirmed: true, token, user}`.
3. Weitere Befehle: `RESEND` (`{}`) schickt den Code erneut, `LOGOUT` (`{type: 0|1|2}` = dieses Gerät/andere/alle).

## Daten (`cmd: DATA`)

Body `{deviceName, requestType, v, ...}`:

| requestType | Zusatz | Antwort `data` |
|---|---|---|
| `live` (v 3) | – | Array mit 6 Werten in W: `[PV, CONS (Haus), CAP (SoC %), GRD (Netz), CCU, TEMP]`; bei V2-Geräten fehlen Werte als `null` |
| `today` (v 3) | `minTimestamp`, `maxTimestamp` (ms, lokaler Tagesbeginn bis nächster Tagesbeginn) | 6 Werte in kWh: `[PV, CONS, CCUCONS, CCUFEED, GRDCONS, GRDFEED]` |
| `liveBttr` (v 1) | – | je Batterie `[Kapazität Wh, Energieinhalt Wh, SoC %, Ladeleistung W, Entladeleistung W, Spannung mV, ?, SW-Version]`; bei Clustern Objekt `{ccuId: [...]}`. Real: `[5222, 3864, 74, 0, 147, 52820, 643, "6.7.1"]` |
| `liveTemp` (v 2) | `range` | real: `[Zeitstempel ms, °C]` |
| `liveCCUPower` (v 2) | `range` | real: `[Zeitstempel ms, W]` |
| `liveCons` (v 2) | `range` (Sekunden) | Zeitreihe |
| `history` (v 3) | `minTimestamp`, `maxTimestamp` | `[startTs(s), 4 Werte pro Stunde …]` |

Weitere: `STATUS_DEVICE` (`{name}`, nur `ccu2-*`, ab FW 2.5.0), `STATUS_DEVICE_V1` (`{name}`, Kalibrierstatus `maxxi-*`), `GET_USER` (`{}` → `user` mit `devices[]`), `REBOOT_DEVICE` (`{name}`), `LATEST_FW` (`{name, fw}`), `THIRD_PARTY_TOKEN_INFO/ADD/DELETE` (Verbindungsschlüssel für freigeschaltete Drittanbieter; wie Drittanbieter den Schlüssel nutzen, steht nicht in der App).

## Geräteobjekt (aus `GET_USER`, zurück per `UPDATE_DEVICE`)

`name` (`ccu2-…` = V2, `maxxi-…` = V1), `type` (1 = V1, 2 = V2), `firmwareVersion`, `macAddress`, `smartMeterType`, `smartMeterIP`, `powerMeterAPIKey`, `limitBatteryDischarge`, `limitBatteryCharge`, `offlinePowerOutput`, `limitCCUPowerOut`, `upsMode`, `chargePlan` (`"none"|"time"|"price"`), `chargingPlans`, `r2pLic` (`none|limitedPower|fullPower|multiuse`), `inverterVariant`, `bat`, `subDevices`, `multiuse`, `timezone`, `needFWUpdate`, `pending`.
Nur V1: `batteries`, `maxOutputPower`, `baseLoad`, `threshold`, `ccuSpeed`, `dcAlgorithm`, `autoCalibration` (auf dem Draht als Zahl).

Grenzen V2 (App klemmt auf diese Werte): `limitBatteryDischarge` 0–100, `limitBatteryCharge` 20–100, `offlinePowerOutput` 65–800, `limitCCUPowerOut` 0–100, `chargePlan` 0–2.

`smartMeterType` auf dem Draht: `99` keiner, `1` Poweropti, `4` EcoTracker, `6` IOmeter, `8` Shelly 3EM, `9` Shelly Pro 3EM, `10` Shelly Pro 3EM 3CT 63.

## Annahmen / ungeprüft

- Vorzeichen von `GRD`/`CONS`/`CCU` (Bezug vs. Einspeisung) nur aus der Animationslogik abgeleitet: `GRD < 0` und `GRD > 0` animieren unterschiedliche Richtungen, `CONS < 0` zeigt „Produktion heute“.
- `TEMP` in °C (App färbt > 90 rot, < 70 grün).
- `platform`-Header: die App schickt den WebView-User-Agent; der genaue Wert sollte egal sein.
- Ob der Server eine CCUv2 über die alte v1-REST-API bedient, wurde nicht geprüft.
- Kein Test gegen das echte Backend; alle Tests laufen gegen einen Mock.

## Am echten Backend bestätigt (2026-12-07)

- `LOGIN` braucht einen leeren `token`-Header (sonst Error 2). `CONFIRM` liefert kein neues Token; das LOGIN-Token wird zum Sitzungstoken.
- `live` `[0, 299, 72.5, null, 299, 28]`, `today` `[0.95, 3.213, 0, 3.213, 0, 0]`, `STATUS_DEVICE` `{name: {texts: [{header, info}], timestamp}}`.
- Eine CCUv1 im selben Konto liefert über diese API leere `DATA`-Listen.
- Batterie-Feldbedeutung aus den Labels der App-Batterieseite; Index 6 ist dort nicht angezeigt (unbekannt).
