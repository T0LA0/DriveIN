<div align="center">

<img src="assets/banner.svg" alt="DriveIN: smart parking management" width="100%">

<br>

[![Python](https://img.shields.io/badge/Python_3.14-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![Streamlit](https://img.shields.io/badge/Streamlit-FF4B4B?style=for-the-badge&logo=streamlit&logoColor=white)](https://streamlit.io/)
[![SQL](https://img.shields.io/badge/SQL-003B57?style=for-the-badge&logo=sqlite&logoColor=white)](https://www.sqlite.org/)
[![Pydantic](https://img.shields.io/badge/Pydantic-E92063?style=for-the-badge&logo=pydantic&logoColor=white)](https://docs.pydantic.dev/)
[![pytest](https://img.shields.io/badge/pytest-0A9EDC?style=for-the-badge&logo=pytest&logoColor=white)](https://pytest.org/)
[![uv](https://img.shields.io/badge/uv-DE5FE9?style=for-the-badge&logo=uv&logoColor=white)](https://docs.astral.sh/uv/)
[![Git](https://img.shields.io/badge/Git-F03C2E?style=for-the-badge&logo=git&logoColor=white)](https://git-scm.com/)
[![GitHub](https://img.shields.io/badge/GitHub-181717?style=for-the-badge&logo=github&logoColor=white)](https://github.com/)

</div>

---

## About

**DriveIN** is a smart parking management system. Drivers see which spots are free in real time, admins design the lot by creating their own sections, and everyone signs in with their own account.

The whole project is written in **Python** and **SQL**, with **Streamlit** as the frontend.

## Features

- **Live spot tracking**: every spot is free or occupied, and shows how long it has been occupied (`occupied_since`).
- **Admin-defined sections**: admins create sections (Zone A, VIP, EV...) and add spots with auto-numbered labels (`A-1`, `A-2`...). Sections and spots can be closed without losing history.
- **User accounts**: register and log in with a name and password (SHA-256 hashed, kept in a separate table from the user).
- **Admin requests**: a user can request admin rights, and an existing admin approves or denies it. The last admin can never be removed.
- **First-run setup**: on first startup the app walks you through creating the first admin.

## Tech stack

| | Technology | Used for |
|---|---|---|
| <img src="https://cdn.simpleicons.org/python/3776AB" width="22"> | **Python 3.14** | All application and business logic |
| <img src="https://cdn.simpleicons.org/streamlit/FF4B4B" width="22"> | **Streamlit** | Frontend: login, dashboard, layout editor, settings |
| <img src="https://cdn.simpleicons.org/sqlite/003B57" width="22"> | **SQL** | Persistent storage behind a `StorageInterface` |
| <img src="https://cdn.simpleicons.org/pydantic/E92063" width="22"> | **Pydantic** | Validated, read-only data models |
| <img src="https://cdn.simpleicons.org/pytest/0A9EDC" width="22"> | **pytest** | Unit tests for models, storage and users |
| <img src="https://cdn.simpleicons.org/uv/DE5FE9" width="22"> | **uv** | Dependency and environment management |

## How the app flows

```mermaid
flowchart LR
    L[Login] -->|first startup| S[Setup]
    L -->|not first startup| D[Dashboard]
    S --> D
    D --> E[Edit Layout]
    D --> T[Settings]
```

## Database

```mermaid
erDiagram
    USERS ||--|| CREDENTIALS : "has one"
    USERS ||--o{ ADMIN_REQUESTS : "files"
    USERS ||--o{ ADMIN_REQUESTS : "decides"
    SECTIONS ||--o{ SPOTS : "contains"

    USERS {
        string id PK "8-char hex"
        string name "1-30 chars"
        string lvl "admin | user"
        bool active
        datetime created_at
        datetime last_login "nullable"
    }
    CREDENTIALS {
        string id PK "same as users.id"
        string hashed_pass "SHA-256, 64 hex chars"
    }
    ADMIN_REQUESTS {
        string id PK
        string user_id FK
        string status "pending | approved | denied"
        string decided_by FK "nullable"
        datetime created_at
        datetime decided_at "nullable"
    }
    SECTIONS {
        string id PK
        string name
        string prefix "spot label prefix, e.g. A-"
        bool active
        datetime created_at
    }
    SPOTS {
        string id PK
        string section_id FK
        string label "unique inside its section"
        bool active
        datetime occupied_since "NULL = free"
    }
```

A spot is **free** when `occupied_since` is `NULL`. Passwords live in their own `credentials` table, so a `User` object can never carry a hash by accident.

## Project structure

```
DriveIN/
├── src/
│   ├── main.py                  # Streamlit entry point
│   ├── models.py                # Pydantic models: User, Credential, AdminRequest, Section, Spot
│   ├── storage.py               # StorageInterface (add / get / find / update / delete / transaction)
│   ├── services/
│   │   ├── db.py                # Database connection helper
│   │   ├── users.py             # Accounts, login, admin actions and requests
│   │   └── parking.py           # Sections and spots
│   ├── streamlit_assets/
│   │   ├── views/               # login, home and other Streamlit pages
│   │   └── static/              # images
│   └── .streamlit/config.toml   # Streamlit settings
├── tests/                       # pytest suite and its in-memory storage
├── proj_vault/                  # Design notes and diagrams
├── pyproject.toml
└── README.md
```

The UI never talks to the database directly. Views call the services, the services call `StorageInterface`, and the SQL lives behind it, so the storage backend can change without touching the app logic.

## Getting started

**Requirements:** Python 3.14 and [uv](https://docs.astral.sh/uv/).

```bash
# 1. Clone
git clone https://github.com/<your-username>/DriveIN.git
cd DriveIN

# 2. Install dependencies
uv sync

# 3. Run the app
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

## Roadmap

- [x] Data models and storage interface
- [x] User accounts, admin rights and admin requests
- [x] Sections and spots service
- [x] Streamlit login and first-run setup
- [ ] Live dashboard
- [ ] Layout editor for admins
- [ ] Settings page

## Team

- **Omar Adel**: backend and frontend engineer
- **Zakaria hosam**: Database engineer

## License

Distributed under the MIT License. See [LICENSE](LICENSE) for details.

![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)

---
<div align="center">

</div>
