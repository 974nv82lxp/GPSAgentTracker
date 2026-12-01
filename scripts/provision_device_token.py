import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))
import hashlib
import secrets

from app.database import SessionLocal
from app.models import Agent


def main():
    print("\n===== GPS DEVICE TOKEN PROVISIONING =====")
    print("Available agents: AGENT001, AGENT002, AGENT003")

    agent_code = input("\nEnter the agent code: ").strip()

    if not agent_code:
        print("ERROR: Agent code cannot be empty.")
        return

    db = SessionLocal()

    try:
        agent = (
            db.query(Agent)
            .filter(Agent.agent_code == agent_code)
            .first()
        )

        if agent is None:
            print("ERROR: Agent not found.")
            return

        if agent.device_token_hash:
            print("ERROR: This agent already has a device token.")
            print("No changes were made.")
            return

        device_token = secrets.token_urlsafe(32)
        token_hash = hashlib.sha256(
            device_token.encode("utf-8")
        ).hexdigest()

        agent.device_token_hash = token_hash
        db.commit()

        print("\nTOKEN PROVISIONED SUCCESSFULLY")
        print(f"Agent: {agent.agent_code}")
        print(f"Name: {agent.name}")
        print("\nDEVICE TOKEN — COPY AND SAVE IT NOW:")
        print(device_token)
        print("\nIMPORTANT:")
        print("- The database stores only the token hash.")
        print("- This original token will not be displayed again.")
        print("- Do not share the token with anyone.")

    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    main()
