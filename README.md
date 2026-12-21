# HHK Security Cam

A FastAPI web app for managing ESP32 devices and their captured pictures, with browser-based login and MQTT-style commands (currently stubbed).

## Features

- User registration/login with JWT cookies (bcrypt password hashing)
- Device management: register, toggle on/off, deregister, sync (password rotation)
- Picture upload from a client (multipart form), stored to disk and listed in the UI
- Templates rendered server-side with Jinja2

## Tech Stack

- FastAPI, Uvicorn
- SQLAlchemy (SQLite by default, MSSQL via pyodbc supported)
- Jinja2 templates
- python-jose (JWT), passlib[bcrypt]
- paho-mqtt (installed, but MQTT send helpers are currently placeholders)

## Prerequisites

- Python 3.10+
- pip
- A database: SQLite (default, no setup) or Microsoft SQL Server (needs ODBC Driver 17 for SQL Server)

## Installation

```bash
# clone / enter the project
cd hhk_security_cam

# create and activate a virtual environment
python -m venv venv
venv\Scripts\activate        # Windows
# source venv/bin/activate   # Linux/macOS

# install dependencies
pip install -r requirements.txt
```

## Configuration

Copy the example environment file and edit it:

```bash
cp .env.example .env
```

Edit `.env`:

| Variable | Description | Default |
|---|---|---|
| `SECRET_KEY` | JWT signing secret. **Change this in production.** | `dev-secret-change-me` |
| `DATABASE_URL` | SQLAlchemy database URL | `sqlite:///./hhk_security_cam.db` |
| `ALGORITHM` | JWT algorithm | `HS256` |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | Access token lifetime | `30` |

Example MSSQL URL:

```
mssql+pyodbc://localhost/SecurityCamDB?driver=ODBC+Driver+17+for+SQL+Server&trusted_connection=yes
```

### Database

- **SQLite** (default when no `.env`): the file `hhk_security_cam.db` is created automatically on first run. No extra setup.
- **MSSQL**: create the database and ensure the ODBC Driver 17 for SQL Server is installed, then set `DATABASE_URL` (the shipped `.env.example` uses an MSSQL URL).

**Note:** the app does **not** auto-create tables — there is no `create_all` call anywhere. You must create the `Users`, `ESP32_Devices`, and `Pictures` tables yourself (e.g. via a migration tool or a one-off script using `Base.metadata.create_all(engine)`) before starting the app.

## Running Locally

```bash
uvicorn app.main:app --reload
```

Open http://127.0.0.1:8000. API docs are at http://127.0.0.1:8000/docs.

To access from other machines on your network:

```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

## Uploading Pictures

`POST /picture/upload` accepts `multipart/form-data` with `file`, `macaddr`, and `password` (the device's current password is required and verified). Pictures are written to `app/api/static/pictures/` and served at `/pictures/<filename>`.

Example:

```bash
curl -X POST http://localhost:8000/picture/upload \
  -F "file=@photo.jpg" \
  -F "macaddr=AA:BB:CC:DD:EE:FF" \
  -F "password=<device password>"
```

## Production Deployment

1. **Install in a virtualenv** on the server (same steps as above), or use a packaged environment.

2. **Hardening**:
   - Set a strong `SECRET_KEY` in the server environment (not the dev default).
   - Use a persistent database (MSSQL recommended for production).
   - Keep `.env` out of version control and web roots; prefer OS/env vars or a secrets manager.

3. **Run with a production ASGI server** (e.g. Gunicorn with Uvicorn workers):

   ```bash
   gunicorn app.main:app -w 4 -k uvicorn.workers.UvicornWorker -b 0.0.0.0:8000
   ```

   Install Gunicorn first (`pip install gunicorn`).

4. **Reverse proxy** (e.g. Nginx) in front of the app for HTTPS and static handling. Terminate TLS, then proxy to the ASGI server. Ensure `/pictures` static requests are served correctly (or let the proxy/static config handle them).

5. **Run as a service** (systemd example):

   ```ini
   [Unit]
   Description=HHK Security Cam
   After=network.target

   [Service]
   User=www-data
   WorkingDirectory=/path/to/hhk_security_cam
   EnvironmentFile=/path/to/hhk_security_cam/.env
   ExecStart=/path/to/venv/bin/gunicorn app.main:app -w 4 -k uvicorn.workers.UvicornWorker -b 127.0.0.1:8000
   Restart=always

   [Install]
   WantedBy=multi-user.target
   ```

6. **Firewall** only expose 443 (HTTPS) via the reverse proxy; keep the ASGI port bound to localhost.

7. **Pictures directory**: ensure the service user has write access to the upload directory, and that the mount path in `app/main.py` matches the actual upload directory.

## MQTT

`paho-mqtt` is a dependency, but the MQTT publish helpers in `app/api/routes/device.py` (`send_mqtt_toggle`, `send_mqtt_password`) are currently placeholders (`pass`). Implement actual publishing (connect to a broker, publish to `device/{macaddr}/toggle` or `device/{macaddr}/password`) before relying on device control commands.

## API Endpoints (high level)

- `GET /` — home (login/register links or dashboard)
- `GET/POST /register`, `GET/POST /login`, `GET /logout` — auth
- `GET /device` — list devices
- `GET/POST /device/register` — register device
- `POST /device/deregister`, `/device/toggle`, `/device/on_all`, `/device/off_all`
- `POST /device/sync/{macaddr}`, `/device/sync/all`, `/device/sync-confirm`
- `GET /picture`, `GET /picture/detail/{pictureName}`
- `POST /picture/upload`

## Known Notes

- The `/device/sync` and `/device/sync-confirm` endpoints have not been fully tested (see inline comments in the code).
- JWT auth is cookie-based (`access_token` with `Bearer` prefix) and stored in an HttpOnly cookie on login.
- Pictures are stored on local disk, not in the database; only metadata (`pictureName`, `deviceID`, `time`) is persisted.
