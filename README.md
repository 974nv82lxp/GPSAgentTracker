# GPSAgentTracker

**GPSAgentTracker** is a GPS tracking application built with Python, FastAPI, and SQLite. It provides a web-based dashboard for managing tracking agents, receiving GPS location updates, and viewing location history.

The application is designed to support reliable GPS data collection, including offline operation and automatic synchronization when connectivity returns.

## Features

### GPS Tracking
- Receive GPS coordinates from registered tracking agents.
- Record latitude, longitude, accuracy, speed, and heading.
- Store GPS timestamps and location history.
- Validate incoming location updates.
- Prevent duplicate submissions using request IDs.

### Agent Management
- Register and manage tracking agents.
- Authenticate GPS submissions using individual device tokens.
- Protect agent registration with administrator authentication.
- Associate location records with their respective agents.

### Web Dashboard
- Browser-based tracking dashboard.
- View registered agents and their tracking information.
- Display GPS locations on a map.
- Review historical location records.
- Filter and navigate location history.

### Offline Support
- Store pending GPS readings in the browser using IndexedDB.
- Automatically retry queued updates when connectivity returns.
- Preserve queued readings when temporary network errors occur.
- Avoid silently deleting rejected GPS submissions.
- Limit the offline queue to prevent unlimited local storage growth.

### Security
- Administrator authentication with session-based access.
- Individual bearer tokens for tracking agents.
- SHA-256 token hashing for stored device credentials.
- Request validation and timestamp checks.
- Protection against duplicate GPS submissions.
- SQLite database with foreign-key support.

## Technology Stack

| Component | Technology |
|---|---|
| Backend | Python |
| API framework | FastAPI |
| Database | SQLite |
| ORM | SQLAlchemy |
| Frontend | HTML, CSS, JavaScript |
| Offline storage | IndexedDB |
| Testing | pytest |
| Server | Uvicorn |

## Project Structure

```text
GPSAgentTracker/
│
├── app/
│   ├── __init__.py
│   ├── database.py
│   ├── main.py
│   ├── models.py
│   ├── schemas.py
│   │
│   ├── routers/
│   │   ├── __init__.py
│   │   ├── agents.py
│   │   └── auth.py
│   │
│   └── static/
│       ├── device.html
│       ├── index.html
│       └── favicon.svg
│
├── backups/
├── data/
├── scripts/
│   └── provision_device_token.py
│
├── tests/
│   ├── conftest.py
│   └── test_api.py
│
├── .env
├── .gitignore
├── pytest.ini
├── requirements.txt
├── requirements-dev.txt
├── run.py
└── README.md
```

## Requirements

- Windows, Linux, or macOS
- Python 3.11 or newer
- pip
- A modern web browser
- GPS-enabled device for real-world location tracking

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
python -m pip install -r requirements.txt
```

For development and testing:

```bash
python -m pip install -r requirements-dev.txt
```

## Running the Application

Start the application from the project directory:

```bash
python run.py
```

Keep the terminal open while the server is running.

Open the dashboard in your browser:

```text
http://127.0.0.1:8000/
```

Open the interactive API documentation:

```text
http://127.0.0.1:8000/docs
```

If your server uses a different port, use the address configured by the application.

## Tracking Agent Setup

GPSAgentTracker uses individual authentication tokens for registered tracking agents.

The general setup process is:

1. Start the GPSAgentTracker server.
2. Authenticate as an administrator.
3. Register a tracking agent.
4. Provision its individual device token using the provisioning workflow.
5. Configure the tracking device with its agent code and token.
6. Allow the device to submit GPS location updates.

Device tokens should be treated as confidential credentials. Never publish them in source code, screenshots, GitHub repositories, or public documentation.

## GPS Location API

Tracking agents submit location updates through the agent-specific endpoint:

```http
POST /api/agents/{agent_code}/locations
```

Authentication:

```http
Authorization: Bearer YOUR_DEVICE_TOKEN
```

Example request body:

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

The `client_request_id` is a unique request identifier used to prevent duplicate location records when a device retries an upload.

See the interactive API documentation at `/docs` for the available endpoints and request schemas.

## Running Tests

Run the test suite:

```powershell
python -m pytest -q
```

The project includes tests covering API behavior, authentication, agent management, and GPS location submissions.

## Database

GPSAgentTracker uses SQLite for persistent application data.

The local database is stored under:

```text
data/gps_agent_tracker.db
```

The database uses SQLite WAL mode and foreign-key support.

**Important:** Back up the database before making manual changes or performing database maintenance. Never delete the database files while the application is running.

## Security Recommendations

Before deploying GPSAgentTracker to a public server:

- Use HTTPS.
- Configure strong administrator credentials.
- Keep device tokens private.
- Protect the `.env` file.
- Never commit database files or secrets to Git.
- Restrict access to the server and database backups.
- Keep Python dependencies updated.
- Test authentication and authorization before production deployment.

GPS tracking data can be sensitive. Ensure that tracking is performed with appropriate authorization and that users are informed about how their location data is collected and stored.

## Development Status

GPSAgentTracker is under active development.

The project focuses on reliable GPS collection, agent authentication, location history, offline synchronization, and a browser-based management dashboard.

Features and interfaces may change as development continues.

## License

No open-source license has been specified yet. All rights reserved unless a license is added to this repository.

---

**GPSAgentTracker**  
Python • FastAPI • SQLite • JavaScript
