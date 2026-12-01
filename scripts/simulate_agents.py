import argparse
import getpass
import json
import math
import random
import sys
import time
import uuid

from http.cookiejar import CookieJar
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import (
    HTTPCookieProcessor,
    Request,
    build_opener,
)


PROJECT_ROOT = Path(__file__).resolve().parents[1]
REGISTRY_FILE = PROJECT_ROOT / "data" / "simulator_agents.json"

AGENT_COUNT = 50
AGENT_PREFIX = "DEMO-"

# Regional illustrative routes. These are GPS simulation paths,
# not verified road-navigation routes.
ROUTES = [
    [
        (59.9139, 10.7522), (59.9290, 10.7000),
        (59.9500, 10.6800), (59.9400, 10.8000),
        (59.9139, 10.7522),
    ],
    [
        (60.3913, 5.3221), (60.4050, 5.3400),
        (60.4200, 5.3000), (60.4000, 5.2700),
        (60.3913, 5.3221),
    ],
    [
        (63.4305, 10.3951), (63.4450, 10.4200),
        (63.4500, 10.3700), (63.4150, 10.3500),
        (63.4305, 10.3951),
    ],
    [
        (58.9690, 5.7331), (58.9850, 5.7500),
        (58.9900, 5.7000), (58.9550, 5.6900),
        (58.9690, 5.7331),
    ],
    [
        (69.6492, 18.9553), (69.6650, 18.9700),
        (69.6700, 18.9200), (69.6300, 18.9300),
        (69.6492, 18.9553),
    ],
    [
        (58.1599, 8.0182), (58.1750, 8.0400),
        (58.1800, 7.9900), (58.1450, 7.9800),
        (58.1599, 8.0182),
    ],
    [
        (62.4722, 6.1495), (62.4900, 6.1700),
        (62.5000, 6.1200), (62.4600, 6.1100),
        (62.4722, 6.1495),
    ],
    [
        (61.1153, 10.4662), (61.1300, 10.4900),
        (61.1400, 10.4500), (61.1000, 10.4400),
        (61.1153, 10.4662),
    ],
]


def http_json(opener, base_url, path, method="GET", payload=None,
              token=None):
    data = None

    headers = {
        "Accept": "application/json",
        "User-Agent": "GPSAgentTracker-DemoSimulator/1.0",
    }

    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"

    if token:
        headers["Authorization"] = f"Bearer {token}"

    request = Request(
        base_url.rstrip("/") + path,
        data=data,
        headers=headers,
        method=method,
    )

    try:
        with opener.open(request, timeout=15) as response:
            body = response.read().decode("utf-8")
            return response.status, json.loads(body) if body else {}

    except HTTPError as error:
        body = error.read().decode("utf-8", errors="replace")
        try:
            details = json.loads(body)
        except json.JSONDecodeError:
            details = {"detail": body[:500]}

        raise RuntimeError(
            f"HTTP {error.code}: {details}"
        ) from None

    except URLError as error:
        raise RuntimeError(
            f"Cannot connect to server: {error.reason}"
        ) from None


def load_registry():
    if not REGISTRY_FILE.exists():
        return {"version": 1, "agents": {}}

    try:
        data = json.loads(REGISTRY_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        raise RuntimeError(
            "Simulator token registry is unreadable. "
            "Do not delete it until you have checked for a backup."
        )

    if data.get("version") != 1 or not isinstance(data.get("agents"), dict):
        raise RuntimeError("Simulator token registry has an invalid format.")

    for code, token in data["agents"].items():
        if not isinstance(code, str) or not isinstance(token, str) or not token:
            raise RuntimeError("Simulator token registry contains invalid data.")

    return data


def save_registry(registry):
    REGISTRY_FILE.parent.mkdir(parents=True, exist_ok=True)

    temporary = REGISTRY_FILE.with_suffix(".tmp")
    temporary.write_text(
        json.dumps(registry, indent=2),
        encoding="utf-8",
    )
    temporary.replace(REGISTRY_FILE)


def login(opener, base_url):
    password = getpass.getpass("Administrator password: ")

    if not password:
        raise RuntimeError("Administrator password cannot be empty.")

    try:
        _, result = http_json(
            opener,
            base_url,
            "/api/auth/login",
            method="POST",
            payload={"password": password},
        )
    finally:
        password = None

    if not result.get("authenticated"):
        raise RuntimeError("Administrator login was not confirmed.")

    print("Administrator login successful.")


def provision_agents(opener, base_url, registry):
    _, server_agents = http_json(
        opener,
        base_url,
        "/api/agents",
    )

    existing = {
        agent["agent_code"]: agent
        for agent in server_agents
        if isinstance(agent, dict) and "agent_code" in agent
    }

    codes = [
        f"{AGENT_PREFIX}{number:03d}"
        for number in range(1, AGENT_COUNT + 1)
    ]

    # Never adopt an existing agent without its original token.
    missing_tokens = [
        code for code in codes
        if code in existing and code not in registry["agents"]
    ]

    if missing_tokens:
        raise RuntimeError(
            "These demo agents already exist, but their device tokens "
            "are not saved in the simulator registry: "
            + ", ".join(missing_tokens)
            + ". The API cannot reveal their original tokens. "
              "Resolve these agents before running the simulator."
        )

    for number, code in enumerate(codes, start=1):
        if code in existing:
            continue

        payload = {
            "agent_code": code,
            "name": f"Demo Agent {number:02d}",
        }

        _, result = http_json(
            opener,
            base_url,
            "/api/agents",
            method="POST",
            payload=payload,
        )

        device_token = result.get("device_token")

        if not device_token:
            raise RuntimeError(
                f"Registration of {code} did not return a device token."
            )

        # Save each token immediately, before registering another agent.
        registry["agents"][code] = device_token
        save_registry(registry)

        print(f"Registered {code}.")

    print(f"Provisioning complete: {AGENT_COUNT} demo agents ready.")
    return codes


def distance_km(a, b):
    radius = 6371.0

    lat1 = math.radians(a[0])
    lat2 = math.radians(b[0])
    delta_lat = math.radians(b[0] - a[0])
    delta_lon = math.radians(b[1] - a[1])

    value = (
        math.sin(delta_lat / 2) ** 2
        + math.cos(lat1) * math.cos(lat2)
        * math.sin(delta_lon / 2) ** 2
    )

    return 2 * radius * math.asin(min(1.0, math.sqrt(value)))


def bearing_degrees(a, b):
    lat1 = math.radians(a[0])
    lat2 = math.radians(b[0])
    delta_lon = math.radians(b[1] - a[1])

    y = math.sin(delta_lon) * math.cos(lat2)
    x = (
        math.cos(lat1) * math.sin(lat2)
        - math.sin(lat1) * math.cos(lat2) * math.cos(delta_lon)
    )

    return (math.degrees(math.atan2(y, x)) + 360) % 360


def interpolate(a, b, fraction):
    return (
        a[0] + (b[0] - a[0]) * fraction,
        a[1] + (b[1] - a[1]) * fraction,
    )


def create_agent_state(code, index):
    route = ROUTES[index % len(ROUTES)]

    segment = random.randrange(len(route) - 1)
    speed_kmh = random.uniform(25, 65)

    return {
        "code": code,
        "route": route,
        "segment": segment,
        "progress": random.random() * distance_km(
            route[segment],
            route[segment + 1],
        ),
        "speed_kmh": speed_kmh,
        "last_move": time.monotonic(),
        "online": True,
        "next_transition": time.monotonic() + random.uniform(120, 240),
        "next_report": time.monotonic() + random.uniform(0, 5),
    }


def advance_agent(state, now):
    elapsed = max(0.0, now - state["last_move"])
    state["last_move"] = now

    remaining = state["speed_kmh"] * elapsed / 3600.0
    route = state["route"]

    while remaining > 0:
        start = route[state["segment"]]
        end = route[state["segment"] + 1]
        segment_length = distance_km(start, end)

        available = segment_length - state["progress"]

        if remaining < available:
            state["progress"] += remaining
            remaining = 0
        else:
            remaining -= available
            state["segment"] = (state["segment"] + 1) % (len(route) - 1)
            state["progress"] = 0.0

    start = route[state["segment"]]
    end = route[state["segment"] + 1]
    length = distance_km(start, end)

    fraction = min(1.0, state["progress"] / max(length, 0.000001))

    position = interpolate(start, end, fraction)
    heading = bearing_degrees(start, end)

    return position, heading


def run_simulation(opener, base_url, codes, registry):
    states = [
        create_agent_state(code, index)
        for index, code in enumerate(codes)
    ]

    print()
    print("GPS simulation is running.")
    print("Agents move continuously and alternate between online/offline.")
    print("Press Ctrl+C to stop.")
    print()

    try:
        while True:
            now = time.monotonic()

            for state in states:
                position, heading = advance_agent(state, now)

                if now >= state["next_transition"]:
                    state["online"] = not state["online"]

                    if state["online"]:
                        state["next_transition"] = now + random.uniform(120, 240)
                        state["next_report"] = now
                        print(f'{state["code"]}: ONLINE')
                    else:
                        # More than 120 seconds ensures the dashboard
                        # eventually displays "Not reporting".
                        state["next_transition"] = now + random.uniform(130, 180)
                        print(f'{state["code"]}: OFFLINE')

                if not state["online"] or now < state["next_report"]:
                    continue

                payload = {
                    "client_request_id": str(uuid.uuid4()),
                    "latitude": round(position[0], 7),
                    "longitude": round(position[1], 7),
                    "accuracy": 8,
                    "speed": round(state["speed_kmh"] / 3.6, 2),
                    "heading": round(heading, 2),
                }

                token = registry["agents"][state["code"]]

                try:
                    http_json(
                        opener,
                        base_url,
                        f'/api/agents/{state["code"]}/locations',
                        method="POST",
                        payload=payload,
                        token=token,
                    )

                    state["next_report"] = now + random.uniform(7, 12)

                except RuntimeError as error:
                    print(f'{state["code"]}: GPS update failed: {error}')
                    state["next_report"] = now + 10

            time.sleep(0.5)

    except KeyboardInterrupt:
        print("\nSimulator stopped. Demo agents remain registered.")


def main():
    parser = argparse.ArgumentParser(
        description="Simulate 50 GPS agents for GPSAgentTracker."
    )

    parser.add_argument(
        "--url",
        default="http://127.0.0.1:8000",
        help="GPSAgentTracker base URL (default: http://127.0.0.1:8000)",
    )

    args = parser.parse_args()
    base_url = args.url.rstrip("/")

    registry = load_registry()

    opener = build_opener(HTTPCookieProcessor(CookieJar()))

    print("GPSAgentTracker — Demo GPS Simulator")
    print(f"Server: {base_url}")
    print(f"Agents: {AGENT_COUNT}")
    print()

    login(opener, base_url)
    codes = provision_agents(opener, base_url, registry)

    run_simulation(opener, base_url, codes, registry)


if __name__ == "__main__":
    try:
        main()
    except RuntimeError as error:
        print(f"\nERROR: {error}", file=sys.stderr)
        sys.exit(1)
    except KeyboardInterrupt:
        print("\nStopped.")