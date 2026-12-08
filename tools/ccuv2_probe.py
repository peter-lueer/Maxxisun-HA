"""Standalone probe for the Maxxisun CCUv2 backend (no Home Assistant needed, stdlib only).

Usage (run from the repository root):
    python tools/ccuv2_probe.py login  <email>   # sends LOGIN with empty token -> code by email
    python tools/ccuv2_probe.py confirm <code> [--clear-tokens]
    python tools/ccuv2_probe.py data              # GET_USER, DATA live/today, STATUS_DEVICE
    python tools/ccuv2_probe.py extra             # DATA liveBttr / liveTemp / liveCCUPower

The token is cached in tools/.ccuv2_token.json (do not commit this file).
"""

import datetime as dt
import json
import ssl
import sys
import urllib.request
from pathlib import Path

URL = "https://api.maxxisun.app:3000"
API_KEY = "ff83180d-b551-4763-b245-8f08c70f5df3"
APP_VERSION = "1.5.0 (e3e6416)"
PLATFORM = (
    "Mozilla/5.0 (Linux; Android 14; K; wv) AppleWebKit/537.36 (KHTML, like Gecko) "
    "Version/4.0 Chrome/131.0.0.0 Mobile Safari/537.36"
)
TOKEN_FILE = Path(__file__).with_name(".ccuv2_token.json")


def load_state() -> dict:
    return json.loads(TOKEN_FILE.read_text()) if TOKEN_FILE.exists() else {}


def save_state(state: dict) -> None:
    TOKEN_FILE.write_text(json.dumps(state, indent=2))


def call(cmd: str, payload: dict, token: str) -> dict:
    req = urllib.request.Request(
        URL,
        data=json.dumps(payload).encode(),
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Accept": "application/json, text/plain, */*",
            "api": API_KEY,
            "token": token,
            "app-version": APP_VERSION,
            "platform": PLATFORM,
            "cmd": cmd,
        },
    )
    with urllib.request.urlopen(req, timeout=50, context=ssl.create_default_context()) as resp:
        body = resp.read().decode()
        print(f"--- {cmd}: HTTP {resp.status}")
    data = json.loads(body)
    shown = {k: ("<token>" if k == "token" else v) for k, v in data.items()}
    print(json.dumps(shown, indent=2, ensure_ascii=False)[:6000])
    return data


def main() -> None:
    if len(sys.argv) < 2:
        print(__doc__)
        return
    state = load_state()
    action = sys.argv[1]

    if action == "login":
        email = sys.argv[2]
        # Token header must be sent EMPTY for LOGIN, otherwise the backend answers error 2.
        res = call("LOGIN", {"email": email, "lpv": 2}, "")
        if res.get("token"):
            state = {"email": email, "token": res["token"], "stage": "pre"}
            save_state(state)
        print("\n=> Code per Mail abwarten, dann: python tools/ccuv2_probe.py confirm <code>")

    elif action == "confirm":
        code = sys.argv[2]
        clear = "--clear-tokens" in sys.argv
        res = call("CONFIRM", {"code": code, "clearTokens": clear, "lpv": 2}, state.get("token", ""))
        if res.get("error") == 0 and res.get("confirmed"):
            # CONFIRM returns no new token: the LOGIN token becomes the session token
            state.update(token=res.get("token") or state.get("token", ""), stage="session")
            save_state(state)
            print("\n=> Token gespeichert. Weiter mit: python tools/ccuv2_probe.py data")

    elif action == "data":
        token = state.get("token", "")
        res = call("GET_USER", {}, token)
        if res.get("token") and res["token"] != token:
            token = res["token"]
            state["token"] = token
            save_state(state)
            print("(Token wurde vom Backend erneuert und gespeichert)")
        devices = (res.get("user") or {}).get("devices") or []
        now = dt.datetime.now().astimezone()
        start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        end = start + dt.timedelta(days=1)
        for dev in devices:
            name = dev.get("name")
            call("DATA", {"deviceName": name, "requestType": "live", "v": 3}, token)
            call(
                "DATA",
                {
                    "deviceName": name,
                    "requestType": "today",
                    "minTimestamp": int(start.timestamp() * 1000),
                    "maxTimestamp": int(end.timestamp() * 1000),
                    "v": 3,
                },
                token,
            )
            if str(name).lower().startswith("ccu2-"):
                call("STATUS_DEVICE", {"name": name}, token)
    elif action == "extra":
        # battery / temperature / CCU power details (as used by the app's sub pages)
        token = state.get("token", "")
        res = call("GET_USER", {}, token)
        for dev in (res.get("user") or {}).get("devices") or []:
            name = dev.get("name")
            if not str(name).lower().startswith("ccu2-"):
                continue
            call("DATA", {"deviceName": name, "requestType": "liveBttr", "v": 1}, token)
            call("DATA", {"deviceName": name, "requestType": "liveTemp", "range": -1, "v": 2}, token)
            call("DATA", {"deviceName": name, "requestType": "liveCCUPower", "range": 5, "v": 2}, token)
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
