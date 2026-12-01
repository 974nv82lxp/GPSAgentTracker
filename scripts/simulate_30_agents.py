import argparse
import getpass
import json
import logging
import math
import random
import sys
import time
import uuid

from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, build_opener, HTTPCookieProcessor
from http.cookiejar import CookieJar

ROOT = Path(__file__).resolve().parent.parent
TOKEN_FILE = ROOT / "data" / "simulated_agents_tokens.json"
LOG_FILE = ROOT / "logs" / "simulated_agents.log"

BASE_URL = "http://127.0.0.1:8000"
AGENT_COUNT = 30
REPORT_INTERVAL = 30

AGENTS = [
    f"SIM30-{number:03d}"
    for number in range(1, AGENT_COUNT + 1)
]

logging.basicConfig(
    filename=str(LOG_FILE),
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
    encoding="utf-8"
)

cookies = CookieJar()
opener = build_opener(HTTPCookieProcessor(cookies))


def api_request(path, method="GET", payload=None, token=None):
    headers = {
        "Accept": "application/json",
    }

    body = None

    if payload is not None:
        body = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"

    if token:
        headers["Authorization"] = f"Bearer {token}"

    request = Request(
        BASE_URL + path,
        data=body,
        headers=headers,
        method=method
    )

    try:
        with opener.open(request, timeout=15) as response:
            content = response.read().decode("utf-8")
            return json.loads(content) if content else {}

    except HTTPError as error:
        details = error.read().decode("utf-8", errors="replace")
        raise RuntimeError(
            f"HTTP {error.code} for {path}: {details}"
        ) from error

    except URLError as error:
        raise RuntimeError(
            f"Cannot reach GPSAgentTracker at {BASE_URL}: {error}"
        ) from error


def save_tokens(tokens):
    # Write directly to the existing file. Avoid Windows os.replace()
    # permission problems encountered with the previous implementation.
    with TOKEN_FILE.open("w", encoding="utf-8") as file:
        json.dump(tokens, file, indent=2)

def setup_agents():
    tokens = {}

    if TOKEN_FILE.exists():
        tokens = json.loads(TOKEN_FILE.read_text(encoding="utf-8"))

    missing = [code for code in AGENTS if code not in tokens]

    if not missing:
        print(f"All {AGENT_COUNT} simulated agents are already registered.")
        return

    print()
    print("GPSAgentTracker administrator login")
    password = getpass.getpass("Enter your admin password: ")

    if not password:
        raise RuntimeError("An administrator password is required.")

    print("\nLogging in...")

    api_request(
        "/api/auth/login",
        method="POST",
        payload={"password": password}
    )

    password = None

    print(f"Registering {len(missing)} simulated agents...")

    for number, code in enumerate(missing, start=1):
        agent_number = int(code.split("-")[1])

        result = api_request(
            "/api/agents",
            method="POST",
            payload={
                "agent_code": code,
                "name": f"SIMULATED TEST AGENT {agent_number:03d}"
            }
        )

        device_token = result.get("device_token")

        if not device_token:
            raise RuntimeError(
                f"Registration of {code} did not return a device token."
            )

        tokens[code] = device_token
        save_tokens(tokens)

        print(f"Registered {code} ({number}/{len(missing)})")

    print(f"\nRegistration complete: {len(tokens)} stored agent tokens.")


def simulated_position(index, cycle):
    # Synthetic test area around central Oslo.
    center_lat = 59.9139
    center_lon = 10.7522

    angle = index * 2.399963 + cycle * 0.035
    radius = 500 + (index % 10) * 250

    # Small gradual movement, not real GPS data.
    east = radius * math.cos(angle)
    north = radius * math.sin(angle)

    latitude = center_lat + north / 111320
    longitude = center_lon + east / (
        111320 * math.cos(math.radians(center_lat))
    )

    return round(latitude, 7), round(longitude, 7)


def send_report(code, token, index, cycle):
    latitude, longitude = simulated_position(index, cycle)

    payload = {
        "client_request_id": str(uuid.uuid4()),
        "latitude": latitude,
        "longitude": longitude,
        "accuracy": round(random.uniform(5, 20), 1),
        "speed": round(random.uniform(0, 12), 2),
        "heading": round(random.uniform(0, 359), 1),
        "recorded_at": datetime.now(timezone.utc).isoformat()
    }

    api_request(
        f"/api/agents/{code}/locations",
        method="POST",
        payload=payload,
        token=token
    )


def run_simulator():
    if not TOKEN_FILE.exists():
        raise RuntimeError("Agent tokens are missing. Run setup first.")

    tokens = json.loads(TOKEN_FILE.read_text(encoding="utf-8"))

    missing = [code for code in AGENTS if code not in tokens]

    if missing:
        raise RuntimeError(
            f"Missing tokens for {len(missing)} agents. Run setup again."
        )

    print("\n===== GPS SIMULATOR STARTED =====")
    print(f"Simulated agents: {AGENT_COUNT}")
    print(f"Reporting interval: {REPORT_INTERVAL} seconds")
    print("Coordinates: synthetic Oslo test area")
    print("Press Ctrl+C to stop this foreground process.")
    print()

    logging.info("Simulator started with %s agents.", AGENT_COUNT)

    cycle = 0

    while True:
        cycle += 1
        started = time.monotonic()
        successful = 0
        failed = 0

        for index, code in enumerate(AGENTS):
            try:
                send_report(code, tokens[code], index, cycle)
                successful += 1

            except Exception as error:
                failed += 1
                logging.error("%s upload failed: %s", code, error)

        message = (
            f"Cycle {cycle}: {successful}/{AGENT_COUNT} reports successful; "
            f"{failed} failed."
        )

        print(
            datetime.now().astimezone().strftime("%H:%M:%S"),
            message,
            flush=True
        )

        logging.info(message)

        elapsed = time.monotonic() - started
        time.sleep(max(1, REPORT_INTERVAL - elapsed))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--setup", action="store_true")
    parser.add_argument("--run", action="store_true")
    args = parser.parse_args()

    try:
        if args.setup:
            setup_agents()
        elif args.run:
            run_simulator()
        else:
            parser.print_help()

    except KeyboardInterrupt:
        print("\nSimulator stopped.")
        logging.info("Simulator stopped by user.")
        return 0

    except Exception as error:
        print(f"\nERROR: {error}", file=sys.stderr)
        logging.exception("Simulator terminated.")
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
