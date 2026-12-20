<div align="center">

<img src="assets/banner.svg" alt="DriveIN: smart parking management" width="100%">

<br>

[![Python](https://img.shields.io/badge/Python_3.14-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![Streamlit](https://img.shields.io/badge/Streamlit-FF4B4B?style=for-the-badge&logo=streamlit&logoColor=white)](https://streamlit.io/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-4169E1?style=for-the-badge&logo=postgresql&logoColor=white)](https://www.postgresql.org/)
[![Supabase](https://img.shields.io/badge/Supabase-3ECF8E?style=for-the-badge&logo=supabase&logoColor=white)](https://supabase.com/)
[![Pydantic](https://img.shields.io/badge/Pydantic-E92063?style=for-the-badge&logo=pydantic&logoColor=white)](https://docs.pydantic.dev/)
[![pytest](https://img.shields.io/badge/pytest-0A9EDC?style=for-the-badge&logo=pytest&logoColor=white)](https://pytest.org/)
[![uv](https://img.shields.io/badge/uv-DE5FE9?style=for-the-badge&logo=uv&logoColor=white)](https://docs.astral.sh/uv/)
[![Git](https://img.shields.io/badge/Git-F03C2E?style=for-the-badge&logo=git&logoColor=white)](https://git-scm.com/)
[![GitHub](https://img.shields.io/badge/GitHub-181717?style=for-the-badge&logo=github&logoColor=white)](https://github.com/)

</div>

---

## About

**DriveIN** is a smart parking management system. Drivers see which spots are free in real time, admins design the lot by creating their own sections, and everyone signs in with their own account.

The whole project is written in **Python** and **PostgreSQL** (hosted on **Supabase**), with **Streamlit** as the frontend.

## Features

- **Live spot tracking**: every spot is free or occupied, tracks who parked there (`occupied_by`), and shows how long it has been occupied (`occupied_since`). Atomic conditional updates prevent double-booking.
- **Admin-defined sections**: admins create and edit sections (Zone A, VIP, EV...) with auto-numbered spot labels (`A-1`, `A-2`...). Sections and spots can be closed or resized without losing history, and occupied spots are protected from closure or deletion.
- **User accounts & persistent sessions**: register and log in with a case-insensitive name and password (SHA-256 hashed in a separate `credentials` table). Browser sessions stay signed in for 7 days via hashed tokens in the `sessions` table.
- **Admin requests & Settings page**: users can request admin rights and manage their passwords; admins can approve/deny requests, manage users, and edit lot sections from the Settings page. The last active admin can never be removed.
- **First-run setup**: the very first account registered automatically becomes an admin.

## Tech stack

| | Technology | Used for |
|---|---|---|
| <img src="https://cdn.simpleicons.org/python/3776AB" width="22"> | **Python 3.14** | All application and business logic |
| <img src="https://cdn.simpleicons.org/streamlit/FF4B4B" width="22"> | **Streamlit** | Frontend: login, dashboard, and settings |
| <img src="https://cdn.simpleicons.org/postgresql/4169E1" width="22"> | **PostgreSQL (`psycopg`)** | Persistent ACID storage behind `StorageInterface` (`CITEXT`, `TIMESTAMPTZ`, savepoints) |
| <img src="https://cdn.simpleicons.org/supabase/3ECF8E" width="22"> | **Supabase** | Cloud-hosted PostgreSQL database (Session Pooler + RLS) |
| <img src="https://cdn.simpleicons.org/pydantic/E92063" width="22"> | **Pydantic** | Validated, read-only (`FrozenModel`) data models |
| <img src="https://cdn.simpleicons.org/pytest/0A9EDC" width="22"> | **pytest** | Unit, UI, and dual-backend contract tests (`FakeStorage` + `SqlStorage`) |
| <img src="https://cdn.simpleicons.org/uv/DE5FE9" width="22"> | **uv** | Dependency and environment management |

## How the app flows

```mermaid
flowchart LR
    L[Login / Sign Up] --> D[Dashboard]
    D <--> T[Settings]
```

## Database

```mermaid
erDiagram
    USERS ||--|| CREDENTIALS : "has one"
    USERS ||--o{ SESSIONS : "holds"
    USERS ||--o{ ADMIN_REQUESTS : "files"
    USERS ||--o{ ADMIN_REQUESTS : "decides"
    SECTIONS ||--o{ SPOTS : "contains"

    USERS {
        char8 id PK "8-char hex"
        citext name UK "1-30 chars, case-insensitive"
        varchar lvl "admin | user"
        bool active
        timestamptz created_at
        timestamptz last_login "nullable"
    }
    CREDENTIALS {
        char8 id PK "FK -> users.id (ON DELETE CASCADE)"
        char64 hashed_pass "SHA-256, 64 hex chars"
    }
    SESSIONS {
        char64 id PK "SHA-256 of session token"
        char8 user_id FK
        timestamptz expires_at "7-day expiry"
    }
    ADMIN_REQUESTS {
        char8 id PK
        char8 user_id FK
        varchar status "pending | approved | denied"
        char8 decided_by FK "nullable"
        timestamptz created_at
        timestamptz decided_at "nullable"
    }
    SECTIONS {
        char8 id PK
        citext name UK "1-30 chars, case-insensitive"
        varchar prefix "spot label prefix, e.g. A-"
        bool active
        timestamptz created_at
    }
    SPOTS {
        char8 id PK
        char8 section_id FK
        varchar label "unique inside its section"
        bool active
        timestamptz occupied_since "NULL = free"
        char8 occupied_by "nullable"
    }
```

A spot is **free** when `occupied_since` is `NULL`. Passwords live in their own `credentials` table (with `ON DELETE CASCADE`), and browser session tokens are stored hashed in `sessions`, so a `User` object can never carry a password hash or raw token.

## Project structure

```
DriveIN/
├── Sql/
│   └── Tables_Sql_Setup.sql     # PostgreSQL schema (citext + 6 tables)
├── src/
│   ├── main.py                  # Streamlit entry point & SqlStorage wiring
│   ├── models.py                # Pydantic models: User, Credential, AdminRequest, Session, Section, Spot
│   ├── storage.py               # StorageInterface protocol, TABLES registry & StorageUnavailable
│   ├── state.py                 # Typed session_state wrapper, attempt() & restore_login()
│   ├── services/
│   │   ├── db.py                # Supabase PostgreSQL connection helper (5s timeout, dict_row)
│   │   ├── sql_storage.py       # PostgreSQL implementation of StorageInterface (psycopg v3)
│   │   ├── users.py             # Accounts, login, sessions, admin actions and requests
│   │   └── parking.py           # Sections, spots, and atomic occupancy management
│   ├── streamlit_assets/
│   │   ├── views/               # login.py, home.py, settings.py
│   │   └── static/              # style.css, github.html
│   └── .streamlit/config.toml   # Streamlit settings
├── tests/
│   ├── fake_storage.py          # In-memory StorageInterface for fast offline tests
│   ├── conftest.py              # Dual-backend fixture (FakeStorage + TEST_DATABASE_URL guard)
│   └── test_*.py                # Tests for models, storage contract, users, parking & login UI
├── proj_vault/                  # Design notes and diagrams
├── pyproject.toml
└── README.md
```

The UI never talks to the database directly. Views call the services, the services call `StorageInterface`, and the PostgreSQL queries live behind it in `SqlStorage`, so the storage backend can be swapped without touching any app logic.

## Getting started

**Requirements:** Python 3.14, [uv](https://docs.astral.sh/uv/), and a PostgreSQL / [Supabase](https://supabase.com/) database.

```bash
# 1. Clone
git clone https://github.com/<your-username>/DriveIN.git
cd DriveIN

# 2. Install dependencies
uv sync

# 3. Set up the database
# Run Sql/Tables_Sql_Setup.sql in your Supabase SQL Editor (or Postgres instance),
# then create a .env file in the project root:
#   DATABASE_URL=postgresql://postgres.<project-ref>:<password>@<pooler-host>:5432/postgres

# 4. Run the app
uv run streamlit run src/main.py
```

Streamlit opens the app at `http://localhost:8501`.

### Run in production

Set this environment variable on the server so visitors see a generic error message instead of a traceback. The full traceback still goes to the server console.

```bash
STREAMLIT_CLIENT_SHOW_ERROR_DETAILS=none
```

### Run the tests

```bash
uv run pytest
```

By default, tests run against `FakeStorage` (in-memory) and skip live SQL tests unless `TEST_DATABASE_URL` is set to a **separate** test database (`conftest.py` refuses to run if `TEST_DATABASE_URL == DATABASE_URL` so your real database can never be wiped).

## Roadmap

- [x] Data models and storage interface
- [x] PostgreSQL (Supabase) storage backend (`SqlStorage`)
- [x] User accounts, sessions, admin rights and admin requests
- [x] Sections and spots service
- [x] Streamlit login and first-run setup
- [x] Live dashboard
- [x] Settings page & layout editor for admins

## Team

- **Omar Adel**: backend and frontend engineer
- **Zakaria Hosam**: Database engineer

## License

Distributed under the MIT License. See [LICENSE](LICENSE) for details.

![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)

---
<div align="center">

</div>
