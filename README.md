# Compartment

Engineering-documentation library with clearance levels and per-person project read-ins (need-to-know). CSCI 3210 final project. Fictional data only.

## Run locally

Prerequisites: **Node 24+** and **Python 3.12+**. No database server needed (SQLite by default).

```sh
git clone https://github.com/Benjamin-Elmore/CSCI3210-FINAL.git
cd CSCI3210-FINAL
npm run setup
npm run demo
```

Open http://127.0.0.1:8000.

| Script | Does |
|---|---|
| `npm run setup` | Checks prerequisites, creates `.venv`, installs Python and frontend packages |
| `npm run demo` | Migrates the database and serves the API and built frontend on :8000 |
| `npm run dev` | Django on :8000 and Vite on :5173 (API proxied) |
| `npm run build` | Builds the frontend into `backend/frontend_dist/` (committed) |
| `npm test` | Django tests and the TypeScript type-check |
| `npm run check` | Lint, tests, production settings check, stale-build check, README-only Markdown check |

No virtual environment to activate: `scripts/run.mjs` finds `.venv` on Windows, macOS and Linux.

## Stack

Django 5.2 + Django REST Framework, React 19 + TypeScript (strict) + Vite. SQLite by default, Postgres when `DATABASE_URL` is set. Django serves both the API and the built frontend from one origin.

## Security notes

- Secrets come from `.env` (see `.env.example`); `.env` is never committed. With `DJANGO_DEBUG` off, the app refuses to start without `DJANGO_SECRET_KEY`.
- Content Security Policy with no inline scripts or styles, `X-Frame-Options: DENY`, `nosniff`, same-origin referrer policy.
- Production: HTTPS redirect, HSTS, secure cookies. `npm run check` runs Django's `check --deploy` against production settings.
