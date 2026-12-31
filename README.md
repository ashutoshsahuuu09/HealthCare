# HealthCare — Diabetic Retinopathy & ECG Arrhythmia Screening

> ## ⚠️ Screening aid, not a medical diagnosis
> Every result produced by this system — retinopathy grade, ECG beat classification,
> Grad-CAM heatmaps and generated PDF reports — is **decision support for trained
> health workers**. It must be reviewed by a qualified professional before any
> clinical action is taken. This application is a final-year engineering project
> and is **not** a certified medical device.

[![Python](https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![React](https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=black)](https://react.dev/)
[![TypeScript](https://img.shields.io/badge/TypeScript-5-3178C6?logo=typescript&logoColor=white)]
[![PyTorch](https://img.shields.io/badge/PyTorch-2.4-EE4C2C?logo=pytorch&logoColor=white)](https://pytorch.org/)
[![MongoDB](https://img.shields.io/badge/MongoDB-7.0-47A248?logo=mongodb&logoColor=white)](https://www.mongodb.com/)
[![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)](https://www.docker.com/)
[![Tests](https://img.shields.io/badge/tests-125%20passed-brightgreen)](#testing)
[![Frontend](https://img.shields.io/badge/frontend-30%20passed-brightgreen)](#testing)

A web application with two screening modules:

| Module | Input | Output |
|---|---|---|
| **Diabetic retinopathy** | Retinal fundus image (PNG/JPEG/WEBP/TIFF, ≤ 5 MB) | Grade **0–4**, confidence, per-grade probabilities, **Grad-CAM heatmap** |
| **ECG arrhythmia** | Signal file (CSV/TSV/TXT/NPY/NPZ, ≤ 20 MB) | Beat classes **N / S / V / F / Q**, per-class counts, **flagged beats marked on an interactive chart** |

Supporting features: JWT login with `admin` / `health_worker` roles, patient records
and screening history, dashboard with screening counts and flagged cases, downloadable
PDF report, full audit trail, and strict file validation.

---

## Table of contents

1. [Architecture](#architecture)
2. [Data model](#data-model)
3. [Workflows](#workflows)
4. [Tech stack](#tech-stack)
5. [Project structure](#project-structure)
6. [Getting started](#getting-started)
7. [Environment variables](#environment-variables)
8. [API](#api)
9. [Datasets](#datasets)
10. [Security & compliance](#security--compliance)
11. [Testing](#testing)
12. [Roadmap](#roadmap)

---

## Architecture

```mermaid
flowchart LR
    subgraph CLIENT["Frontend — React + TypeScript"]
        UI["Web UI<br/>Dashboard · Patients<br/>New screening · Result view"]
    end

    subgraph SERVER["Backend — FastAPI (Python)"]
        AUTH["JWT auth<br/>admin · health_worker"]
        ROUTES["REST API<br/>/api/v1"]
        SVC["Services<br/>audit · validation<br/>PDF report"]
    end

    subgraph ML["PyTorch inference"]
        DRM["EfficientNet-B4<br/>DR grade 0-4<br/>+ Grad-CAM"]
        ECM["1-D CNN<br/>beat classifier<br/>N S V F Q"]
        SEG["Pan-Tompkins<br/>R-peak segmentation"]
    end

    subgraph DATA["MongoDB 7"]
        COLL[("Collections<br/>users · patients<br/>screenings · audit_logs")]
        GFS[("GridFS buckets<br/>image_files<br/>ecg_files · report_files")]
    end

    UI -->|"HTTPS + Bearer JWT"| AUTH
    AUTH --> ROUTES
    ROUTES --> SVC
    SVC --> DRM
    SVC --> SEG --> ECM
    SVC --> COLL
    SVC --> GFS
```

**Design decisions**

- **Motor** (async PyMongo) throughout — no blocking calls in the event loop.
- **GridFS** stores every binary artefact (source image, heatmap, ECG file, PDF)
  in three dedicated buckets, so an endpoint can authorise a download from the
  bucket name alone.
- **JSON Schema validators** live in [`mongo-init/validation/`](mongo-init/validation)
  and are applied at startup (`create` → `collMod`), keeping the database strict
  even for writes that bypass the API.
- **`$jsonSchema` + `oneOf` discriminator** ties `screenings.type` to
  `result.kind`, so a DR screening can never carry an ECG result.

---

## Data model

```mermaid
erDiagram
    USERS ||--o{ PATIENTS : "creates"
    USERS ||--o{ SCREENINGS : "performs"
    USERS ||--o{ AUDIT_LOGS : "acts on"
    PATIENTS ||--o{ SCREENINGS : "undergoes"

    USERS {
        ObjectId _id PK
        string email UK
        string full_name
        string password_hash
        string role "admin | health_worker"
        bool is_active
        date last_login_at
        date created_at
    }
    PATIENTS {
        ObjectId _id PK
        string patient_id UK
        string full_name
        date date_of_birth
        string sex "male | female | other | unknown"
        string phone
        ObjectId created_by FK
        bool is_active
    }
    SCREENINGS {
        ObjectId _id PK
        string type "dr | ecg"
        ObjectId patient_id FK
        string status "pending | processing | completed | failed"
        object result "DRResult or ECGResult"
        ObjectId report_file_id FK
        ObjectId created_by FK
    }
    AUDIT_LOGS {
        ObjectId _id PK
        ObjectId actor_id FK
        string action "patient.create"
        string resource_type
        string status "success | failure"
        object detail
        date ts
    }
```

**Indexes** (17 created idempotently at startup):

| Collection | Index | Why |
|---|---|---|
| `users` | **unique `email`** | login identity |
| `patients` | **unique `patient_id`** | human-readable record code |
| `patients` | `(created_by, created_at desc)` | "my records" listing |
| `patients` | **text** on `full_name` + `patient_id` | search bar |
| `screenings` | `(patient_id, created_at desc)` | screening history |
| `screenings` | `(type, created_at desc)`, `status`, `created_at desc` | dashboard aggregates |
| `audit_logs` | `(actor_id, ts desc)`, `(resource_type, resource_id)`, `ts desc` | compliance queries |

---

## Workflows

### Diabetic retinopathy screening

```mermaid
sequenceDiagram
    participant W as Health worker
    participant F as Frontend
    participant A as FastAPI
    participant M as PyTorch
    participant D as MongoDB / GridFS

    W->>F: upload retinal image
    F->>A: POST /api/v1/screenings/dr (Bearer JWT)
    A->>A: validate extension · MIME · size · magic bytes
    A->>D: store original in image_files bucket
    A->>M: preprocess → EfficientNet-B4
    M-->>A: grade 0-4 · confidence · softmax
    A->>M: Grad-CAM over last conv block
    M-->>A: heatmap overlay (PNG)
    A->>D: store heatmap + screening result + audit entry
    A-->>F: grade · confidence · heatmap URL
    F-->>W: result page + Grad-CAM + "screening aid, not a medical diagnosis"
```

### ECG arrhythmia screening

```mermaid
sequenceDiagram
    participant W as Health worker
    participant F as Frontend
    participant A as FastAPI
    participant S as Segmenter
    participant M as PyTorch
    participant D as MongoDB / GridFS

    W->>F: upload ECG signal file
    F->>A: POST /api/v1/screenings/ecg (Bearer JWT)
    A->>A: validate extension · MIME · size
    A->>D: store original in ecg_files bucket
    A->>S: Pan-Tompkins R-peak detection → 0.7 s beats
    S->>M: classify each beat
    M-->>A: label N / S / V / F / Q + confidence
    A->>D: counts · flagged beats · downsampled trace
    A->>D: write audit entry
    A-->>F: beat classes + flagged list + signal payload
    F-->>W: chart with flagged beats marked + disclaimer
```

---

## Tech stack

| Layer | Choice |
|---|---|
| Frontend | React 19 + TypeScript, Vite, React Router, Axios, Recharts, Zustand |
| Backend | FastAPI, Pydantic v2, Uvicorn |
| Database | MongoDB 7 with **Motor** (async), **GridFS**, JSON Schema validation |
| Auth | JWT (HS256) via `python-jose`, bcrypt password hashing |
| ML | PyTorch / torchvision — EfficientNet-B4 (DR), 1-D CNN (ECG beats) |
| Explainability | Grad-CAM++ implemented in pure torch |
| Reports | ReportLab (pure Python, no system dependencies) |
| Tests | pytest + pytest-asyncio + httpx (ASGI transport) · Vitest + Testing Library |
| Infra | Docker Compose (`mongo`, `backend`, `frontend`) |

---

## Project structure

```
.
├── docker-compose.yml            # mongo + backend + frontend
├── .env.example                  # tracked placeholder template (real .env is ignored)
├── .gitignore
│
├── mongo-init/validation/        # $jsonSchema validators (source of truth)
│   ├── users.json  patients.json  screenings.json  audit_logs.json
│
├── backend/
│   ├── Dockerfile                # build context = repo root
│   ├── requirements.txt          # runtime
│   ├── requirements-ml.txt       # torch etc. (opt-in via INSTALL_ML=true)
│   ├── requirements-dev.txt      # pytest + httpx
│   ├── pytest.ini
│   ├── app/
│   │   ├── main.py               # lifespan: secrets → connect → validators → indexes
│   │   ├── core/                 # config.py · security.py (bcrypt+JWT) · deps.py (roles)
│   │   ├── db/                   # mongo.py · validation.py · indexes.py · gridfs.py
│   │   ├── models/               # UserDoc · PatientDoc · ScreeningDoc · AuditDoc
│   │   ├── api/                  # router · schemas.py · routes/ (auth·users·patients·audit)
│   │   ├── services/             # audit.py (+ inference/report in later phases)
│   │   └── utils/                # upload validation · pagination · text cleaning
│   ├── scripts/seed.py           # idempotent demo accounts + sample patients
│   └── tests/                    # 125 tests (unit + live-Mongo integration)
│
├── ml/                           # training workspace (phase 4)
│   ├── dr/                       # APTOS 2019 prepare/train/evaluate
│   └── ecg/                      # MIT-BIH patient-wise split + training
│
├── frontend/                     # React 19 + TypeScript app (Vite)
│   ├── package.json              # deps + `npm run dev|build|test|typecheck`
│   ├── vite.config.ts            # dev server proxies /api → :8000
│   ├── vitest.config.ts          # jsdom environment for component tests
│   └── src/
│       ├── main.tsx · App.tsx    # router, session guard, 401 → logout
│       ├── api/                  # axios client (bearer token, error mapping) + endpoints
│       ├── store/                # zustand: auth session, screening history
│       ├── components/           # Layout · FileDropzone · EcgChart · PatientPicker · Ui
│       ├── pages/                # login · dashboard · patients · dr · ecg · history · users
│       ├── lib/                  # upload validation (magic bytes) · dummy prediction engine
│       ├── types/                # mirrors of the Pydantic response schemas
│       └── test/                 # vitest setup (30 tests alongside the pages/lib)
│
└── data/                         # public datasets — git-ignored
```

---

## Getting started

### Prerequisites

- **Docker + Docker Compose** (recommended), *or* Python 3.12+ and MongoDB 7
- Node 20+ (for the frontend)

### 1. Configure the environment

Copy the tracked template to a local `.env` and edit the values — the real file
is git-ignored and never committed:

```bash
cp .env.example .env             # Windows: Copy-Item .env.example .env
```

Then adjust these values:

```dotenv
ENVIRONMENT=development
APP_NAME=Health Screening API
API_PREFIX=/api/v1

MONGO_ROOT_USER=health_app
MONGO_ROOT_PASSWORD=change-me-please
MONGO_DB_NAME=health_screening
MONGO_URI=mongodb://localhost:27017/health_screening

JWT_SECRET=replace-with-64-random-hex-characters
JWT_ALGORITHM=HS256
JWT_EXPIRE_MINUTES=480

CORS_ORIGINS=http://localhost:5173,http://localhost:3000
MAX_IMAGE_MB=5
MAX_ECG_MB=20
INSTALL_ML=false
```

> 🔑 Generate a real secret: `python -c "import secrets; print(secrets.token_hex(32))"`
> docker-compose overrides `MONGO_URI` automatically so the API talks to the
> `mongo` service.

### 2. Run with Docker Compose

```bash
docker compose up --build
```

- API → <http://localhost:8000/docs>
- MongoDB → `localhost:27017` (health-checked before the API starts)

Set `INSTALL_ML=true` in `.env` before phase 5 to bake PyTorch into the image.

### 3. Run locally without Docker

```powershell
cd backend
python -m venv .venv
.venv\Scripts\pip install -r requirements-dev.txt
.venv\Scripts\uvicorn app.main:app --reload
```

Requires a MongoDB reachable at `MONGO_URI` (any local/remote instance works).

### 4. Seed demo accounts and patients

```powershell
cd backend
.venv\Scripts\python.exe -m scripts.seed
```

The script is **idempotent** (re-running changes nothing) and bootstraps a fresh
database: schema validators, indexes, then:

| Account | Email | Password | Role |
|---|---|---|---|
| Administrator | `admin@screening.example.com` | `Admin@12345` | `admin` |
| Health worker | `worker@screening.example.com` | `Worker@12345` | `health_worker` |

plus three **synthetic** patient records (`PAT-DEMO001` … `PAT-DEMO003`).
Override the credentials with `SEED_ADMIN_EMAIL`, `SEED_ADMIN_PASSWORD`,
`SEED_WORKER_EMAIL`, `SEED_WORKER_PASSWORD` — **change them before any real
deployment.** (`example.com` is reserved for documentation, so no real mailbox
can ever receive mail at these addresses.)

### 5. Run the frontend

```powershell
cd frontend
npm install
npm run dev        # http://localhost:5173  →  proxies /api to :8000
```

Sign in with a seeded account (the login page offers one-click demo chips).
In this phase every screening runs through the **dummy prediction engine** —
the identical flows, results and charts that the real models will drive from
phase 5. Other commands: `npm run typecheck`, `npm test`, `npm run build`
(production bundle in `dist/`).

---

## Environment variables

| Variable | Default | Purpose |
|---|---|---|
| `ENVIRONMENT` | `development` | `production` enables fail-fast secret checks |
| `APP_NAME` / `API_PREFIX` | Health Screening API / `/api/v1` | service metadata |
| `MONGO_ROOT_USER` / `MONGO_ROOT_PASSWORD` | — | credentials the mongo container creates on first boot |
| `MONGO_DB_NAME` | `health_screening` | database name (tests force `health_screening_test`) |
| `MONGO_URI` | `mongodb://localhost:27017` | backend connection string |
| `JWT_SECRET` | dev placeholder | token signing key — **must** change in production |
| `JWT_ALGORITHM` / `JWT_EXPIRE_MINUTES` | `HS256` / `480` | token parameters |
| `BCRYPT_ROUNDS` | `12` | bcrypt work factor (~0.4 s/hash); tests force `4` |
| `CORS_ORIGINS` | `http://localhost:5173,...` | comma-separated allowed origins |
| `MAX_IMAGE_MB` / `MAX_ECG_MB` | `5` / `20` | upload size limits |
| `INSTALL_ML` | `false` | bake PyTorch into the backend image |
| `TEST_MONGO_URI` | — | optional override used only by the test suite |
| `SEED_ADMIN_EMAIL` / `SEED_ADMIN_PASSWORD` | demo values | accounts created by `python -m scripts.seed` |
| `SEED_WORKER_EMAIL` / `SEED_WORKER_PASSWORD` | demo values | accounts created by `python -m scripts.seed` |
| `VALIDATION_SCHEMA_DIR` | auto | where the `$jsonSchema` JSON files live |

---

## API

Implemented so far (phases 1–2 — everything below is live and covered by tests):

| Method | Path | Auth | Description |
|---|---|---|---|
| `GET` | `/` | — | service metadata + disclaimer |
| `GET` | `/api/v1/health` | — | liveness/readiness; `503` when MongoDB is down |
| `GET` | `/docs` | — | interactive OpenAPI UI |
| `POST` | `/api/v1/auth/login` | — | issue JWT (JSON body; failures audited) |
| `POST` | `/api/v1/auth/register` | admin | create account → `409` on duplicate e-mail |
| `GET` | `/api/v1/auth/me` | any | current user |
| `GET` | `/api/v1/users` | admin | list accounts (`role`, `is_active`, `q` filters) |
| `PATCH` | `/api/v1/users/{id}` | admin | update name/password/role/active (self-lockout guards) |
| `POST` | `/api/v1/patients` | any | create record, auto code `PAT-XXXXXXXX` |
| `GET` | `/api/v1/patients` | any | page + text search (`q`), `sex`, `is_active` |
| `GET` | `/api/v1/patients/{code}` | any | detail (non-owners get `404`, never `403`) |
| `PATCH` | `/api/v1/patients/{code}` | any | partial update |
| `DELETE` | `/api/v1/patients/{code}` | any | **soft** delete (`is_active=false`) |
| `GET` | `/api/v1/patients/{code}/screenings` | any | screening history (empty until phase 5) |
| `GET` | `/api/v1/audit-logs` | admin | audit trail (`action`, `status`, `actor_id`, …) |

Planned surface (phases 4–5):

| Method | Path | Auth | Description |
|---|---|---|---|
| `POST` | `/api/v1/screenings/dr` | any | upload image → grade + heatmap |
| `POST` | `/api/v1/screenings/ecg` | any | upload signal → beat classes |
| `GET` | `/api/v1/dashboard` | any | counts, per-grade breakdown, flagged cases |
| `GET` | `/api/v1/reports/{id}` | any | downloadable PDF |

---

## Datasets

Only **public, non-clinical** data is used — no real patient records.

| Dataset | Source | Content | Split |
|---|---|---|---|
| **APTOS 2019** | Kaggle (public) | ~3.6 k retinal fundus images, grades 0–4 | stratified 70 / 15 / 15 |
| **MIT-BIH Arrhythmia** | PhysioNet (public) | 48 half-hour records, 360 Hz, expert annotations | **by record (patient)**: 96 / 18 / 10 |

> **Patient-wise splitting:** beats from a single MIT-BIH record never appear in
> two different splits — otherwise the model would memorise patient-specific
> morphology and report inflated accuracy.

Patient records created inside the application are **synthetic demo data**.

---

## Security & compliance

- **Secrets** — every credential comes from the environment (pydantic-settings);
  `.env` and every `.env.*` file except the placeholder template are
  git-ignored. Production start-up refuses placeholder values.
- **Authentication** — bcrypt password hashes, short-lived HS256 JWTs.
- **Authorisation** — `admin` (accounts, audit trail, all records) vs
  `health_worker` (own patients/screenings); enforced server-side in FastAPI
  dependencies and mirrored by route guards in the frontend.
- **File uploads** — extension allow-list **and** MIME allow-list **and** size
  limit **and** magic-byte sniffing (a `.png` containing PDF bytes is rejected).
- **Audit trail** — every login, record change, screening and file download is
  appended to `audit_logs` with actor, resource, IP and outcome.
- **Schema enforcement** — `$jsonSchema` validators reject malformed documents
  even when written directly to the database.
- **Disclaimer** — "screening aid, not a medical diagnosis" is rendered on every
  result page, every PDF report, the API description and this README.

---

## Testing

**Backend**

```bash
cd backend
pip install -r requirements-dev.txt

pytest -q                 # full suite (needs a reachable MongoDB)
pytest -q -m "not integration"   # unit tests only
```

- **125 tests**: upload validation, Pydantic models, health/OpenAPI endpoints,
  auth (login, token forgery/expiry, registration), role-based access control
  on every route, patient CRUD + search + screening history, and audit-trail
  assertions — plus live-MongoDB integration tests for schema validators,
  unique indexes and GridFS round-trips.
- The suite always uses a **dedicated test database** (`health_screening_test`)
  which is dropped after every test — your development data is never touched.
- If MongoDB is unreachable, integration tests are **skipped with instructions**
  instead of failing.

**Frontend**

```bash
cd frontend
npm install
npm test             # Vitest + Testing Library in jsdom
npm run typecheck    # tsc --noEmit (also runs before every build)
```

- **30 tests**: upload validation (extension/size/MIME/magic-byte layers), the
  dummy ECG engine (peak detection on a real signal, deterministic output,
  counts that add up), the login page (demo chips, API errors, token storage)
  and app-level routing (session guard, spinner while validating, 401 →
  logout, 404 page).

---

## Roadmap

| # | Phase | Status |
|---|---|---|
| 1 | Database & API design (validators, indexes, GridFS, models, test harness) | ✅ **Complete** |
| 2 | Login & patient records (JWT, roles, access control, audit logging) | ✅ **Complete** |
| 3 | Frontend with dummy predictions (React + TypeScript) | ✅ **Complete** |
| 4 | Model training (APTOS DR + MIT-BIH, patient-wise split) | ⏳ Next |
| 5 | Model integration, Grad-CAM, beat charts, PDF reports | ⏳ Planned |
| 6 | Testing, hardening & deployment | ⏳ Planned |

---

## License & disclaimer

Provided as an academic project. **Not a medical device. Not for clinical use.**
Outputs are screening aids that require review by a qualified health professional.
