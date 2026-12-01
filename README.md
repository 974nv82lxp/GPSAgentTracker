# GPSAgentTracker

**GPSAgentTracker** is a Python-based GPS tracking and agent management platform built with FastAPI, SQLAlchemy, and SQLite.

The application provides GPS location collection, agent management, company authentication, location history, and a browser-based tracking dashboard. It also supports offline GPS data queuing and synchronization when network connectivity returns.

## Features

### GPS Tracking
- Receive GPS coordinates from registered tracking agents.
- Record latitude, longitude, accuracy, speed, and heading.
- Store GPS timestamps and location history.
- Validate incoming GPS submissions.
- Prevent duplicate location records using unique request IDs.
- Track agent activity and last-seen information.

### Agent Management
- Register and manage tracking agents.
- Assign agents to companies.
- Authenticate devices using individual bearer tokens.
- Store hashed device credentials.
- View agent information and tracking history.
- Retrieve agent-specific location records.

### Company Accounts
- Company registration.
- Company login and logout.
- Secure session-based authentication.
- Company-specific agent ownership.
- Owner and administrator role permissions.
- Company account status validation.
- Protected company management endpoints.

### Company Agent Management
- Register agents under a company account.
- List company-owned agents.
- Retrieve individual agent details.
- View historical agent locations.
- Filter location history by date and time.
- Send messages to company agents.
- Retrieve agent message records.

### Web Dashboard
- Browser-based tracking interface.
- Display GPS locations on a map.
- View registered agents.
- Monitor agent activity.
- Review historical location records.
- Navigate and filter location history.

### Offline Synchronization
- Store pending GPS readings in browser IndexedDB.
- Retry queued submissions when connectivity returns.
- Preserve pending readings during temporary network failures.
- Prevent duplicate submissions when requests are retried.
- Limit offline queue growth.

### Security
- Administrator authentication.
- Company session authentication.
- Individual device bearer tokens.
- PBKDF2-SHA256 password hashing for company accounts.
- SHA-256 hashing of stored session and device tokens.
- Role-based company permissions.
- Same-origin protection for company write operations.
- Request validation and timestamp checks.
- SQLite foreign-key support.

## Technology Stack

| Component | Technology |
|---|---|
| Backend | Python |
| API framework | FastAPI |
| Database | SQLite |
| ORM | SQLAlchemy |
| Frontend | HTML, CSS, JavaScript |
| Offline storage | IndexedDB |
| API documentation | OpenAPI / Swagger |
| ASGI server | Uvicorn |
| Testing | pytest |

## Project Structure

```text
GPSAgentTracker/
├── app/
│   ├── database.py
│   ├── main.py
│   ├── models.py
│   ├── schemas.py
│   ├── routers/
│   │   ├── agents.py
│   │   ├── auth.py
│   │   ├── company_auth.py
│   │   └── company_agents.py
│   └── static/
├── tests/
├── scripts/
├── data/
├── backups/
├── requirements.txt
├── requirements-dev.txt
├── pytest.ini
├── run.py
├── .env
├── .gitignore
└── README.md
```

## Requirements

- Windows, Linux, or macOS
- Python 3.11 or newer
- pip
- Modern web browser
- GPS-enabled device for real-world tracking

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

Activate:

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

### 4. Start the application

```powershell
python run.py
```

Keep the terminal open while the application is running.

## Access the Application

Dashboard:

http://127.0.0.1:8000/

Device interface:

http://127.0.0.1:8000/device

Interactive API documentation:

http://127.0.0.1:8000/docs

Health endpoint:

http://127.0.0.1:8000/api/health

## Company Authentication

Company authentication is available through:

| Method | Endpoint | Description |
|---|---|---|
| POST | `/api/company-auth/register` | Register a company and owner |
| POST | `/api/company-auth/login` | Authenticate a company user |
| POST | `/api/company-auth/logout` | End the current session |
| GET | `/api/company-auth/me` | Retrieve the current company account |

Company accounts use secure session cookies. Sessions expire after eight hours.

New company registrations create an owner account. Company agent management supports owner and administrator permissions.

## Company Agent API

Base endpoint:

```text
/api/company/agents
```

| Method | Endpoint | Description |
|---|---|---|
| POST | `/api/company/agents` | Register a company agent |
| GET | `/api/company/agents` | List company agents |
| GET | `/api/company/agents/{agent_code}` | Retrieve agent details |
| GET | `/api/company/agents/{agent_code}/locations` | Retrieve location history |
| POST | `/api/company/agents/{agent_code}/messages` | Send an agent message |
| GET | `/api/company/agents/{agent_code}/messages` | Retrieve agent messages |

Company users can only access agents belonging to their company.

## GPS Location API

Tracking devices submit GPS updates through:

```http
POST /api/agents/{agent_code}/locations
```

Authentication:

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

The unique `client_request_id` prevents duplicate location records when devices retry submissions.

Device tokens must be kept confidential.

For complete request and response schemas, use the interactive API documentation at `/docs`.

## Database

GPSAgentTracker uses SQLite for persistent application data.

Default database location:

```text
data/gps_agent_tracker.db
```

The database uses:
- SQLite WAL mode.
- Foreign-key support.
- Persistent agent and company records.
- Location history.
- Company authentication sessions.
- Agent message records.

Back up the database before performing manual maintenance. Never delete database files while the application is running.

## Running Tests

Run the complete test suite:

```powershell
python -m pytest -q
```

Tests cover:
- GPS API functionality.
- Authentication.
- Agent management.
- Company authentication.
- Company agent management.
- Location history.
- Input validation.
- Security and authorization.

## Security Recommendations

Before deploying to a public server:

- Use HTTPS.
- Configure strong administrator credentials.
- Keep company passwords and device tokens private.
- Protect environment configuration files.
- Never commit database files or secrets to GitHub.
- Restrict access to database backups.
- Keep dependencies updated.
- Test authentication and authorization before production deployment.
- Ensure GPS tracking is performed with appropriate authorization and transparency.

## Development Status

GPSAgentTracker is under active development.

The project is evolving into a company-oriented GPS tracking and agent management platform, with support for company accounts, agent ownership, location monitoring, offline synchronization, and historical GPS reporting.

Features and interfaces may change as development continues.

## License

No open-source license has been specified yet. All rights reserved unless a license is added to this repository.

---

**GPSAgentTracker**

Python | FastAPI | SQLite | SQLAlchemy | JavaScript
