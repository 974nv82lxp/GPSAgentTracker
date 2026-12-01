import argparse
import ctypes
from datetime import datetime, timezone, timedelta
import json
from pathlib import Path
import sqlite3
import sys

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATABASE_PATH = PROJECT_ROOT / "data" / "gps_agent_tracker.db"
STATE_PATH = PROJECT_ROOT / "data" / "gps_activity_monitor_state.json"
LOG_PATH = PROJECT_ROOT / "logs" / "gps_activity_monitor.log"

MONITORED_AGENTS = ("AGENT001", "AGENT002")
INACTIVITY_MINUTES = 15


def log(message):
    timestamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    line = f"{timestamp} | {message}"
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with LOG_PATH.open("a", encoding="utf-8") as handle:
        handle.write(line + "\n")
    print(line)


def read_agent_activity():
    if not DATABASE_PATH.exists():
        raise FileNotFoundError(f"Database not found: {DATABASE_PATH}")

    database_uri = DATABASE_PATH.as_posix()
    connection = sqlite3.connect(
        f"file:{database_uri}?mode=ro",
        uri=True,
        timeout=10
    )

    try:
        placeholders = ",".join("?" for _ in MONITORED_AGENTS)
        rows = connection.execute(
            f"""
            SELECT agent_code, name, last_seen
            FROM agents
            WHERE agent_code IN ({placeholders})
            """,
            MONITORED_AGENTS
        ).fetchall()
    finally:
        connection.close()

    agents = {
        row[0]: {"name": row[1], "last_seen": row[2]}
        for row in rows
    }

    missing = [code for code in MONITORED_AGENTS if code not in agents]
    if missing:
        raise RuntimeError(
            "Agent(s) not found in database: " + ", ".join(missing)
        )

    return agents


def parse_last_seen(value):
    if not value:
        return None

    timestamp = datetime.fromisoformat(value.replace("Z", "+00:00"))

    if timestamp.tzinfo is None:
        timestamp = timestamp.replace(tzinfo=timezone.utc)

    return timestamp.astimezone(timezone.utc)


def load_state():
    if not STATE_PATH.exists():
        return {}

    try:
        return json.loads(STATE_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise RuntimeError(f"Could not read monitor state file: {error}")


def save_state(state):
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = STATE_PATH.with_suffix(".tmp")
    temporary_path.write_text(
        json.dumps(state, indent=2),
        encoding="utf-8"
    )
    temporary_path.replace(STATE_PATH)


def show_alert(title, message, no_popup):
    if no_popup:
        return

    try:
        ctypes.windll.user32.MessageBoxW(
            0,
            message,
            title,
            0x00000030 | 0x00000000
        )
    except Exception as error:
        log(f"Could not display Windows alert: {error}")


def main():
    parser = argparse.ArgumentParser(
        description="Monitor GPS reporting activity for configured agents."
    )
    parser.add_argument(
        "--no-popup",
        action="store_true",
        help="Log and print alerts without displaying a Windows popup."
    )
    args = parser.parse_args()

    now = datetime.now(timezone.utc)
    threshold = timedelta(minutes=INACTIVITY_MINUTES)

    agents = read_agent_activity()
    state = load_state()
    updated_state = dict(state)

    print("\n===== GPS DEVICE ACTIVITY MONITOR =====")
    print(f"Checked at: {now.isoformat(timespec='seconds')}")
    print(f"Inactivity threshold: {INACTIVITY_MINUTES} minutes\n")

    for code in MONITORED_AGENTS:
        agent = agents[code]
        last_seen = parse_last_seen(agent["last_seen"])

        if last_seen is None:
            age = None
            is_stale = True
            age_text = "No successful GPS upload recorded"
        else:
            age = now - last_seen
            is_stale = age >= threshold
            age_text = f"{age.total_seconds() / 60:.1f} minutes ago"

        previous = state.get(code)
        previous_stale = (
            previous.get("stale")
            if isinstance(previous, dict)
            else None
        )

        status = "INACTIVE" if is_stale else "ACTIVE"
        print(f"{code} ({agent['name']}): {status}")
        print(f"  Last successful upload: {age_text}")

        if previous_stale is None:
            if is_stale:
                message = (
                    f"{code} ({agent['name']}) has no recent GPS activity.\n"
                    f"Last successful upload: {age_text}.\n"
                    f"Threshold: {INACTIVITY_MINUTES} minutes."
                )
                log(f"ALERT: {message.replace(chr(10), ' ')}")
                show_alert("GPS DEVICE INACTIVE", message, args.no_popup)
            else:
                log(f"Baseline established: {code} is active.")
        elif is_stale and not previous_stale:
            message = (
                f"{code} ({agent['name']}) has stopped reporting GPS.\n"
                f"Last successful upload: {age_text}.\n"
                f"Threshold: {INACTIVITY_MINUTES} minutes."
            )
            log(f"ALERT: {message.replace(chr(10), ' ')}")
            show_alert("GPS DEVICE INACTIVE", message, args.no_popup)
        elif not is_stale and previous_stale:
            message = (
                f"{code} ({agent['name']}) has resumed GPS reporting.\n"
                f"Last successful upload: {age_text}."
            )
            log(f"RECOVERY: {message.replace(chr(10), ' ')}")
            show_alert("GPS DEVICE RECOVERED", message, args.no_popup)

        updated_state[code] = {
            "stale": is_stale,
            "last_seen": agent["last_seen"],
            "checked_at": now.isoformat(timespec="seconds")
        }

    save_state(updated_state)
    log("Activity check completed successfully.")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        log(f"MONITOR ERROR: {error}")
        print(f"\nMonitor failed: {error}", file=sys.stderr)
        sys.exit(1)
