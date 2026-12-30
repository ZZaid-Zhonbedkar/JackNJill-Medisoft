# Jack n Jill Medisoft

Jack n Jill Medisoft is a pharmacy operations system for Indian retail pharmacies: point of sale, batch-aware inventory, FEFO dispensing, expiry quarantine, Schedule H1/X registers, GST-safe billing, and audit history.

## Current release status

This repository contains the working application core and an initial browser client. It is suitable for internal staging and controlled pilot deployment. A client production rollout still requires the operational checklist below: configure a unique admin password, enable HTTPS at the reverse proxy, take tested backups, configure the store identity and printer, perform pharmacist acceptance testing, and complete the applicable legal/privacy review.

## Run the Linux desktop application

The primary client is a native PySide6 application. It does not require a browser, Node.js, or an internet connection for daily pharmacy operations.

```sh
venv/bin/python desktop_app/main.py
```

The desktop client uses the same local SQLite schema, supports keyboard-wedge USB barcode/QR scanners, and keeps billing/inventory data on the workstation. Scanner input is accepted through the focused scan field; most handheld devices work without a special driver because they emulate a keyboard.

## Run locally

Requirements: Node.js 18+, Python 3.11+ for the optional AI service, and the `sqlite3` command-line tool.

```sh
MEDISOFT_ADMIN_PASSWORD='use-a-unique-secret' node node-app/server.js
```

Open `http://127.0.0.1:3000`. The default username is `admin`; always set `MEDISOFT_ADMIN_PASSWORD` before the first start. The SQLite database is created at `node-app/data/medisoft.sqlite` and is intentionally ignored by git.

The AI service is an opt-in boundary and does not infer clinical data when no provider is configured:

```sh
python3 -m venv .venv
. .venv/bin/activate
pip install -r python-ai/requirements.txt
uvicorn python-ai.main:app --host 127.0.0.1 --port 8000 --workers 1
```

## Important safety boundary

Medisoft supports dispensing workflow and recordkeeping; it is not a diagnostic system and must not replace a pharmacist's professional judgment. Do not enable cloud OCR or clinical AI without a written data-processing decision, consent/notice assessment, retention policy, and provider agreement.

## Core API

- `POST /api/auth/login`, `GET /api/auth/me`
- `GET /api/dashboard`, `GET /api/inventory?q=...`
- `POST /api/checkout`
- `GET /api/registers/schedule-h1.csv`
- `GET /api/bills`

See [SECURITY.md](SECURITY.md), [GOVERNANCE.md](GOVERNANCE.md), and [RELEASE-MANIFEST.txt](RELEASE-MANIFEST.txt) before a customer deployment.
