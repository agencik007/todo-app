# Todo App - Full-Stack Application

Todo App built with **Angular 22** + **Python FastAPI** + **PostgreSQL** using **Docker**.

## ✅ Project Status - Fully Functional!

🎉 **Application is working!** All components have been implemented and containerized.

### ✅ Completed Features:

- ✅ **FastAPI Backend** - REST API with full CRUD, PostgreSQL, Pydantic
- ✅ **Angular 22 Frontend** - Signals, zoneless change detection, Control Flow, Standalone Components, SSR
- ✅ **Installable PWA** - web app manifest + Angular service worker: an "Install app" item in the user menu (Chromium browsers), the app shell loads offline and users get a prompt to reload after each release. The installed app has a "New task" shortcut on its icon, an optional count of open tasks on the icon (setting in the user menu; App Badging API), a nav bar that replaces the title bar on desktop (Window Controls Overlay), screenshots in the install dialog and iOS launch screens
- ✅ **Mascot** - the "Add task" button is a small character with two big, realistic eyes and two arms: the eyes follow the mouse pointer, a touch or the focused element (and look around on their own when nothing happens), it breathes, blinks and now and then hops and waves, it greets you once a day, reacts to hovering and plays occasional scenes during breaks. It yawns after 90 seconds and falls asleep after two minutes. Completing tasks in quick succession unlocks applause and a dance. Finishing the last open task triggers confetti. The development preview (smiley in the lower left) lets you try each [mascot scene](docs/mascot-plan.md). While the task form is open it sits on the form instead of vanishing: it somersaults onto it from the button, follows the title as you type, shows a thought bubble while you edit the description, then points at Add or Save (or the title if it is empty). It jumps back when the form closes. CSS plus a little TypeScript for the gaze (no animation library), still with `prefers-reduced-motion`, and it can be switched off in the user menu settings (kept in the browser), leaving a plain "+" button
- ✅ **Release notes and versioning** - the app has a product version (the newest entry of `frontend/src/app/core/changelog/releases.json`). After an update a banner lists what is new, and the full history is under Settings → App → What's new (Polish and English, works offline). The root `CHANGELOG.md` is generated from the same file; see [Release notes and versioning](#release-notes-and-versioning)
- ✅ **Christmas** - an opt-in setting (off by default, kept in the browser) offered only from 1 December to 6 January: the mascot puts on a red-and-white Santa hat and light snow falls behind the whole page. The snow is plain CSS (`transform` and `opacity` only), is left out for `prefers-reduced-motion`, and does not depend on the mascot or background settings
- ✅ **Offline mode** - without a connection a signed-in user still sees their last synced tasks and categories (with an offline banner) and can create, edit, complete and delete tasks; the changes are queued in IndexedDB and sent once the API is back (a create carries a `clientId`, so a retry never duplicates it; changes made after a create was first sent are queued after it, not folded into it). Categories, reordering and account settings stay online-only. The copy holds one user's data at a time and is deleted on logout
- ✅ **Docker** - Full containerization, multi-stage builds, production ready
- ✅ **Database** - PostgreSQL with persistent storage
- ✅ **Backend Tests** - 727 unit and integration tests with coverage (min. 80% enforced)
- ✅ **Task reminders** - an optional reminder on a task with a due date, delivered as a Web Push notification (even when the app is closed) and, if the user wants, by email; sent by a separate `reminder-worker` container (see [Task reminders](#task-reminders))
- ✅ **Sign in with Google and GitHub** - optional buttons on the login and register pages next to email and password; a signed-in user connects or disconnects a provider under Settings → Connected accounts, and an account without a password can set one or delete itself through an emailed link. Off until the OAuth keys are set; see [Social login](#social-login-google-github)
- ✅ **API tokens** - under Settings → API tokens a user creates a named token (read-only, or read and change tasks; 30, 90 or 365 days or no expiration), copies it once and revokes it later, so scripts and integrations can work with their tasks; see [Available endpoints](#available-endpoints)
- ✅ **Claude integration (MCP)** - an MCP server (`mcp/`) that lets Claude add, list and complete tasks through an API token, e.g. adding action items from a conversation on its own. Claude Desktop runs it on your computer; Claude Code connects to the `mcp` service of a running app at `/mcp` with a URL and a token; see [Claude Desktop (MCP server)](#claude-desktop-mcp-server) and [Claude Code (remote MCP server)](#claude-code-remote-mcp-server)
- ✅ **Starter categories and local AI category suggestions** - a first-sign-in picker for starter categories and a category suggestion while typing a new task, computed by a small multilingual embedding model that runs inside the backend (no external AI service, no data leaves the server)
- ✅ **E2E Tests** - Playwright tests of the full stack (register, verify email via MailHog, login, onboarding, tasks, due dates, category suggestions, social login against a fake provider)
- ✅ **CI/CD** - GitHub Actions runs lint, tests, builds and E2E tests on every pull request and push to `develop`, then deploys `develop` to production
- ✅ **Simple Local Setup** - One `make dev` starts everything; tests run against their own `<db>_test` database

## 🚀 Quick Start

Needs only **Docker** (with Docker Compose) and **Git** — see [Prerequisites](#-prerequisites).

```bash
git clone https://github.com/agencik007/todo-app.git
cd todo-app

# One-time: create the env file used by docker-compose, then set SECRET_KEY in it
# (a random value of 32+ characters, e.g. openssl rand -hex 32)
cp docker/docker.env.example docker/docker.env

# Start all services (hot-reload)
make dev
```

> [!IMPORTANT]
> `docker/docker.env` is required — `docker-compose.yml` has no hardcoded credentials and refuses to start without `POSTGRES_*`, `SECRET_KEY` etc. (and the dev stack also without `PGADMIN_*`). `make dev` loads this file automatically; `make prod` loads `docker/docker.prod.env` instead (never committed). Compose interpolates `$` in that file; write a literal dollar sign as `$$`.
>
> Replace `SECRET_KEY` with a random value of at least 32 characters (`openssl rand -hex 32`) — the placeholder from the example file is rejected and the backend won't start. Docker does not need a `backend/.env`; `ALLOWED_HOSTS` and `CORS_ORIGINS` default to localhost values in `docker-compose.yml` and can be overridden in `docker/docker.env`.

Once started, open these in your browser:

- **📱 Frontend App**: http://localhost:4200
- **🔧 Backend API**: http://localhost:8000
- **📚 API Documentation**: http://localhost:8000/docs
- **🤖 MCP server** (for Claude Code, see [Claude Code (remote MCP server)](#claude-code-remote-mcp-server)): http://localhost:8001/mcp
- **📧 MailHog** (dev only): http://localhost:8025
- **🗄️ PgAdmin** (Database Manager, dev only): http://localhost:5050
  - No login: it runs in desktop mode. `PGADMIN_EMAIL` / `PGADMIN_PASSWORD` must still be set in `docker/docker.env`, or the dev stack won't start

Every port is published on `127.0.0.1` only, so these URLs work on the machine running Docker, not from other devices on the network.

Everyday commands (`make help` lists all of them):

```bash
make dev      # Development mode (hot-reload)
make down     # Stop all services
make status   # Check status
make logs     # View logs (add STACK=prod for the production stack)
```

### 📧 MailHog - Email Testing

The application uses **MailHog** for testing email functionalities (email verification, password reset). MailHog is a development SMTP server that catches all emails without sending real messages.

**How to use MailHog:**

1. MailHog starts automatically with `make dev`
2. Open your browser: **http://localhost:8025**
3. All emails sent by the application will appear in the MailHog interface
4. You can view content, headers, and test email features

Emails are rendered from Jinja2 templates in `backend/templates/email/` (dark theme only, the app's cyan palette) with texts from `backend/i18n/{en,pl}.json`. They are sent in the account's language: the interface language at sign-up, changed later with the language selector. The logo is loaded from `FRONTEND_URL/icons/icon-192.png`, so it only shows in clients that can reach that address.

**Note:** MailHog and pgAdmin are defined in `docker-compose.override.yml`, so only the dev stack (`make dev`) starts them; `make prod` and `make deploy` use `docker-compose.yml` alone. `USE_MAILHOG` defaults to `false` (real SMTP via the `SMTP_*` variables); the dev override and `docker/docker.env.example` set it to `true`.

---

## 📋 Table of Contents

- [🚀 Quick Start](#-quick-start)
- [🎯 Project Description](#-project-description)
- [🛠 Technologies](#-technologies)
- [📋 Prerequisites](#-prerequisites)
- [🚀 Installation](#-installation)
- [⚙️ Configuration](#️-configuration)
- [🏃‍♂️ Running the app](#️-running-the-app)
- [📚 API Documentation](#-api-documentation)
- [🧪 Testing](#-testing)
- [🐳 Docker - Detailed Documentation](#-docker---detailed-documentation)
- [🗄️ Database Management (Alembic)](#️-database-management-alembic)
- [📁 Project Structure](#-project-structure)
- [✉️ API Message System](#️-api-message-system)
- [🎨 Design System](#-design-system)
- [🔧 Development](#-development)
- [🤝 Contributing](#-contributing)
- [📄 License](#-license)

## 🎯 Project Description

A simple Todo application for task management with full CRUD (Create, Read, Update, Delete) support. The backend written in FastAPI provides a REST API, while the frontend in Angular 22 offers a modern user interface. Data is stored in a PostgreSQL database.

### Features

- ✅ Create, edit, complete and delete tasks; drag & drop reordering
- ✅ Optional due date and time for tasks (one field that opens a calendar with one-click times, plus Today/Tomorrow quick picks), shown as a chip on the list and highlighted when overdue
- ✅ Completion time: a completed task shows on the list when it was completed ("Completed today, 2:00 PM", in your local time, the full date in a tooltip), also when it was ticked off offline; tasks completed before this was recorded show no date
- ✅ Optional reminder for a task with a due date (at the time, 15 minutes, 1 hour or 1 day before; for a date without a time, at 9:00 that day or the day before): browser notifications (Web Push) and optional email, set up in the user menu settings; see [Task reminders](#task-reminders)
- ✅ Categories for organizing tasks: order them by dragging (or with the arrow keys on the drag handle), and add a task straight into one with its "+"
- ✅ First-sign-in onboarding (`/welcome`): pick starter categories from a catalogue (English and Polish names, depending on the account language) or skip
- ✅ Guided tour: right after onboarding, a short tour ([driver.js](https://driverjs.com), themed with the app's design tokens) points out categories, adding tasks, filters, search and settings. It can be skipped at any moment (in `make dev` the dev toolbox starts it at any step and outlines its anchors), is remembered per account (`tourCompleted`, so it doesn't return on another device) and can be replayed from Settings or the command palette. On a phone the hidden sidebar's steps are left out
- ✅ Category suggestions while creating a task: a local multilingual embedding model compares the title and description with your categories (and the tasks already in them) and suggests a category, or a catalogue category to create. Nothing is sent to a third party; see [AI category suggestions](#ai-category-suggestions)
- ✅ User accounts: registration, email verification, password reset, avatar, self-service account deletion
- ✅ "What's new": a dismissible banner after an update and a history of changes in the settings
- ✅ Public privacy policy page (`/privacy`, English and Polish)
- ✅ Security: password strength validation, refresh token rotation with reuse detection, a password reset ending every session at once (access tokens included), rate limiting, CSP and security headers
- ✅ Weather from the mascot (Open-Meteo forecast for your location, place name from BigDataCloud; only with your permission, or a city you pick under Settings → Appearance → Weather location): every 5 minutes the mascot says the current weather in a speech bubble (temperature, feels-like, a short tip), keeps a cloud and an umbrella over its head while it rains or storms (snow gets a cloud and flakes and a shiver), and on a sunny day puts on shades and, when it is hot, wipes its brow. One switch in Settings turns the bubble and the scenes off. The scenes use only `transform` and `opacity` and stay still with `prefers-reduced-motion`
- ✅ Polish / English UI (ngx-translate), light / dark mode and color themes
- ✅ Responsive design

## 🛠 Technologies

### Backend

- **Python 3.12**
- **FastAPI** - modern web framework
- **SQLAlchemy** - ORM for databases
- **PostgreSQL** - database
- **Pydantic** - data validation
- **Jinja2** - email templates
- **Uvicorn** - ASGI server
- **fastembed** - local ONNX embedding model for category suggestions (no PyTorch)
- **pywebpush** - Web Push (VAPID) delivery of task reminders
- **slowapi** + **Redis** - rate limiting; the counters live in Redis so every Uvicorn worker shares them

### Frontend

- **Angular 22** - frontend framework (standalone components, signals, zoneless change detection without zone.js, SSR)
- **TypeScript** - programming language
- **Angular signals** - state lives in injectable signal-based stores (`AuthStore`, `TodoStore`, `CategoryStore`), without a state management library
- **RxJS** - reactive programming
- **OpenAPI Generator** - generates TypeScript types from backend
- **PrimeNG** - UI component library (Aura theme)
- **driver.js** - the guided tour's popovers (MIT, loaded on demand)
- **@angular/service-worker** - PWA: caches the app shell (never API responses), drives the update prompt
- **JetBrains Mono** - app font, self-hosted via `@fontsource-variable/jetbrains-mono` (no requests to Google Fonts)
- **Design system** - design tokens + shared UI primitives on top of PrimeNG (see [Design System](#-design-system))

### DevOps

- **Docker** - containerization
- **Docker Compose** - container orchestration
- **PostgreSQL** - database in container
- **Redis** - rate limit counters in container (no persistence)
- **GitHub Actions** - CI (see [Continuous Integration](#continuous-integration-github-actions)), CD to production and nightly database backups (see [Continuous deployment](#continuous-deployment-github-actions))
- **Playwright** - end-to-end tests (see [End-to-End Tests](#end-to-end-tests-playwright))

## 📋 Prerequisites

**With Docker (recommended):**

- **Docker** with Docker Compose v2 - [Docker Desktop](https://www.docker.com/products/docker-desktop/) or Docker Engine + the compose plugin. The Makefile calls `docker-compose`; the e2e targets call `docker compose`, and `make deploy` needs v2 as well (`up --wait`)
- **Git** - [Download](https://git-scm.com/)
- **make** - on Windows use Git Bash or WSL
- **Node.js 22** - only for the Git hooks (`npm install` in the project root), the Playwright E2E tests and `npm run generate-api`

**Without Docker** (see [Installation](#-installation)):

- **Python 3.12+** - [Download](https://www.python.org/downloads/)
- **Node.js 22.22.3+ (22.x), 24.15+ (24.x) or 26+** (required by Angular 22) - [Download](https://nodejs.org/)
- **PostgreSQL** - [Download](https://www.postgresql.org/download/)

## 🚀 Installation

These steps are for running **without Docker**. With Docker, [Quick Start](#-quick-start) is all you need.

### 1. Clone the repository

```bash
git clone https://github.com/agencik007/todo-app.git
cd todo-app
```

### 2. Backend - Python/FastAPI

```bash
cd backend

# Create a virtual environment
python -m venv venv

# Activate the virtual environment
# Windows:
venv\Scripts\activate
# Linux/Mac:
# source venv/bin/activate

# Install dependencies (runtime + pytest/ruff; production installs requirements.txt only)
pip install -r requirements-dev.txt
```

### 3. Frontend - Angular

```bash
cd frontend

# Install dependencies
npm install
```

### 4. PostgreSQL Database

```bash
# Run PostgreSQL and execute in psql:
CREATE USER todo_user WITH PASSWORD 'todo_password';
CREATE DATABASE todo_db OWNER todo_user;
GRANT ALL PRIVILEGES ON DATABASE todo_db TO todo_user;
-- Separate database for the test suite (tests wipe all data on every run)
CREATE DATABASE todo_db_test OWNER todo_user;
```

## ⚙️ Configuration

### Environment Variables

Copy the example file and fill in your own values:

```bash
cd backend
cp .env.example .env   # Windows (PowerShell): copy .env.example .env
```

Minimal, working `backend/.env` for running without Docker:

```env
SECRET_KEY=<output of: openssl rand -hex 32>
DEBUG=True
ALLOWED_HOSTS=localhost,127.0.0.1
CORS_ORIGINS=http://localhost:4200,http://127.0.0.1:4200
DATABASE_URL=postgresql://todo_user:todo_password@localhost:5432/todo_db
SECURE_COOKIES=False

# Email (verification, password reset) - without Docker there is no MailHog
# reachable at the hostname "mailhog", so point it at localhost or a real SMTP server.
USE_MAILHOG=true
MAILHOG_HOST=localhost
MAILHOG_PORT=1025
FRONTEND_URL=http://localhost:4200
```

Optional: `VAPID_PUBLIC_KEY`, `VAPID_PRIVATE_KEY` and `VAPID_SUBJECT` (browser notifications for task reminders, see [Task reminders](#task-reminders); push stays off while the keys are empty) and `REMINDER_WORKER_ENABLED` (default `true`; only read by the reminder worker). `AI_SUGGESTIONS_ENABLED` (default `true`; `false`, `0`, `no` or `off` turns the category suggestions off, see [AI category suggestions](#ai-category-suggestions)). In Docker it is set in `docker/docker.env`. `RATE_LIMIT_STORAGE_URI` (e.g. `redis://localhost:6379/0`; unset = each process counts in its own memory, which is fine for a single local `uvicorn`, see [Production deployment](#production-deployment)). `OAUTH_REDIRECT_BASE_URL`, `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GITHUB_CLIENT_ID` and `GITHUB_CLIENT_SECRET` (sign-in with Google and GitHub, off while empty, see [Social login](#social-login-google-github)).

> [!NOTE]
> `ALLOWED_HOSTS` and `CORS_ORIGINS` are required — the backend refuses to start without them (see `backend/main.py`). `SECRET_KEY` must be at least 32 characters and not a known placeholder (see `backend/services/auth_service.py`).
>
> This file is only for running without Docker. The Docker stack takes all its settings from `docker/docker.env`.
>
> If you don't run MailHog locally (see below), sending emails (verification, password reset) will simply fail and be logged as an error in the backend console — the rest of the app keeps working normally.

### Docker (Alternative Setup)

If you prefer using Docker, the entire application can be run in containers — see [Quick Start](#-quick-start).

### Social login (Google, GitHub)

The app can sign users in with Google and GitHub, next to email and password. With a provider configured, the login and register pages show a "Continue with Google" / "Continue with GitHub" button (the browser is sent to `<API URL>/auth/<provider>/login`), and Settings has a "Connected accounts" section to connect or disconnect a provider and to set a password by email. An account without a password can set one through an emailed link (also through "Forgot password") and can delete itself through an emailed link: the link opens `/delete-account/<token>`, is valid for one hour and deletes only when its button is pressed.

> [!WARNING]
> **Switching a provider on (or changing its keys) in production.** Any deploy recreates the containers with whatever keys are in `docker/docker.prod.env`, so finish step 1 before the next one runs:
>
> 1. **Prepare the keys.** Create the production OAuth clients (separate from the development ones, redirect URI `<origin>/auth/<provider>/callback`, see below). On the server write `OAUTH_REDIRECT_BASE_URL` (the site origin, e.g. `https://todo.example.com`), the client ids and the client secrets into `docker/docker.prod.env` and check `SECURE_COOKIES=True`.
> 2. **Redeploy the current release** with the deploy workflow (Actions → Deploy → _Run workflow_ with `sha` set to the commit that is live, see [Continuous deployment](#continuous-deployment-github-actions)). It recreates the containers with the keys. Never use `make up` or a raw `docker-compose` call, which fall back to the locally built `:local` images.
> 3. **Check with each provider in a real browser** (no automated test reaches Google or GitHub, so this is the only check against the real providers):
>    - you land on `/todos` signed in, and a reload keeps you signed in (this proves the refresh cookie survives the redirect from the provider);
>    - you can connect and disconnect the provider in Settings → Connected accounts;
>    - in the installed app on a phone you end up signed in inside the app window, not in a browser tab.
> 4. **If something is wrong,** remove the keys from `docker/docker.prod.env` and redeploy the same way. The automatic rollback doesn't undo a change of keys: it only switches releases and reads the same `docker.prod.env`.

A provider is on only when all three of its settings are set; with none, nothing changes:

| Variable                                   | Value                                                                                                       |
| ------------------------------------------ | ----------------------------------------------------------------------------------------------------------- |
| `OAUTH_REDIRECT_BASE_URL`                  | Public URL of the API, shared by both providers (dev: `http://localhost:8000`; production: the site origin) |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | Google OAuth client                                                                                         |
| `GITHUB_CLIENT_ID`, `GITHUB_CLIENT_SECRET` | GitHub OAuth App                                                                                            |

Put them in `docker/docker.env` and recreate the dev containers with `make dev`; production reads them from `docker/docker.prod.env` and is changed through the checklist above and the deploy workflow, not `make prod`. Use separate OAuth clients for development and production, and never commit the values.

- **Google** ([Google Cloud console](https://console.cloud.google.com/)): an OAuth client of type web application, external audience published to production, scopes `openid email profile`, redirect URI `<OAUTH_REDIRECT_BASE_URL>/auth/google/callback`.
- **GitHub** (Settings → Developer settings → OAuth Apps; an OAuth App, not a GitHub App): callback URL `<OAUTH_REDIRECT_BASE_URL>/auth/github/callback`. The app asks for `read:user user:email`.

The frontend the browser is sent back to is `FRONTEND_URL`. Only the identity is requested and provider tokens are not stored. `GOOGLE_DISCOVERY_URL`, `GITHUB_AUTHORIZE_URL`, `GITHUB_TOKEN_URL` and `GITHUB_API_URL` replace the providers' endpoints (for a fake provider in tests); leave them unset otherwise. The dev and prod compose files don't pass them to the containers; only the e2e stack does, pointing them at the fake GitHub in `e2e/fake-oauth/`.

### AI category suggestions

When you create a task, the app suggests a category for it. Everything runs locally in the backend:

- **Model:** `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` (English, Polish and many other languages) through `fastembed` (ONNX runtime, no PyTorch). The Docker image bakes the model in at `/opt/models` (`FASTEMBED_CACHE_DIR`), so nothing is downloaded at runtime.
- **Cost:** the backend image is about 1.53 GB (it was about 775 MB without the model). Each Uvicorn worker holds its own copy of the model, about 580 MB of extra RAM per worker, so about 1.15 GB with the default `--workers 2`. If memory is tight, change `--workers 2` to `--workers 1` in `docker/Dockerfile.backend`.
- **Startup:** the backend loads the model at startup (skipped with `TESTING=1`; the e2e stack warms it in `e2e/fixtures/global-setup.ts`). Embeddings of categories and tasks are stored in the database and filled in lazily on the first suggestion request. Creating or editing a task or category never waits for the model: while it is still loading, the row is saved without an embedding and the backfill adds it later.
- **Switching it off:** `AI_SUGGESTIONS_ENABLED=false` in `docker/docker.env` (or `backend/.env`) disables the endpoint and skips loading the model. `POST /todos/suggest-category` then answers `503 SUGGESTIONS_UNAVAILABLE` and the task form simply shows no suggestion.
- **Tuning:** the confidence thresholds and neighbour settings are constants at the top of `backend/services/suggestion_service.py`. Check changes against the labelled cases in `backend/tests/data/suggestion_eval.json` with `docker exec todo-backend python -m scripts.eval_suggestions`.
- **Changing the model:** embeddings from another model are not comparable. After changing `MODEL_NAME` in `backend/services/embedder.py`, set the `embedding` column of `todos` and `categories` to `NULL`; the lazy backfill recomputes them on the next suggestion request.

### Task reminders

A task with a due date can have a reminder: **At the time**, **15 minutes**, **1 hour** or **1 day before** for a task with a time, or **on the day at 9:00** / **the day before at 9:00** for a date without a time (9:00 in the user's time zone, which the browser reports on sign-in). Reminders arrive as:

- **Browser notifications** (Web Push), also when the app is closed. Each user turns them on per browser in the user menu → settings → **Browser notifications** (the browser asks for permission). Logging out removes the browser's subscription. On iPhone and iPad web push only works for the app added to the home screen. The toggle says why it is unavailable when push is switched off on the server, blocked in the browser, or not supported (for example in `ng serve`, which has no service worker).
- **Email**, for users who switch **Email reminders** on in the same settings.

**Setup.** Push needs a VAPID key pair; without it the feature stays off (emails still work). Generate one pair, keep it, and put it in `docker/docker.env` (and `docker/docker.prod.env` on the server):

```bash
docker exec todo-backend python -m scripts.generate_vapid_keys   # prints VAPID_PUBLIC_KEY=... and VAPID_PRIVATE_KEY=...
# optional: VAPID_SUBJECT=mailto:you@example.com (default: "mailto:" + EMAIL_FROM)
```

A new pair invalidates every existing browser subscription, so change it only on purpose. After editing the env file recreate the containers (`make dev` / `make prod`).

**Worker.** The `reminder-worker` service (see [docker-compose.yml](#docker-composeyml)) sends the reminders; check it with `make logs-worker`.

**Manual check in Firefox** (Playwright's Chromium cannot create a push subscription, so this part is not automated). The e2e stack runs the production images, so the service worker is active:

1. Generate a key pair as above and export `VAPID_PUBLIC_KEY`, `VAPID_PRIVATE_KEY` and `VAPID_SUBJECT` in the shell that runs the next command.
2. `make down`, then `make e2e-up`.
3. In Firefox open `http://localhost:4200`, register, verify the address in MailHog (`http://localhost:8025`) and sign in.
4. User menu → settings → **Browser notifications** on, and allow the permission prompt.
5. Create a task due today, 3 minutes from now, with the reminder **At the time**.
6. Close the app's tab but keep Firefox running: the notification arrives within about 30 seconds of the time (on Windows allow notifications for Firefox and turn Focus Assist off), and clicking it opens `/todos`.
7. `make e2e-down`, then start the dev stack again with `make dev`.

### Claude Desktop (MCP server)

`mcp/` holds a small [MCP](https://modelcontextprotocol.io) server that lets Claude Desktop (or any other MCP client) work with your tasks: when a conversation produces something you should do, Claude can add it to the app on its own. Here it runs on your computer, started by Claude Desktop, and talks to the API with an API token. The same tools also run in the Docker stack for clients that connect by URL, such as Claude Code: see [Claude Code (remote MCP server)](#claude-code-remote-mcp-server).

Tools: `add_todo` and `add_todos` (title, description, due date and time, a category by name, a reminder), `list_todos` (open, completed or all, with a text and category filter), `complete_todo`, `update_todo` and `list_categories`. There is no delete tool on purpose.

1. **Create a token** in the app: Settings → API tokens → New token, access "Read and change tasks". Copy it (it is shown once).
2. **Install the server** (Python 3.12+). With [uv](https://docs.astral.sh/uv/) nothing needs installing: the config below runs it with `uv run`. Without uv, make a virtualenv: `cd mcp && python -m venv .venv && .venv/bin/pip install .` (on Windows `.venv\Scripts\pip install .`); the command is then `mcp/.venv/bin/todo-mcp` (`mcp\.venv\Scripts\todo-mcp.exe`).
3. **Add it to Claude Desktop**: Settings → Developer → Edit Config opens `claude_desktop_config.json` (macOS: `~/Library/Application Support/Claude/`, Windows: `%APPDATA%\Claude\`). Add, with your absolute path, API URL and token:

   ```json
   {
     "mcpServers": {
       "todo-app": {
         "command": "uv",
         "args": ["run", "--directory", "/absolute/path/to/todo-app/mcp", "todo-mcp"],
         "env": {
           "TODO_API_URL": "http://localhost:8000",
           "TODO_API_TOKEN": "tda_..."
         }
       }
     }
   }
   ```

   Without uv, set `"command"` to the absolute path of `todo-mcp` from step 2 and drop `"args"`. If Claude Desktop can't find `uv`, use its absolute path (`which uv`).

4. **Restart Claude Desktop.** "todo-app" appears among the connectors in a chat; Claude asks for permission the first time it uses a tool (you can allow it always). The server's instructions tell Claude to add concrete action items on its own; for a stronger habit, add a line such as "Add action items from our conversations to my todo app" to your Claude preferences or a project's instructions.

`TODO_API_URL` is the API, not the frontend: `http://localhost:8000` for `make dev`, your production API URL otherwise. The token is a password to your tasks: keep it only in this config file, and revoke it in Settings → API tokens if it leaks (a password reset revokes every token). A rejected token makes the tools answer with what to do, which Claude passes on.

Development: `cd mcp && pip install -e ".[dev]"`, then `ruff check .`, `ruff format .` and `python -m pytest` (see `mcp/AGENTS.md`).

### Claude Code (remote MCP server)

The `mcp` service of the Docker stack serves the same tools over Streamable HTTP at `/mcp`, next to the API. Claude Code connects to it with one command: no clone of the repo, no Python and no `uv` on your computer. The server keeps no sessions and no token of its own: every request carries your API token and acts on your tasks only.

1. **Create a token** in the app: Settings → API tokens → New token, access "Read and change tasks". Copy it (it is shown once).
2. **Add the server** to Claude Code, with your domain and token (`http://localhost:8001/mcp` for `make dev`):

   ```bash
   claude mcp add --transport http --scope user todo-app https://todo.example.com/mcp --header "Authorization: Bearer tda_..."
   ```

   `--scope user` makes it available in all your projects; leave it out to add it to the current project only. Both keep the token in your Claude Code configuration (`~/.claude.json`). Don't use `--scope project`: it writes the token into `.mcp.json`, a file meant to be committed.

3. **Check it** with `claude mcp list`, or `/mcp` inside Claude Code: `todo-app` shows as connected. The first time Claude uses a tool, it asks for permission.

How it behaves:

- A request without a `Bearer tda_...` token gets `401`. The server only checks that the token looks like an API token; the API checks the token itself on the first tool call. A wrong, expired or revoked token therefore still connects, and the tools answer with what to do (create a new token), which Claude passes on.
- To change the token, run `claude mcp remove todo-app` and add the server again. Revoking the token in Settings → API tokens cuts Claude Code off at once; a password reset revokes every token.
- The server runs stateless (no session in memory), so restarts and deploys don't break a connected Claude Code. It answers only for the host names in `ALLOWED_HOSTS` (`421` for any other `Host`), refuses browser requests (any `Origin` header gets `403`) and bodies over 1 MiB (`413`), and never logs tokens.
- OAuth, which Claude Desktop connectors, claude.ai and the mobile apps need to add a server by URL, is not supported yet: use the token header, or the local server above for Claude Desktop.

Setup on the server side: the `mcp` service (see [docker-compose.yml](#docker-composeyml)) and the `/mcp` route in the reverse proxy (see [Production deployment](#production-deployment)). Logs: `make logs-mcp`.

## 🏃‍♂️ Running the app

### Option 1: Running without Docker

#### 1. Backend

On the **first run, against an empty database** (created in [4. PostgreSQL Database](#4-postgresql-database)), just start the backend — it creates the schema itself:

```bash
cd backend

# activate the virtual environment if it isn't active yet
# Windows:
venv\Scripts\activate
# Linux/Mac:
# source venv/bin/activate

uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

> [!NOTE]
> On startup the app creates any missing tables from the SQLAlchemy models (`Base.metadata.create_all`) and, on a database without Alembic version tracking, marks it as being on the latest revision (`_ensure_alembic_stamped()` in `backend/main.py`). Docker works the same way (`Dockerfile.backend` just runs `uvicorn`).
>
> `alembic upgrade head` works too, on an empty database as well as an existing one: the migrations build the full schema from scratch, which is what `make deploy` relies on for the first deploy to a new server. After a `git pull` that adds migration files, run it to apply just the new ones.

The backend will be available at: http://localhost:8000

#### 2. (Optional) MailHog - preview outgoing emails

Without Docker, MailHog doesn't start automatically. If you want to see verification/password-reset emails, download the MailHog binary ([github.com/mailhog/MailHog/releases](https://github.com/mailhog/MailHog/releases)) and run it locally:

```bash
./MailHog   # SMTP on :1025, UI on http://localhost:8025
```

If you skip this, the app still works fine — emails just won't be delivered anywhere.

#### 3. Frontend

```bash
cd frontend
npm start   # equivalent to: ng serve
```

The frontend will be available at: http://localhost:4200

### Option 2: Running with Docker

Follow [Quick Start](#-quick-start): create `docker/docker.env`, set `SECRET_KEY` and run `make dev`. Details are in [Docker - Detailed Documentation](#-docker---detailed-documentation).

## 📚 API Documentation

After running the backend with `DEBUG=True`, API documentation is available at:

- **Swagger UI**: http://localhost:8000/docs
- **ReDoc**: http://localhost:8000/redoc

> [!NOTE]
> With `DEBUG=False` (production) `/docs`, `/redoc` and `/openapi.json` are disabled. `make dev` sets `DEBUG=True` automatically.

### Available endpoints

| Prefix        | Description                                                                                                                                                                                                                                                                                                            |
| ------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `/`           | Application status                                                                                                                                                                                                                                                                                                     |
| `/health`     | Health check (process only)                                                                                                                                                                                                                                                                                            |
| `/auth`       | Registration, login, token refresh, email verification, password reset, sign-in with Google and GitHub (`GET /auth/providers`, `GET /auth/{provider}/login` and `/callback`, `POST /auth/{provider}/connect`), account deletion by emailed link; `/auth/health` also checks the database                               |
| `/users`      | Current user's avatar, language preference, time zone (`PUT /users/me/timezone`), email reminders (`PUT /users/me/email-reminders`), connected sign-in providers, setting a password by email, account deletion and first-sign-in onboarding (`POST /users/me/onboarding`) and the guided tour (`POST /users/me/tour`) |
| `/todos`      | Tasks CRUD, reordering and category suggestions (`POST /todos/suggest-category`)                                                                                                                                                                                                                                       |
| `/categories` | Task categories CRUD (at most 50 per user), their order (`PATCH /categories/{id}/reorder`) and the starter category catalogue (`GET /categories/catalog`)                                                                                                                                                                                    |
| `/push`       | Browser notifications: `GET /push/config`, `POST` / `DELETE /push/subscriptions`                                                                                                                                                                                                                                       |
| `/mcp`        | Remote MCP server for Claude Code (the `mcp` service, port 8001; see [Claude Code (remote MCP server)](#claude-code-remote-mcp-server)), API token only                                                                                                                                                                |

All `/todos`, `/categories`, `/users` and `/push` endpoints require an authenticated user with a verified email. The full, up-to-date list is in Swagger UI.

**API tokens** let scripts and integrations (e.g. an MCP server for Claude) call the API without signing in. A signed-in user manages them in the app under Settings → API tokens, or with `GET` / `POST /users/me/api-tokens` and `DELETE /users/me/api-tokens/{id}`. `POST` takes a `name`, `scopes` (`todos:read`, `todos:write`) and an optional `expiresInDays` (1–365, `null` = never expires), is limited to 10 per hour per user, and is the only response that carries the token (`tda_...`); only its SHA-256 hash is stored and the list shows `tokenPrefix` and `lastUsedAt` instead. A user has at most 20 working tokens (`400` `API_TOKEN_LIMIT_REACHED`). A token is sent as `Authorization: Bearer tda_...` and works only on: `GET /todos`, `GET /todos/{id}`, `POST /todos/suggest-category`, `GET /categories` and `GET /categories/{id}` with `todos:read`; `POST` / `PUT` / `DELETE /todos` and `PATCH /todos/{id}/reorder` with `todos:write` (`403` `API_TOKEN_SCOPE_MISSING` without the scope). Every other endpoint answers `401` to a token, so it can never reach account settings, sessions or other tokens. Tokens end together with the sessions: a password reset or the first proof of the email ends every token of the account.

- `GET /auth/providers` lists the configured providers. `GET /auth/{provider}/login?returnUrl=&lang=` and the provider's `GET /auth/{provider}/callback` are browser navigations (10 requests per minute per client each, not in Swagger UI) that redirect to `FRONTEND_URL`; a failure redirects with `?error=<code>`. `POST /auth/{provider}/connect` (verified user) returns the `authorizationUrl` that connects the provider to the signed-in account, in the same browser only. A provider that is not configured answers `404` with `AUTH_OAUTH_PROVIDER_UNAVAILABLE`. See [Social login](#social-login-google-github).
- `GET /users/me/connections` returns `hasPassword`, `emailProven` and the linked providers (`provider`, `email`, `createdAt`), ordered by provider name; a provider that is switched off is listed too. `DELETE /users/me/connections/{provider}` disconnects one: `404` `USER_PROVIDER_NOT_CONNECTED` if it is not linked, `400` `USER_LAST_SIGN_IN_METHOD` unless the account keeps a password or another provider that is switched on.
- `POST /users/me/password-setup` (3 requests per hour) emails an account without a password the password reset link (`400` `USER_PASSWORD_ALREADY_SET` otherwise); when the account's email was never proven, the email says that setting the password disconnects its providers. `POST /users/me/deletion-request` (3 per hour) emails an account without a password a one-hour link to `/delete-account/<token>` (`400` `USER_DELETE_WITH_PASSWORD` for one with a password; those use `DELETE /users/me` and their password). `POST /auth/confirm-account-deletion` with that `token` (no sign-in, 5 per hour) deletes the account once; any invalid, expired or used token, or an account that has set a password since, answers `400` `USER_INVALID_DELETION_TOKEN`.
- `GET /categories/catalog` returns the starter categories (localised names) the user can pick from.
- `POST /users/me/onboarding` takes `categoryKeys` (catalogue keys), creates those categories and marks the account as onboarded (`onboardingCompleted` in `UserResponse`). A repeat call answers `409`. The frontend sends users who have not finished it to `/welcome`.
- `POST /users/me/tour` marks the guided tour as finished or skipped (`tourCompleted` in `UserResponse`). Repeating it is not an error and keeps the first timestamp. The migration marks every existing account as done, so only accounts created afterwards get the tour; a user object without the flag (an offline copy saved by an older frontend) gets none.
- `/todos` accept `reminderOffsetMinutes` (minutes before the due moment: 0, 15, 60 or 1440 for a task with a time; 0 or 1440 for a date without a time, which fires at 9:00 in the user's time zone; `null` = no reminder) and return the read-only `remindAt` (UTC). A reminder needs a due date (`REMINDER_WITHOUT_DATE`), and the offset must be one of the allowed values (`REMINDER_INVALID_OFFSET`).
- `/todos` accept `completedAt` (a timestamp with an offset) together with `completed` and return it (`null` while the task is open, and for tasks completed before it was recorded). Completing an open task without it, or with a time in the future or implausibly old (before 2000), stamps the server time; repeating the completion of an already completed task without a time keeps the stored value.
- `GET /push/config` returns `enabled` and the public VAPID key browsers subscribe with. `POST /push/subscriptions` answers `503` with `PUSH_UNAVAILABLE` while the keys are not configured (limited to 20 requests per minute per client). `POST /push/subscriptions` stores a browser's subscription: the endpoint must be an `https` URL on port 443 of the Firebase Cloud Messaging, Mozilla, Apple or Windows push hosts (anything else is rejected, so the server never calls arbitrary URLs), and the oldest subscription goes once a user has 20. `DELETE /push/subscriptions` removes one.
- `POST /todos/suggest-category` takes a title and optional description and returns a suggested existing category or a catalogue category to create, with a confidence. Limited to 60 requests per minute per user; answers `503` with `SUGGESTIONS_UNAVAILABLE` when the feature is disabled or the model cannot be loaded.

---

## 🧪 Testing

### Backend - Tests (Pytest)

The application has a comprehensive suite of tests (currently **727**), including API tests for Todo, Auth, Categories and Users. `pytest.ini` always measures coverage and fails the run below **80%**.

```bash
# In Docker (dev stack running)
make test-backend

# Or locally
cd backend

# Run all tests
pytest

# Run a specific test file
pytest tests/test_categories.py -v

# Coverage runs automatically (terminal report + htmlcov/)
```

> [!IMPORTANT]
> Tests never touch the application database: they run against `<db>_test` derived from `DATABASE_URL` (e.g. `todo_db_test`), created automatically if the user has permission, or against `TEST_DATABASE_URL` if set. All data in the test database is wiped before every test.

> [!NOTE]
> **Rate Limiting:** During tests, request throttling is disabled (`TESTING=1`), allowing for fast test execution.

### Frontend - Unit Tests

> [!WARNING]
> There is currently no test runner configured for the frontend — `angular.json` has no `test` target, so `ng test` fails. Only lint is available:

```bash
make lint-frontend        # in Docker
# or locally: cd frontend && npm run lint
```

### End-to-End Tests (Playwright)

`e2e/` holds Playwright tests that drive the real app in Chromium: registration with email verification (the link is read from MailHog's API), login and logout, account deletion, the public privacy policy page, the first-sign-in starter category picker (`/welcome`), the guided tour that follows it (starting once, skipping, walking to the end, the phone's steps, replaying it from Settings), creating, editing, completing, filtering and deleting tasks, ordering categories by dragging and with the arrow keys and adding a task from a category's "+", the completion time shown on a completed task, the mascot reacting to created, completed and undone tasks, its eyes following the pointer, resting, falling asleep and waking up, jumping onto the task form and reading the title, and being switched off, the Christmas setting (the Santa hat and snow, the 1 December – 6 January window with a fixed clock, reduced motion), due dates (the due field and its panel: quick picks, preset and custom times, clearing, keyboard use, `Esc`, fitting a phone and a desktop screen; the overdue state and a check that the quick picks keep the local day in a time zone east of UTC), the AI category suggestions in the task form (the real local embedding model; the medium-confidence and unavailable cases are mocked), task reminders (the options following the time, the bell on the due chip, the notifications setting without browser support), the mascot's weather (the rain, storm, snow and sun scenes, the speech bubble every 5 minutes with a fixed clock, the switch in Settings, and choosing a city with or without location access; the third-party weather APIs are mocked), and the "What's new" banner (shown once after an update, closing it remembered, the history from the banner and from the settings, a newer stored version never bringing it back), social login against a fake GitHub (a new person continuing with GitHub, cancelling at the provider, an existing password account with the same email not being opened, connecting GitHub in Settings and signing in with it, a GitHub-only user setting a password by email and deleting the account through an emailed link; no test reaches the real Google or GitHub), API tokens (creating one in Settings, adding a task with it until it is revoked, a read-only token refused a write), the remote MCP server (tasks added through `/mcp` with two users' tokens landing in each owner's list, `401` without an API token), and a smoke test that fails on any Content-Security-Policy violation. A separate Playwright project, `pwa`, runs `tests/pwa.spec.ts` with service workers allowed: the manifest with its icons, shortcut and screenshots, the iOS launch screens, the "New task" shortcut opening the form, the app icon badge, `no-cache` on the service worker files, the app shell loading offline (in both languages), the Install app item, a signed-in user changing tasks offline (kept across a reload) and the changes reaching the server once back online (including a due date set offline), a completion made offline keeping its click time after sync (also for a task created offline) and an offline undo leaving no completion time, a create whose response was lost being retried without a duplicate and keeping a completion, edit or delete made before the retry, logout deleting the offline copy, and weather requests skipping the service worker. Turning browser notifications on (`enables notifications`) is marked `test.fixme`: Playwright's Chromium cannot create a push subscription, so check it by hand (see [Task reminders](#task-reminders)). The `pwa` project runs Chromium in its new headless mode (`channel: 'chromium'`) so that `Notification.permission` follows `grantPermissions`; every other test blocks service workers so it always hits the network.

They run against a separate, throwaway stack defined in `docker/docker-compose.e2e.yml`: production images (SSR frontend, and the MCP server on port 8001), a PostgreSQL database on tmpfs, MailHog, a fake GitHub (`e2e/fake-oauth/server.py`, port 9400) for the social login tests, and rate limiting disabled (`TESTING=1`). Each test registers its own user, so tests are independent and run in parallel. `TESTING=1` also skips the backend's startup model warm-up, so the global setup (`e2e/fixtures/global-setup.ts`) loads the embedding model in every backend worker before the tests start.

```bash
make down        # the e2e stack uses the same ports (4200, 8000, 8001, 8025) as the dev stack, plus 9400 for the fake GitHub
make test-e2e    # start the e2e stack, run all tests, tear the stack down
```

For writing and debugging tests, keep the stack running:

```bash
make e2e-up                     # start the e2e stack and wait until it is healthy
cd e2e && npm ci && npx playwright install chromium
npx playwright test             # or: npm run test:ui (interactive), npm run report (last HTML report)
make e2e-down                   # stop it and drop its data
```

> [!NOTE]
> Playwright runs on the host (Node 22), not in a container: the frontend calls the API at `http://localhost:8000`, so the browser must reach both the app and the API on `localhost`. `make test-e2e` needs Docker Compose v2 (`docker compose`).

### Continuous Integration (GitHub Actions)

`.github/workflows/ci.yml` runs on every push to `develop` and on every pull request. Merge only when all jobs are green (a branch protection rule on `develop` can enforce this):

| Job        | What it checks                                                                                                                                                                                                                           |
| ---------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `secrets`  | [gitleaks](https://github.com/gitleaks/gitleaks) scans the whole git history for committed secrets (rules and allowlist: `.gitleaks.toml`)                                                                                                |
| `backend`  | `ruff check`, `ruff format --check`, `alembic upgrade head` + `alembic check` on an empty database (the migrations must build the schema the models describe) and the full `pytest` suite (with the coverage gate) against PostgreSQL 15 |
| `frontend` | `npm ci`, `npm run lint`, `npm run format:check` (Prettier), `npm run check-releases` (release notes valid, `CHANGELOG.md` up to date) and `npm run build` (SSR + prerender)                                                             |
| `mcp`      | `ruff check`, `ruff format --check` and `pytest` for the MCP server in `mcp/` (its tools against a fake API, in-memory and over HTTP)                                                                                                    |
| `e2e`      | Builds the production Docker images, starts `docker/docker-compose.e2e.yml`, type-checks the tests (`npm run typecheck` in `e2e/`) and runs them with Playwright                                                                                                                                |

To reproduce the backend job locally, format and lint with `ruff format` / `ruff check` in `backend/` (configured in `backend/ruff.toml`; use the version pinned in `requirements-dev.txt`; the pre-commit hook already does this for staged files) and run `make test-backend`. The `secrets` job is also in the pre-commit hook, which runs `gitleaks` on the staged changes when it is installed ([install guide](https://github.com/gitleaks/gitleaks#installing)) and only warns when it is not; `gitleaks git .` reproduces the CI scan. For the frontend job, run `npm run lint`, `npm run format:check` and `npm run check-releases` in `frontend/` (`npx prettier --write .` fixes formatting). For the e2e job, run `make test-e2e`; when it fails in CI, the HTML report (with traces and screenshots) is attached to the run as the `playwright-report` artifact.

When CI passes on a push to `develop`, `.github/workflows/deploy.yml` deploys that commit to production — see [Continuous deployment](#continuous-deployment-github-actions).

## 🐳 Docker - Detailed Documentation

### Application Architecture in Docker

```
┌─────────────────┐    ┌─────────────────┐    ┌─────────────────┐
│   Frontend      │────│    Backend      │────│   PostgreSQL    │
│   (Angular SSR) │    │   (FastAPI)     │    │  (15, Alpine)   │
│   Port: 4200    │    │   Port: 8000    │    │   Port: 5433    │
│   Node server   │    │   REST API      │    │   Persistent    │
│   + prerender   │    │   + Swagger     │    │   Volume        │
└─────────────────┘    └─────────────────┘    └─────────────────┘
                                │                       │
                    ┌───────────┴───────────┐ ┌─────────┴─────────────┐
                    │  MailHog (dev only)   │ │  PgAdmin (dev only)   │
                    │  Catches sent emails  │ │  Database management  │
                    │  SMTP: 1025, UI: 8025 │ │  Port: 5050           │
                    └───────────────────────┘ └───────────────────────┘
```

The `reminder-worker` container (not drawn) runs the backend image against the same database and sends task reminders. The `mcp` container (not drawn, port 8001) is the remote MCP server for Claude Code; it calls the backend over the Docker network (`http://backend:8000`). The `redis` container (not drawn, no published port) holds the backend's rate limit counters. All ports are published on `127.0.0.1` only. The browser talks to the frontend and, directly, to the backend API (`API_URL`); in production a reverse proxy on the host puts both behind one domain (see [Production deployment](#production-deployment)).

### Launch Modes

#### Development Mode (with hot-reload)

```bash
# From the project root
make dev

# Or directly:
docker-compose -f docker/docker-compose.yml -f docker/docker-compose.override.yml --env-file docker/docker.env up --build --renew-anon-volumes
```

#### Production Mode

```bash
# From the project root
make prod

# Or directly (production secrets in docker/docker.prod.env, never committed):
docker-compose -f docker/docker-compose.yml --env-file docker/docker.prod.env up --build -d
```

### Useful Docker Commands

> [!NOTE]
> Plain `docker-compose ...` commands in this README are shortened. Run them from the project root with the same files the Makefile uses, e.g. `docker-compose -f docker/docker-compose.yml --env-file docker/docker.env ps`. Operational `make` targets (`down`, `logs*`, `shell-*`, `migrate`, `test-backend`, `lint-frontend`, `status`, `clean*`) target the dev stack (`docker/docker.env`); add `STACK=prod` to target production (`docker/docker.prod.env`), e.g. `make logs STACK=prod`.

```bash
# List all available commands
make help

# Status of all containers
make status
# or: docker-compose ps

# Logs from all services
make logs
# or: docker-compose logs -f

# Logs from a single service
make logs-backend    # Backend logs
make logs-worker     # Reminder worker logs
make logs-mcp        # Remote MCP server logs
make logs-frontend   # Frontend logs
make logs-db         # Database logs
make logs-pgadmin    # PgAdmin logs (dev stack only)

# Shell in a container
make shell-backend   # Terminal inside backend container
make shell-db        # Terminal inside database

# Restart all services
make restart

# Stop all services
make down

# Clean up - WARNING: both delete the database volume (take a `make backup-db` first)
make clean-volumes  # Removes containers and volumes
make clean          # Removes containers, volumes and images
```

### Using PgAdmin

PgAdmin is a web tool for managing PostgreSQL. It runs only in the dev stack (`docker-compose.override.yml`), in desktop mode without its own login, so it never belongs in production:

1. **Open**: http://localhost:5050 (no login)

2. **Add Database Server**:
   - Click "Add New Server"
   - "General" tab: Name: "Todo Database"
   - "Connection" tab:
     - Host: `db`, port: `5432` (PgAdmin runs inside Docker; a client on the host machine uses `127.0.0.1` and `5433`)
     - Username / Password / Database: `POSTGRES_USER` / `POSTGRES_PASSWORD` / `POSTGRES_DB` from `docker/docker.env`

3. **Browse data**:
   - Expand "Todo Database" → "Databases" → your `POSTGRES_DB` → "Schemas" → "public" → "Tables"
   - Right-click "todos" → "View/Edit Data" → "All Rows"

### Docker Configuration Files

#### Dockerfile.backend

- **Base**: Python 3.12 slim
- **Stages**: `runtime` (final image, used by production, `make deploy` and the e2e stack) installs `requirements.txt` only; `dev` adds `requirements-dev.txt` (pytest, ruff, httpx) and is what `docker-compose.override.yml` builds (`target: dev`), so `make test-backend` keeps working in the dev container
- **Model**: the embedding model for category suggestions is downloaded at build time into `/opt/models` (about 0.2 GB; see [AI category suggestions](#ai-category-suggestions))
- **Server**: Uvicorn with 2 workers (production); `docker-compose.override.yml` switches it to `--reload` for development
- **Security**: Non-root user (`app`), which also owns `/app/uploadedFiles` so the `backend_uploads` volume is writable
- **Health checks**: Socket connection test

#### Dockerfile.frontend

Multi-stage build:

- **`deps`**: Node.js 22 Alpine, `npm ci` (reproducible install from `package-lock.json`) and the source. `docker-compose.override.yml` builds only up to this stage (`target: deps`) and runs `ng serve` with hot-reload on top of it
- **`build`**: Angular CLI production build with SSR and prerendering. The `API_URL` build arg (from `API_URL` in the env file, default `http://localhost:8000`) sets the URL the browser calls the API at; rebuild the image after changing it
- **`runtime`** (final image, used by production, `make deploy` and the e2e stack): a fresh Node.js 22 Alpine with only the built `dist/` folder, running as the unprivileged `node` user. The SSR server bundle is self-contained, so no `node_modules` are shipped (about 250 MB instead of 1 GB)
- **Server**: Angular SSR Node server (`dist/frontend/server/server.mjs`), which also sets the security headers and Content Security Policy (`frontend/src/server.ts`). Content-hashed build files are cached for a year; everything else (e.g. `assets/i18n/*.json`) is sent with `Cache-Control: no-cache`

#### Dockerfile.mcp

- **Base**: Python 3.12 slim, like the backend (keep it in step with `requires-python` in `mcp/pyproject.toml` and the `mcp` CI job)
- **Stages**: `build` installs `uv` (pinned) and runs `uv sync --locked`, so the image gets exactly the versions in `mcp/uv.lock`; `runtime` (final image) copies only the resulting virtualenv: no `uv`, no source, no test tools
- **Server**: `todo-mcp-http` (uvicorn, one process; the server is stateless, so more processes or containers would need no shared state) on port 8001
- **Security**: Non-root user (`app`), no secrets in the image or its environment (every request brings its own API token)
- **Health checks**: Socket connection test

#### docker-compose.yml

- **Network**: Isolated todo-network
- **Volumes**: `postgres_data` (PostgreSQL data), `backend_uploads` (user avatars, mounted at `/app/uploadedFiles` in the backend and served under `/uploads`) and, in the dev stack, `pgadmin_data`; they survive `make down` and deploys, and are deleted by `make clean` / `make clean-volumes`
- **Health checks**: Service dependencies
- **Ports**: Port mapping host:container, all bound to `127.0.0.1` (reachable from the machine itself, not from the network)
- **Services**: `db` (PostgreSQL 15), `redis` (rate limit counters, no persistence, not published), `backend`, `reminder-worker`, `mcp` (remote MCP server), `frontend`; `docker-compose.override.yml` (dev only) adds `mailhog` and `pgadmin` and points the backend and the worker at MailHog (`USE_MAILHOG=true`)
- **Image versions**: `postgres`, `redis`, `mailhog` and `pgadmin` are pinned to exact tags; Dependabot (`docker-compose` ecosystem, `/docker`) opens weekly PRs for minor and patch updates. A PostgreSQL major is ignored on purpose: the new server can't start on the old data directory, so it needs a `make backup-db` / `make restore-db` and is done by hand. Keep the `postgres` tag in `docker-compose.yml`, `docker-compose.e2e.yml` and `.github/workflows/ci.yml` the same (Dependabot doesn't update the CI service image)
- **Reminder worker**: `reminder-worker` runs the backend image with `python -m services.reminder_worker`. Every 30 seconds it sends the task reminders that came due, as a Web Push notification (when the `VAPID_*` keys are set) and as an email (for users who switched email reminders on). It uses the backend's database, email and VAPID settings; `REMINDER_WORKER_ENABLED=false` makes it idle without sending anything (it stays up, so the restart policy and `make deploy` are not disturbed). It claims each reminder in the database before sending, so a restart or a second worker never sends one twice, and a reminder more than an hour late is dropped instead of sent. The healthcheck is a heartbeat file the worker touches after every pass. In development it has no hot-reload: run `docker restart todo-reminder-worker` after changing its code.
- **MCP server**: `mcp` runs `todo-mcp-http` from its own image (`Dockerfile.mcp`) on `127.0.0.1:8001` and calls the API at `http://backend:8000` over todo-network, never through the public address. `MCP_ALLOWED_HOSTS` is the backend's `ALLOWED_HOSTS`, the host names it answers for (`421` otherwise). The backend's `ALLOWED_HOSTS` always gets `backend` appended, so these calls pass its host check also when the env file lists only the domain. No hot-reload in development: `docker-compose -f docker/docker-compose.yml --env-file docker/docker.env up -d --build --no-deps mcp` after changing `mcp/`
- **Images**: backend, frontend and MCP server are tagged `${BACKEND_IMAGE:-todo-backend}:${IMAGE_TAG:-local}` / `${FRONTEND_IMAGE:-todo-frontend}:${IMAGE_TAG:-local}` / `${MCP_IMAGE:-todo-mcp}:${IMAGE_TAG:-local}`; local builds use the defaults, `make deploy` points them at the GHCR images

#### Other files in `docker/`

- **`docker-compose.override.yml`**: development overrides added by `make dev` (hot-reload, source bind-mounts, `DEBUG=True`)
- **`docker-compose.e2e.yml`**: throwaway stack for the Playwright tests (see [End-to-End Tests](#end-to-end-tests-playwright))
- **`docker.env.example`**: template for `docker/docker.env`
- **`init-db.sh`**: PostgreSQL init hook (currently a no-op placeholder)
- **`nginx.conf`**, **`Dockerfile.frontend.dev`**: leftovers that no compose file or workflow uses — the frontend is served by the Angular SSR server and development builds the `deps` stage of `Dockerfile.frontend`

### Troubleshooting Docker

#### Problem: Port is already in use

```bash
# Check what process uses the port
ss -ltnp | grep :4200          # Linux
lsof -i :4200                  # macOS
netstat -ano | findstr :4200   # Windows

# Change port in docker-compose.yml
ports:
  - "127.0.0.1:3000:4200"  # Use 3000 instead of 4200
```

#### Problem: Container keeps stopping

```bash
# Check logs
docker-compose logs frontend

# Check status
docker-compose ps

# Rebuild without cache
docker-compose build --no-cache frontend
```

#### Problem: Database isn't working

```bash
# Check connection (POSTGRES_USER / POSTGRES_DB from docker/docker.env)
docker-compose exec db sh -c 'pg_isready -U "$POSTGRES_USER" -d "$POSTGRES_DB"'

# Reset database
docker-compose down -v  # WARNING: Deletes all data!
docker-compose up --build db
```

#### Problem: Frontend not connecting to backend

```bash
# Check if backend works (/auth/health also checks the database)
curl http://localhost:8000/health
curl http://localhost:8000/auth/health

# Check Docker network (the frontend image has wget, not curl)
docker-compose exec frontend wget -qO- http://backend:8000/health
```

### Development workflow

1. **Run**: `make dev` once; afterwards the stopped containers can also be started from Docker Desktop (▶), which doesn't rebuild anything
2. **Code**: Edit files locally — `backend/` and `frontend/` are bind-mounted, so uvicorn `--reload` restarts the API and `ng serve` rebuilds and refreshes the browser
3. **Rebuild**: `make dev` again after changing dependencies (`requirements.txt`, `requirements-dev.txt`, `package.json`), `docker/*` or `docker/docker.env` — it recreates the anonymous `node_modules` volume (`--renew-anon-volumes`), so new frontend packages reach the container
4. **Test**: Open http://localhost:4200 in the browser
5. **Debug**: `make logs` for real-time logs

#### Switching branches

Checking out another branch (CLI, Sourcetree, IDE) changes the files on disk, and hot-reload picks them up. The Git hook `.husky/post-checkout` handles the rest while the dev stack is running:

- `docker/*`, `backend/requirements.txt` or the frontend's `package.json` / `package-lock.json` differ between the branches → rebuilds and recreates the containers (`up -d --build --renew-anon-volumes`, so `node_modules` is refreshed too),
- `backend/migrations/versions/` differs → runs `alembic upgrade head`,
- the new branch lacks a migration the previous one had → prints a warning: the database may be ahead of the code; downgrade on the previous branch or reset the database (`make clean-volumes && make dev`).

It doesn't react to `backend/requirements-dev.txt` or `mcp/`: run `make dev` again when those differ. The hook is installed by Husky: run `npm install` once in the project root (it sets `core.hooksPath`). It does nothing when the dev stack isn't running; set `HUSKY=0` to skip it. To check it works, switch to a branch whose dependencies or migrations differ — the hook's `[post-checkout]` lines appear in the terminal or in Sourcetree's command output.

### Production deployment

When the app is served from a real domain, put a TLS-terminating reverse proxy (e.g. Caddy or nginx) in front of it: route `/auth`, `/todos`, `/users`, `/categories`, `/push` and `/uploads` to the backend (port 8000), `/mcp` to the MCP server (port 8001) and everything else to the frontend (port 4200) — with one exception: `/todos` is also the Angular page, so a browser navigation to it (`Accept: text/html` — a refresh, a bookmark, a link) must go to the frontend, otherwise it gets the API's JSON (see the Caddyfile below).

`docker-compose.yml` publishes every port on `127.0.0.1` only (backend 8000, MCP server 8001, frontend 4200, PostgreSQL 5433), so run the proxy on the host and point it at `127.0.0.1:8000` / `127.0.0.1:8001` / `127.0.0.1:4200`; nothing is reachable from outside without it. MailHog and pgAdmin don't run in production. To look at the production database, use `make shell-db STACK=prod` on the server, or an SSH tunnel to PostgreSQL (`ssh -L 5433:127.0.0.1:5433 <user>@<server>`) and a client on your machine.

Set these in `docker/docker.prod.env` (same variables as `docker/docker.env.example`, plus the ones below):

- `API_URL` — the site origin (e.g. `https://todo.example.com`); baked into the frontend image at build time.
- `SECURE_COOKIES=True`.
- `ALLOWED_HOSTS`, `CORS_ORIGINS` and `FRONTEND_URL` — the domain. For the native mobile apps also add `capacitor://localhost,https://localhost` to `CORS_ORIGINS`. `ALLOWED_HOSTS` is also the list of host names the MCP server answers for; `docker-compose.yml` adds `backend` for the backend itself, so the MCP server can call it over the Docker network.
- `FORWARDED_ALLOW_IPS` — the Docker network range (e.g. `172.16.0.0/12`), so rate limiting sees real client IPs. The proxy on the host reaches the container through the Docker bridge, so the backend sees it as a `172.x` address, not `127.0.0.1`: with the default, `X-Forwarded-For` is ignored and every client shares the proxy's rate limit.
- `NG_ALLOWED_HOSTS` — the domain plus `localhost,127.0.0.1` (e.g. `todo.example.com,localhost,127.0.0.1`): the Angular SSR server only renders for those hostnames and answers 400 to any other `Host` / `X-Forwarded-Host`. Required in production: since Angular 22 an empty list means a 400 for every request, so the compose default is `localhost,127.0.0.1` (enough for the healthcheck, not for a public domain).
- `NG_TRUST_PROXY_HEADERS` (default `x-forwarded-host,x-forwarded-proto,x-forwarded-for`) — the `X-Forwarded-*` headers the proxy may send; Angular ignores any other one and logs a warning.
- `PRIMEUI_LICENSE` — the PrimeNG 22 license key (free Community License for individuals, non-commercial and small projects: https://primeui.dev/licenses), baked into the frontend image at build time (`PRIMEUI_LICENSE` build arg; the deploy workflow reads the `PRIMEUI_LICENSE` repository variable). It is verified offline in the browser; without it every user sees an "Invalid PrimeUI License" banner. Renew it when it expires. For `make dev`, set the same variable in `docker/docker.env`.
- `USE_MAILHOG=false` (also the default) and `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `EMAIL_FROM` — a real SMTP server for verification, password-reset and task reminder emails.
- `VAPID_PUBLIC_KEY`, `VAPID_PRIVATE_KEY` (and optionally `VAPID_SUBJECT`, a `mailto:` address) — enable browser push notifications for task reminders; leave them empty to switch push off. Generate a pair once with `docker exec todo-backend python -m scripts.generate_vapid_keys` and keep it: a new pair invalidates every browser subscription.
- `REMINDER_WORKER_ENABLED` (default `true`) — set to `false` to make the `reminder-worker` service idle without sending reminders.
- `OAUTH_REDIRECT_BASE_URL` (the site origin), `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GITHUB_CLIENT_ID`, `GITHUB_CLIENT_SECRET` — sign-in with Google and GitHub, through OAuth clients made for production. Empty keeps the feature off. To switch it on, follow the production checklist in [Social login](#social-login-google-github).

**Rate limiting is shared through Redis.** Every limiter is built by `create_limiter()` in `backend/config/rate_limit.py`, which keeps the counters in `RATE_LIMIT_STORAGE_URI` — in Docker the `redis` service (`redis://redis:6379/0`, the compose default). Both Uvicorn workers therefore count against the same limits (5 logins a minute means 5, not up to 10), and backend restarts and deploys keep them. Redis stores nothing else and runs without persistence, so restarting the `redis` container only resets the limits. If Redis is unreachable, slowapi falls back to per-worker in-memory counters (the old, roughly doubled limits) and switches back once Redis answers again; requests keep working. Without `RATE_LIMIT_STORAGE_URI` (running `uvicorn` outside Docker) each process counts in its own memory.

Caddy example (`/etc/caddy/Caddyfile`; Caddy obtains the TLS certificate itself):

```caddy
todo.example.com {
	encode zstd gzip
	# HSTS belongs here, at the TLS-terminating proxy (the SSR server doesn't set it).
	header Strict-Transport-Security "max-age=31536000"

	# /todos is both an API route and the Angular page. Browser navigations
	# (Accept: text/html) go to the frontend, API calls to the backend.
	@todosPage {
		path /todos
		header Accept *text/html*
	}
	handle @todosPage {
		reverse_proxy 127.0.0.1:4200
	}

	@api path /auth /auth/* /todos /todos/* /users /users/* /categories /categories/* /push /push/* /uploads/*
	handle @api {
		reverse_proxy 127.0.0.1:8000
	}

	# Remote MCP server for Claude Code
	handle /mcp {
		reverse_proxy 127.0.0.1:8001
	}

	handle {
		reverse_proxy 127.0.0.1:4200
	}
}
```

The `handle` blocks are tried in this order and only the first match runs, so `@todosPage` must stay above `@api`. To check the `/mcp` route after a deploy, `curl -i -X POST https://todo.example.com/mcp` must answer `401` with a JSON body (the frontend's HTML means the route is missing); the deploy smoke test doesn't check it, because after a rollback to a release without the MCP server the proxy answers `502` there. Angular's `HttpClient` sends `Accept: application/json, text/plain, */*`, so API calls never match it. After editing, check and apply the config with `caddy validate --config /etc/caddy/Caddyfile` and `sudo systemctl reload caddy`; the deploy smoke test (below) fails if `/todos` doesn't return HTML.

**Service worker (PWA).** The production build ships the Angular service worker (`ngsw-worker.js`, configured in `frontend/ngsw-config.json`). `ng serve` doesn't register it, and the dev build unregisters a worker that a production build left on `localhost:4200` (the e2e stack serves on the same port), then reloads once if that worker served the page. After each deploy, open tabs download the new version in the background and show an "Update available — Reload" toast, so for a while some users run the previous frontend against the new backend: keep API changes backward compatible for one release. The SSR server already sends `Cache-Control: no-cache` for `ngsw-worker.js`, `ngsw.json` and `manifest.webmanifest`; a proxy in front must not cache them either. The worker keeps the CSP it was installed with until its script changes, so requests to third-party APIs (weather, place names) skip it (`ngsw-bypass=true`, added by `serviceWorkerBypassInterceptor`) and use the page's current CSP; otherwise a host added to `connect-src` would stay blocked for installed clients. **Kill switch:** if a release ships a broken service worker, make `/ngsw.json` return 404: add `handle /ngsw.json { respond 404 }` to the Caddyfile **above** the other `handle` blocks (a bare `respond /ngsw.json 404` doesn't work — `handle` blocks run first) and reload Caddy. Every client's service worker then deletes its caches and unregisters itself on its next check. Remove the rule once a fixed release is deployed.

```bash
# Production secrets live in docker/docker.prod.env (never committed)
make prod

# Check status
make status

# Monitoring
docker stats
```

### Continuous deployment (GitHub Actions)

`.github/workflows/deploy.yml` runs after the `CI` workflow succeeds on a push to `develop` (PR runs never deploy):

1. **build** — on a native ARM runner (`ubuntu-24.04-arm`, because the production server is ARM64; switch it to `ubuntu-latest` for an x86_64 server) builds the production backend, frontend and MCP server images and pushes them to GHCR as `ghcr.io/<owner>/<repo>-backend:<commit sha>`, `...-frontend:<commit sha>` and `...-mcp:<commit sha>`. The frontend gets `API_URL` from the `PUBLIC_URL` variable, so `API_URL` in `docker.prod.env` only matters for `make prod`.
2. **deploy** — connects to the server over SSH, checks out the same commit in the server's clone (`git checkout --detach <sha>`, so `docker-compose.yml` and the `Makefile` match the images) and runs `make deploy` (with `IMAGE_TAG`, `BACKEND_IMAGE`, `FRONTEND_IMAGE` and `MCP_IMAGE`), which pulls the images, dumps the database with `make backup-db STACK=prod` (see [Database Backup and Restore](#database-backup-and-restore)) and records that dump and the schema revision in `.deploy/` on the server, runs `alembic upgrade head` with the new backend image, recreates the containers (`up -d --no-build --wait --remove-orphans`, which also removes containers of services that no longer exist; needs Docker Compose v2) and keeps the 3 newest releases of each image. The job's short-lived `GITHUB_TOKEN` is used for `docker login ghcr.io` and logged out afterwards, so the server needs no registry credentials.
3. **smoke test** — `GET <PUBLIC_URL>/login` (frontend) and `GET <PUBLIC_URL>/auth/health` (backend and database; under `/auth` so the reverse proxy already routes it) must both return 2xx, `GET <PUBLIC_URL>/todos` with `Accept: text/html` must return HTML (the reverse proxy sends page navigations to `/todos` to the frontend, see [Production deployment](#production-deployment)), and `GET <PUBLIC_URL>/categories` must answer with JSON (the proxy routes it to the backend). When it passes, the SHA is saved on the server as the last good release (`.deploy/release`).
4. **automatic rollback** — if the deploy step or the smoke test fails, the job puts back the last good release: `make deploy-rollback-db` restores the dump taken just before this deploy's migrations — only if they changed the schema revision, otherwise the data is left alone — then the server checks out the previous SHA, runs `make deploy` for it and the smoke test runs again. The job still fails, with the rolled-back SHA in its summary. Restoring the dump loses whatever was written between the migration and the rollback (a minute or two, while the site was failing anyway). The first deploy after this was introduced takes the commit checked out on the server as the last good release.

Deploys never run in parallel. **Manual rollback:** Actions → Deploy → _Run workflow_ with `sha` set to the full commit SHA of an earlier release (its images are already in GHCR, nothing is rebuilt). This does not undo migrations: if the newer release changed the schema, restore a dump first (`make restore-db STACK=prod BACKUP=...`, below). A release older than the reminder worker does not know the `reminder-worker` container and leaves it running (its `make deploy` has no `--remove-orphans`): the worker keeps working while the schema still has the reminder columns and just waits, logging a warning, when it does not; `make restore-db` of the current Makefile (run by the automatic rollback, but only when the failed release changed the schema) stops it, but an older release redeployed by hand without restoring the database leaves the orphan worker running, so stop it with `docker stop todo-reminder-worker`; and the next `make deploy` of a newer release starts it again. The same goes for the `mcp` container: releases older than the MCP server ignore `MCP_IMAGE` and their `make deploy` removes the container (`--remove-orphans`), except those older than that flag, which leave it running (`docker stop todo-mcp`); it does no harm meanwhile, since every call goes through the API. With `sha` empty, _Run workflow_ builds and deploys the selected branch.

**One-time setup**

On the server (the clone that already runs `make prod`, with `docker/docker.prod.env` in place):

```bash
# Key pair used only by GitHub Actions; the deploy user must be in the docker group
ssh-keygen -t ed25519 -N "" -C github-deploy -f ~/.ssh/github_deploy
cat ~/.ssh/github_deploy.pub >> ~/.ssh/authorized_keys
cat ~/.ssh/github_deploy        # -> SSH_PRIVATE_KEY secret, then delete this file
# -> SSH_KNOWN_HOSTS secret: the server's own host keys, labelled with the name(s)
#    you put in SSH_HOST (for a non-22 port use [host]:port instead)
for f in /etc/ssh/ssh_host_*_key.pub; do echo "todo.example.com,203.0.113.10 $(cut -d' ' -f1,2 "$f")"; done
```

(`ssh-keyscan <host>` from your own machine works too, except with the Windows OpenSSH build, which fails against OpenSSH 9.x servers with `choose_kex: unsupported KEX method`.)

`git fetch` must work non-interactively in the clone (public repo, or a read-only deploy key for a private one). From now on deploy through the workflow rather than `make prod`, which rebuilds the images locally.

In GitHub → Settings → Secrets and variables → Actions add the secrets and **repository** variables below (the build job needs `PUBLIC_URL` and runs outside any environment). The deploy job runs in the `production` environment, created on the first run; in Settings → Environments you can limit it to `develop` or add required reviewers, and keep the secrets there instead of at repository level.

| Name              | Kind     | Value                                                                 |
| ----------------- | -------- | --------------------------------------------------------------------- |
| `SSH_PRIVATE_KEY` | secret   | Private key generated above                                           |
| `SSH_KNOWN_HOSTS` | secret   | Host key lines generated above                                        |
| `SSH_HOST`        | variable | Server hostname or IP                                                 |
| `SSH_USER`        | variable | SSH user that owns the clone                                          |
| `DEPLOY_PATH`     | variable | Absolute path of the clone on the server                              |
| `PUBLIC_URL`      | variable | Site origin without a trailing slash, e.g. `https://todo.example.com` |
| `SSH_PORT`        | variable | Optional, defaults to `22`                                            |
| `PRIMEUI_LICENSE` | variable | PrimeNG license key; without it users see a license banner            |

Only the key material is secret. Keep `SSH_HOST` and `SSH_USER` as variables: GitHub masks every secret value in all logs, so a secret holding the domain or the repo owner's name hides the site URL and image names (`https://***`) and stops the environment URL from being shown.

Dependency updates come from Dependabot (`.github/dependabot.yml`): one grouped PR per ecosystem each week for minor/patch updates, separate PRs for majors (ignored: frontend majors — run `ng update` by hand —, `@types/node` / `typescript` majors in `e2e/`, and `redis` majors in the backend, which `limits[redis]` doesn't accept yet). In the backend, `pytest*` packages are grouped together (their version ranges depend on each other) and `ruff` updates get their own PR, since new ruff versions add lint rules. Merging one deploys it like any other change.

### Database Backup and Restore

```bash
# Backup to backups/<stack>-<UTC timestamp>.dump (pg_dump custom format, mode 600).
# Keeps the newest 10 per stack (BACKUP_KEEP=..., BACKUP_DIR=... to change).
make backup-db               # dev stack
make backup-db STACK=prod    # production; `make deploy` runs this before every migration

# Restore a dump: stops backend, frontend and reminder worker, then replaces the whole public schema
# with the dump in one transaction (a broken dump leaves the database untouched).
make restore-db BACKUP=backups/dev-20260101T120000Z.dump
make restore-db STACK=prod BACKUP=backups/prod-20260101T120000Z.dump
# ...then start the app again: `make dev`, or redeploy the matching release in production
```

`backups/` is ignored by git and by the Docker build context. The dumps contain the database only: avatars live in the `backend_uploads` Docker volume and are not backed up. These dumps stay on the same machine as the database, so they protect against a bad migration or deploy, not against losing the server — [Off-server backups](#off-server-backups) covers that.

### Off-server backups

`.github/workflows/backup.yml` runs every night (02:23 UTC) and on demand (Actions → Backup → _Run workflow_). Over SSH, with the same key and variables as the deploy, it runs `make backup-db STACK=prod` on the server (so the server also gets a daily dump in `backups/`), streams the dump back, encrypts it with [age](https://age-encryption.org) and stores it as a workflow artifact `db-backup-prod-<timestamp>` for 90 days (GitHub's maximum). The repository is public and any signed-in GitHub user can download its artifacts, so only the encrypted file is ever stored; it can be decrypted only with your private key.

**One-time setup**

1. Install age on your own machine (`winget install FiloSottile.age`, `brew install age` or `apt install age`) and generate a key pair:

   ```bash
   age-keygen -o todo-backup-key.txt   # prints "Public key: age1..."
   ```

   `todo-backup-key.txt` is the **private** key. Keep it out of the repository and off the server — e.g. in a password manager plus an offline copy. Without it the backups cannot be decrypted.

2. In GitHub → Settings → Secrets and variables → Actions → **Variables**, add `BACKUP_AGE_RECIPIENT` = the public key (`age1...`). The workflow also reads `SSH_HOST`, `SSH_USER`, `SSH_PORT`, `DEPLOY_PATH` (variables) and `SSH_PRIVATE_KEY`, `SSH_KNOWN_HOSTS` (secrets) from [Continuous deployment](#continuous-deployment-github-actions); it has no environment, so those must be repository-level, not only in the `production` environment.
3. Run it once by hand (Actions → Backup → _Run workflow_) and check the run summary lists the artifact.

**Restoring from an off-server backup**

```bash
# 1. Download the artifact from the Backup run (Actions → Backup → run → Artifacts) and unzip it, then decrypt:
age --decrypt --identity todo-backup-key.txt --output prod-20260101T022300Z.dump prod-20260101T022300Z.dump.age

# 2. Copy the dump to the server and restore it there (see "Database Backup and Restore" above)
scp prod-20260101T022300Z.dump <user>@<server>:<DEPLOY_PATH>/backups/
ssh <user>@<server> 'cd <DEPLOY_PATH> && make restore-db STACK=prod BACKUP=backups/prod-20260101T022300Z.dump'
# 3. Redeploy the matching release: Actions → Deploy → Run workflow
```

GitHub emails you when a scheduled run fails. It also pauses scheduled workflows in public repositories after 60 days without any repository activity; re-enable it in the Actions tab if that happens.

## 🗄️ Database Management (Alembic)

The project uses **Alembic** for managing database migrations. This allows for versioning the database schema and making changes easily.

### Basic commands

All commands should be executed from the `backend/` directory.

```bash
# 1. Create a new migration (after modifying SQLAlchemy models)
alembic revision --autogenerate -m "change description"

# 2. Run pending migrations (update db)
alembic upgrade head

# 3. Rollback the last migration
alembic downgrade -1

# 4. Check current db version
alembic current
```

### Usage with Docker

If the app runs in containers, commands must be executed within the backend container:

```bash
make migrate   # alembic upgrade head in the backend container

# other Alembic commands:
docker-compose -f docker/docker-compose.yml --env-file docker/docker.env exec backend alembic current
```

---

## 📁 Project Structure

The [task mascot](docs/mascot-plan.md#state-transitions) lives in
`frontend/src/app/features/todos/components/todo-mascot/`. Each instance has its own
state controller for scene priorities and pending reactions. Separate classes handle
idle gestures, eye tracking and flights.

```
todo-app/
├── backend/                 # Python FastAPI backend
│   ├── AGENTS.md            # Backend rules for contributors and AI agents
│   ├── config/              # database, auth, api_messages, password validation, rate_limit, oauth (social login settings), category_catalog (starter categories)
│   ├── i18n/                # en.json, pl.json - email texts
│   ├── templates/email/     # Jinja2 email templates (layout, shared blocks, one .html + .txt per email)
│   ├── models/              # SQLAlchemy models (user, todo, category, refresh_token, push_subscription, oauth_account, api_token) + Pydantic schemas
│   ├── routes/              # API routes (auth, oauth, users, api_tokens, todos, categories, push)
│   ├── services/            # Business logic (auth, email, embedder + suggestion_service for category suggestions, push + reminders + reminder_worker for task reminders, oauth_providers + oauth_identity + account_proof for social login, api_tokens, avatar_service)
│   ├── migrations/          # Alembic migrations
│   ├── openapi/             # export_openapi.py + the exported openapi.json (input of `npm run generate-api`)
│   ├── scripts/             # seed.py - sample data for development; eval_suggestions.py - evaluates the category suggestion thresholds; generate_vapid_keys.py - VAPID key pair for browser notifications
│   ├── tests/               # Pytest suite
│   ├── main.py              # Application entrypoint
│   ├── requirements.txt     # Python runtime dependencies (production image)
│   ├── requirements-dev.txt # + pytest, ruff, httpx (CI, dev container)
│   ├── ruff.toml            # Ruff lint/format configuration
│   └── .env                 # Environment variables (non-Docker setup)
├── frontend/                # Angular frontend
│   ├── AGENTS.md            # Frontend rules for contributors and AI agents
│   ├── src/
│   │   ├── app/
│   │   │   ├── core/        # Guards, interceptors, services, store/ (AuthStore), config, models, tokens, utils, changelog/ (releases.json = release notes and app version)
│   │   │   ├── features/    # auth/, categories/, onboarding/ (starter category picker), todos/ (components/ plus store/ or services/), legal/ (privacy policy)
│   │   │   ├── shared/
│   │   │   │   ├── ui/              # Design system primitives (app-logo, badge, empty-state, form-field, icon-button)
│   │   │   │   ├── global-styling/  # SCSS partials, incl. _tokens.scss (design tokens)
│   │   │   │   ├── components/      # Shared components
│   │   │   │   ├── pipes/
│   │   │   │   └── utils/
│   │   │   └── layout/      # Layout components
│   │   ├── libs/generated-api/  # Generated OpenAPI client (@api)
│   │   ├── assets/i18n/     # en.json, pl.json
│   │   └── server.ts        # SSR server (security headers, CSP)
│   ├── public/              # Served as-is: favicon.ico, icons/ (app icons, icon.svg = master, splash/ = iOS launch screens), media/ (provider logo), screenshots/ (install dialog), manifest.webmanifest, theme-init.js
│   ├── scripts/             # generate-icons.mjs + icons/ (masters of the full-bleed icons and the "New task" shortcut icon); changelog.mjs (validates releases.json, generates CHANGELOG.md)
│   ├── ngsw-config.json     # Service worker: what it caches (app shell only) and which navigations it serves
│   ├── angular.json
│   ├── package.json
│   └── ...
├── docs/                    # Design notes: pwa-plan.md, mascot-plan.md, changelog-plan.md
├── docker/                  # Dockerfiles (backend, frontend, mcp), docker-compose files (incl. the e2e stack), docker.env.example
├── mcp/                     # MCP server (todo_mcp/, tests/, pyproject.toml, AGENTS.md): stdio for Claude Desktop on the host, HTTP for Claude Code as the `mcp` service
├── e2e/                     # Playwright end-to-end tests (fixtures/, pages/, tests/, fake-oauth/ = fake GitHub, AGENTS.md)
├── .github/workflows/       # CI, CD and nightly off-server DB backups (GitHub Actions)
├── .husky/                  # Git hooks: pre-commit (gitleaks + lint-staged), post-checkout (syncs the dev stack)
├── .gitleaks.toml           # Secret-scanning rules and allowlist (pre-commit hook and the CI `secrets` job)
├── .dockerignore            # Keeps host node_modules out of image builds
├── Makefile                 # Entry point for all dev tasks
├── AGENTS.md                # Repo-wide guidelines for contributors and AI agents (area rules in backend/, frontend/, e2e/, mcp/)
├── CHANGELOG.md             # Release notes in Polish, generated from releases.json (do not edit by hand)
├── LICENSE                  # MIT
├── README.md                # This file
└── .gitignore
```

## ✉️ API Message System

The application uses a centralized messaging structure between backend and frontend:

1.  **Backend (`api_messages.py`)**: All codes (e.g., `AUTH_LOGIN_SUCCESS`) are defined as an Enum.
    - When adding a new endpoint, append its code here.
    - Use `api_error()` for exceptions and `api_success()` for successes.
    - Always return appropriate HTTP status codes (200, 201, 400, 401, 403, 404).

2.  **Frontend (Toasts)**: `notificationInterceptor` automatically catches these codes and displays toasts.
3.  **Translations**: A map from codes to text content (PL/EN) sits in `frontend/src/assets/i18n/`. The same files also carry a top-level `PRIMENG` block with PrimeNG's own strings (month and day names, first day of week, date format, date picker aria labels), which `LanguageService` applies on every language switch.

## 🎨 Design System

The frontend has a small design system layered on top of the PrimeNG (PrimeUIX Aura) theme.

**Design tokens** — `frontend/src/app/shared/global-styling/_tokens.scss`

- Colors always come from the theme: semantic `--p-primary-*`, `--p-surface-*`, `--p-text-color`, `--p-text-muted-color`, `--p-content-border-color` and palettes `--p-{red,blue,amber,...}-{50..950}`.
- `--app-*` tokens hold only what the theme doesn't define: font sizes and weights (`--app-text-*`, `--app-font-*`), spacing (`--app-space-1..8`), safe-area insets for notched screens (`--app-safe-top/right/bottom/left`), radii (`--app-radius-*`), shadows (`--app-shadow-*`, dark variants under `.dark`), focus ring, transitions and glass panels.
- Use tokens in component styles instead of hardcoded values.

**Shared UI primitives** — `frontend/src/app/shared/ui/`

| Primitive               | Usage                                                                                                                                         |
| ----------------------- | --------------------------------------------------------------------------------------------------------------------------------------------- |
| `button[appIconButton]` | Square icon button; `variant` (`ghost` / `primary` / `danger`), `size` (`sm`–`xl`), `reveal` (visible on container hover)                     |
| `app-badge`             | Small label / pill (e.g. category badge on a todo)                                                                                               |
| `app-empty-state`       | Empty list / info state with icon or emoji, heading and description                                                                           |
| `app-form-field`        | Label (with optional icon and `required` asterisk) + projected control and error messages; presentational only — validation stays in the form |
| `app-logo`              | The app mark (three ticked rows on a tile in the theme's primary color); size with `--app-logo-size`, `drawDelays` draws the ticks in          |

Before adding a new ad-hoc button, badge or empty state, check whether one of these fits.

## 🔧 Development

### Adding new features

1. **Backend**: Add a new endpoint in `routes/`, model in `models/`
2. **Frontend**: Add components and a store under `features/<feature>/`; reuse `shared/ui` primitives and design tokens
3. **Database**: Update SQLAlchemy model and generate a migration

### Release notes and versioning

The product version and the "What's new" texts live in one file, `frontend/src/app/core/changelog/releases.json` (newest release first). Every pull request that changes something a user can see adds a release at the top of `releases` in the same PR:

- **Version:** a new feature raises MINOR (`1.1.0`), a fix raises PATCH (`1.0.1`), a change that breaks compatibility raises MAJOR. Purely technical PRs (refactors, tests, CI, docs, dependencies) add no release.
- **Entry:** `version`, `date`, `title`, up to three `highlights` (shown in the update banner) and the full list of `changes`; every text has a `pl` and an `en` version and describes the effect for the user. Security fixes are described in general terms.
- Run `npm run generate-changelog` in `frontend/` to refresh `CHANGELOG.md`; `npm run check-releases` (also run by CI) validates the entries and fails when the file is stale.
- If two PRs raise the same version, the second one moves its entry to the next number after rebasing.
- The banner appears when the running version is newer than the one this browser last acknowledged (kept in `localStorage`); a first visit only records the version.

### Best Practices

- **Backend**: Use Pydantic for validation, SQLAlchemy for queries
- **Frontend**: Zoneless with OnPush everywhere – keep template state in signals, build list rows in a `computed` instead of calling methods from the template, always provide `track` in `@for` loops
- **Git**: Small commits in the [Conventional Commits](https://www.conventionalcommits.org/) format (see [Contributing](#-contributing))
- **Tests**: Cover key business logic with tests

### Useful Commands

```bash
# Backend
uvicorn main:app --reload          # Development server
alembic revision --autogenerate    # Database migrations

# Frontend
ng generate component component-name  # Skeleton for a new component
ng generate service service-name      # Skeleton for a new service
npm run generate-api                  # Regenerate API types (@api) after backend changes
                                      # runs on the host: needs Python + backend deps, backend/.env and Java
npm run check-releases                # Validate releases.json and check that CHANGELOG.md is up to date (CI runs it)
npm run generate-changelog            # Regenerate the root CHANGELOG.md after editing releases.json
npm run generate-icons                # Regenerate favicon.ico, app icons, shortcut icon and iOS launch screens (+ their <link> tags in src/index.html) after editing the master SVGs

# Docker
docker-compose logs -f service_name   # View container logs
docker-compose exec backend bash      # Shell into container
```

## 🤝 Contributing

The full rules are in [AGENTS.md](AGENTS.md) (_Git — commits, branches, PRs_). In short:

1. Create a branch from `develop` named `<type>/<short-kebab-description>` (e.g. `fix/refresh-cookie-path`); never commit directly to `develop`
2. Commit using Conventional Commits: `type(scope): subject` (e.g. `fix(auth): expire the old refresh cookie`), one logical change per commit
3. Run the checks CI runs (see [Continuous Integration](#continuous-integration-github-actions)) and update this README when your change makes it wrong
4. Open a Pull Request against `develop` with a `## Summary` and a `## Test plan`

Merging to `develop` deploys to production (see [Continuous deployment](#continuous-deployment-github-actions)).

## 📄 License

This project is licensed under the MIT License. See the [LICENSE](LICENSE) file for details.

---

⭐ If you like this project, please consider giving it a star on GitHub!
