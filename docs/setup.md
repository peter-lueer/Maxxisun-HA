# Setup and login

This page explains how to install the Maxxisun integration and how to connect a CCU in Home Assistant.
German version: [einrichtung.md](einrichtung.md).

## Requirements

- Home Assistant with [HACS](https://hacs.xyz/) installed.
- A CCU that is online and already registered with Maxxisun:
  - **CCUv1**: you can log in at maxxisun.app with your e-mail address and the CCU ID.
  - **CCUv2**: the device is set up in the Maxxicharge app.
- Home Assistant needs internet access. The integration talks to the Maxxisun cloud
  (`maxxisun.app:3000` for CCUv1, `api.maxxisun.app:3000` for CCUv2), not to the CCU in your network.

## 1. Install the integration

1. Open HACS, open the menu (⋮) and choose **Custom repositories**.
2. Add `https://github.com/peter-lueer/Maxxisun-HA` with the type **Integration**.
3. Search for **Maxxisun** in HACS, download it and restart Home Assistant.

## 2. Add the integration

1. Open **Settings → Devices & services → Add integration** and search for **Maxxisun**.
2. Choose the generation of your CCU:
   - **CCUv1 (maxxisun.app, email + CCU ID)**
   - **CCUv2 (Maxxicharge app account, email code)**

Which one do you have? In the Maxxicharge app a CCUv2 has a device name that starts with `ccu2-`,
a CCUv1 has a name that starts with `maxxi-`.

## 3a. Login for a CCUv1

| Field | Meaning |
|---|---|
| Email | E-mail address of your Maxxisun account |
| CCU | The CCU ID you also use to log in at maxxisun.app |
| Polling interval (s) | How often data is fetched, 5 to 600 seconds, default 30 |
| Ignore SSL | See [Ignore SSL](#ignore-ssl) |

There is no password and no confirmation code. Home Assistant stores the e-mail address, the CCU ID and the
session token. When the token expires, the integration logs in again on its own.

## 3b. Login for a CCUv2

The login works like in the Maxxicharge app: with a code that is sent by e-mail.

1. Enter the **e-mail address of your Maxxicharge app account**, the polling interval and, if needed,
   "Ignore SSL". After you submit the form the backend sends a confirmation code to this address.
2. Enter the **confirmation code** from the e-mail.
3. If the account has several CCUv2 devices, **choose the device**. With one device this step is skipped.

Things to know:

- Home Assistant counts as one logged-in session, like a phone with the app. If you get the message
  *"Maximum number of logins reached"*, tick **Log out other sessions** and enter the code again.
  This also logs out the app on your phones; you have to log in there again.
- Only CCUv2 devices are offered. A CCUv1 in the same account has to be added with the CCUv1 login.
- Every device can be added once. To add another CCUv2 of the same account, start "Add integration" again;
  a new code is sent for each run.
- Home Assistant stores the e-mail address and the session token, not the code.

## 4. Change the options later

Open **Settings → Devices & services → Maxxisun → Configure** to change the polling interval and
"Ignore SSL". The integration is reloaded after saving. A new login is not needed.

## Re-authentication (CCUv2)

When the session of a CCUv2 is no longer valid (for example after "Log out other sessions" in the app),
Home Assistant shows **Re-authentication required** for the entry.

1. Open the notification or the entry and choose **Re-authenticate**.
2. Confirm. A new code is sent to the e-mail address of the entry.
3. Enter the code.

The e-mail address cannot be changed here. The new login is only accepted if the account still contains the
device of the entry. To move a device to another account, delete the entry and add it again.

A CCUv1 does not need this: its token is renewed automatically. If that fails (for example because the CCU ID
is no longer valid), the next attempt is made after 60 seconds, then with growing pauses up to one hour.

## Ignore SSL

"Ignore SSL" switches off the check of the server certificate. Leave it switched off unless the connection
fails with a certificate error. With the option switched on, the connection is still encrypted but Home
Assistant no longer verifies that it is really talking to the Maxxisun server.

## Error messages

| Message | What it means | What to do |
|---|---|---|
| Cannot connect | The Maxxisun server did not answer or the request timed out | Check the internet connection of Home Assistant and try again later; for certificate errors see "Ignore SSL" |
| Authentication failed | The server rejected the login | CCUv1: check e-mail address and CCU ID. CCUv2: request a new code |
| No token received | CCUv1: the server accepted the request but sent no token | Try again later |
| No account found for this email | CCUv2: the e-mail address is not known | Use the address of the Maxxicharge app account |
| Invalid confirmation code | CCUv2: the code is wrong or expired | Enter the newest code, or start again to get a new one |
| Maximum number of logins reached | CCUv2: too many sessions for this account | Tick "Log out other sessions" and enter the code again |
| No devices found in this account | CCUv2: the account has no CCUv2 | Check the device in the app; a CCUv1 uses the CCUv1 login |
| Device is already configured | This CCU already has an entry | Use the existing entry |
| The device of this entry was not found in the account | Re-authentication with an account that does not contain the device | Log in with the account the device belongs to |

## Debug logging

For a bug report, switch on debug logging under **Settings → Devices & services → Maxxisun → ⋮ →
Enable debug logging**, reproduce the problem and switch it off again. Home Assistant then offers the log
file for download. Tokens are not written to the log; check the file for your e-mail address before you
share it.
