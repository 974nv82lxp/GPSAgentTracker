# GPSAgentTracker

**A company-oriented GPS tracking and agent management platform built with Python, FastAPI, SQLite, and JavaScript.**

GPSAgentTracker is a web application for collecting GPS data from registered tracking agents, monitoring their positions on an interactive dashboard, managing company-owned agents, and reviewing location history.

The project combines a Python API backend with a browser-based interface. It includes company accounts, device authentication, agent messaging, offline GPS synchronization, and a map-based monitoring experience.

Repository: https://github.com/974nv82lxp/GPSAgentTracker

---

## Project Overview

GPSAgentTracker is designed around three main components:

1. **Tracking devices and agents** submit GPS readings to the backend.
2. **The backend API** validates requests and stores tracking and account data in SQLite.
3. **The web dashboard** allows authorized users to manage agents and view their locations and history.

The application also includes a demonstration broadcast terminal that generates fictional agent activity messages in the browser.

## Features

### GPS Tracking

- Receive GPS location updates from registered agents.
- Record latitude and longitude.
- Store accuracy, speed, heading, and recorded timestamps.
- Maintain historical location records.
- Track agent activity and last-seen information.
- Validate incoming location submissions.
- Support unique client request IDs to help prevent duplicate submissions.

### Interactive Tracking Dashboard

- Browser-based monitoring interface.
- Map-based visualization of agent locations.
- Agent markers and location details.
- Agent status and GPS information.
- Historical location review.
- Agent-specific information and messaging interface.

### Agent Management

- Register and manage tracking agents.
- Associate agents with company accounts.
- Authenticate devices using individual bearer tokens.
- Store hashed device credentials.
- Retrieve agent information and location history.
- Send messages to agents and review message records.

### Company Accounts and Authentication

- Company registration.
- Company login and logout.
- Session-based authentication.
- Company-specific agent ownership.
- Owner and administrator permissions.
- Company account status validation.
- Protected company management endpoints.

### Offline GPS Synchronization

The browser-based device interface supports offline GPS queuing.

- Store pending GPS readings using IndexedDB.
- Retry queued submissions when connectivity returns.
- Preserve pending readings during temporary network failures.
- Use request identifiers to help prevent duplicate submissions.
- Limit offline queue growth.

### Simulated Agent Broadcast Terminal

The dashboard includes a floating terminal in the bottom-right corner.

It provides a browser-side demonstration of agent activity:

- Generates randomized Python-style messages.
- Attributes messages to registered agents.
- Displays simulated database references.
- Keeps a limited message history.
- Supports pause, resume, clear, and minimize controls.
- Includes a draggable terminal header.

**Important:** Broadcast messages and database references are simulated demonstration content. They are not real agent transmissions, database connections, or verified infrastructure.

### Simulated Database References

The dashboard can display hypothetical database references in agent map popups and in the broadcast terminal.

These use the reserved `.invalid` domain and are intentionally non-resolving demonstration links.

They do not connect to actual databases or external malicious infrastructure.

### Company Dashboard

The company dashboard is available at `/company` after signing in.

It provides an overview of:
- Registered agents.
- Agents reporting within the last five minutes.
- Inactive agents.
- Configured geofences.
- Received proximity events.

The dashboard also provides access to the company's agent list.

### Geofencing

Company users can create and manage geographic boundaries (geofences).

- Configure a geofence centre and radius in metres.
- Activate, update, and delete geofences.
- Record `ENTER` and `EXIT` events as agents cross geofence boundaries.
- Ignore GPS readings with accuracy worse than 100 metres.
- Use the first accurate location to establish the agent's initial state; it does not itself generate an `ENTER` event.

### Proximity Monitoring

The proximity service detects when agents belonging to the same company move close to one another.

- Default proximity radius: 5 metres.
- Maximum accepted GPS accuracy: 20 metres.
- Maximum GPS reading age: 60 seconds.
- Record `ENTER` and `EXIT` transitions.
- Ignore stale or inaccurate readings rather than generating false `EXIT` events.
- Provide a company-scoped event feed with cursor-based retrieval.

### Security Features

The application includes several security mechanisms, including:

- Administrator authentication.
- Company session authentication.
- Individual device bearer tokens.
- Password hashing for company accounts.
- Hashed storage of session and device tokens.
- Role-based company permissions.
- Company ownership checks.
- Request validation.
- Timestamp validation.
- Same-origin protection for company write operations.
- SQLite foreign-key enforcement.

Security configuration should be reviewed and hardened before public production deployment.

---

## Technology Stack

| Component | Technology |
|---|---|
| Backend language | Python |
| API framework | FastAPI |
| ASGI server | Uvicorn |
| Database | SQLite |
| Database ORM | SQLAlchemy |
| Frontend | HTML, CSS, JavaScript |
| Offline browser storage | IndexedDB |
| API documentation | OpenAPI / Swagger |
| Testing | pytest |
| HTTP testing | HTTPX |

## Project Structure

```text
GPSAgentTracker/
├── app/
│   ├── __init__.py
│   ├── database.py
│   ├── main.py
│   ├── models.py
│   ├── schemas.py
│   ├── routers/
│   │   ├── __init__.py
│   │   ├── agents.py
│   │   ├── auth.py
│   │   ├── company_auth.py
│   │   ├── company_agents.py
│   │   ├── geofences.py
│   │   └── proximity.py
│   ├── services/
│   │   ├── __init__.py
│   │   ├── geofencing.py
│   │   └── proximity.py
│   ├── security.py
│   └── static/
│       ├── agent-broadcast.js
│       ├── company.html
│       ├── dashboard-refresh.css
│       ├── device.html
│       ├── favicon.svg
│       └── index.html
├── scripts/
│   ├── gps_activity_monitor.py
│   ├── GreenCodeWindow.ps1
│   ├── provision_device_token.py
│   ├── simulate_30_agents.py
│   └── simulate_agents.py
├── tests/
│   ├── conftest.py
│   ├── test_api.py
│   ├── test_company_agents.py
│   ├── test_company_auth.py
│   ├── test_geofences.py
│   └── test_proximity.py
├── data/                  # Local database and runtime data
├── logs/                  # Local application logs
├── backups/               # Local backups
├── requirements.txt
├── requirements-dev.txt
├── pytest.ini
├── run.py
├── .gitignore
└── README.md
```

Local runtime directories and sensitive configuration files should not be committed to the repository.

## Requirements

- Python 3.11 or newer recommended.
- pip.
- Windows, Linux, or macOS.
- A modern web browser.
- A GPS-capable device or a suitable GPS data source for real-world tracking.

## Installation

### 1. Clone the repository

```bash
git clone https://github.com/974nv82lxp/GPSAgentTracker.git
cd GPSAgentTracker
```

### 2. Create a virtual environment

Windows PowerShell:

```powershell
python -m venv .venv
```

Activate it:

```powershell
.\.venv\Scripts\Activate.ps1
```

Linux/macOS:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 3. Install dependencies

```bash
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

For development and testing:

```bash
python -m pip install -r requirements-dev.txt
```

### 4. Start the application

```powershell
python run.py
```

The development server starts at:

```text
http://127.0.0.1:8000
```

The current startup script binds to localhost and enables automatic reload for development.

---

## Application URLs

| Interface | URL |
|---|---|
| Main dashboard | http://127.0.0.1:8000/ |
| Company dashboard | http://127.0.0.1:8000/company |
| Device interface | http://127.0.0.1:8000/device |
| Interactive API documentation | http://127.0.0.1:8000/docs |
| API health check | http://127.0.0.1:8000/api/health |
| Alternative API documentation | http://127.0.0.1:8000/redoc |

## API Overview

The application exposes API routes for administrator and company authentication, agent management, GPS submissions, geofence management, and proximity monitoring.

### Company Authentication

Base path:

```text
/api/company-auth
```

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/api/company-auth/register` | Register a company and owner |
| POST | `/api/company-auth/login` | Authenticate a company user |
| POST | `/api/company-auth/logout` | End the current session |
| GET | `/api/company-auth/me` | Retrieve the current account |

### Company Agent Management

Base path:

```text
/api/company/agents
```

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/api/company/agents` | Register a company agent |
| GET | `/api/company/agents` | List company agents |
| GET | `/api/company/agents/{agent_code}` | Retrieve agent details |
| GET | `/api/company/agents/{agent_code}/locations` | Retrieve location history |
| POST | `/api/company/agents/{agent_code}/messages` | Send an agent message |
| GET | `/api/company/agents/{agent_code}/messages` | Retrieve agent messages |
| POST | `/api/company/agents/{agent_code}/rotate-token` | Rotate an agent's device token |

Company users are restricted to agents belonging to their company.

### Geofence Management

Base path:

```text
/api/company/geofences
```

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/api/company/geofences` | Create a geofence |
| GET | `/api/company/geofences` | List company geofences |
| GET | `/api/company/geofences/events` | Retrieve geofence events |
| GET | `/api/company/geofences/{geofence_id}` | Retrieve geofence details |
| PATCH | `/api/company/geofences/{geofence_id}` | Update a geofence |
| DELETE | `/api/company/geofences/{geofence_id}` | Delete a geofence |

Geofence event retrieval supports a `limit` query parameter (1–500, default 100).

### Proximity Monitoring

Base path:

```text
/api/company/proximity
```

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/company/proximity/events` | Retrieve proximity events |
| GET | `/api/company/proximity/events/latest-id` | Retrieve the latest proximity event ID |

The proximity event feed supports `after_id` for cursor-based retrieval and a `limit` query parameter (1–500, default 100).

Both geofence and proximity endpoints require company authentication and return data scoped to the authenticated company.

### GPS Location Submission

Tracking devices submit GPS updates through:

```http
POST /api/agents/{agent_code}/locations
```

Device authentication uses a bearer token:

```http
Authorization: Bearer YOUR_DEVICE_TOKEN
```

Example request:

```json
{
  "latitude": 59.9139,
  "longitude": 10.7522,
  "accuracy": 10,
  "speed": 0,
  "heading": 180,
  "recorded_at": "2026-12-01T12:00:00Z",
  "client_request_id": "550e8400-e29b-41d4-a716-446655440000"
}
```

The example coordinates are illustrative. Use the API documentation for the actual request and response schemas.

For a complete and current endpoint reference, visit:

http://127.0.0.1:8000/docs

## Database

GPSAgentTracker uses SQLite with SQLAlchemy.

The default database file is:

```text
data/gps_agent_tracker.db
```

The database configuration includes:

- SQLite write-ahead logging (WAL).
- Foreign-key enforcement.
- A database busy timeout.
- Persistent agent and company records.
- GPS location history.
- Authentication-related records.
- Agent message records.

The application also performs database migration checks during startup.

Back up the database before performing manual maintenance. Do not remove database files while the application is running.

## Testing

Install development dependencies:

```powershell
python -m pip install -r requirements-dev.txt
```

Run the complete test suite:

```powershell
python -m pytest -q
```

The test suite covers API behavior, authentication, company management, agent operations, GPS functionality, and security-related behavior.

## Development Notes

GPSAgentTracker is an actively developed project.

The current implementation combines GPS tracking, company and agent management, browser-based monitoring, offline synchronization, and simulated dashboard demonstrations.

The simulated broadcast terminal is a frontend demonstration and should not be confused with a production messaging or telemetry transport service.

## Deployment and Security Considerations

The included startup script is configured for local development.

Before exposing the application to a public network:

- Deploy behind a properly configured HTTPS reverse proxy.
- Review authentication and session security.
- Use strong and unique credentials.
- Protect device bearer tokens.
- Keep secrets outside source control.
- Configure production environment settings.
- Restrict database and backup access.
- Review CORS and origin protections.
- Configure appropriate logging and monitoring.
- Back up persistent data regularly.
- Obtain appropriate authorization for GPS tracking and communicate tracking practices transparently.

The application should undergo a production security review before handling sensitive operational or customer data.

## License

No open-source license has currently been specified.

Unless a license is added, the project remains subject to the copyright owner's rights. Do not assume that the code is licensed for unrestricted redistribution or commercial reuse.

---

**GPSAgentTracker**  
Company-oriented GPS tracking and agent management.

Built with Python, FastAPI, SQLite, SQLAlchemy, HTML, CSS, and JavaScript.