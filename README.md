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

Open http://127.0.0.1:8000. `npm run demo` rebuilds the demo world every time it starts.

**Python only (no Node):** `python run.py` does the same in one step. It creates `.venv` and installs packages on the first run, rebuilds the demo world, and serves on :8000. Options: `--keep-data`, `--port 8080`, `--open`.

### Demo logins (local only)

| Login | Password | Role | Clearance | Read into | Teams |
|---|---|---|---|---|---|
| `officer` | `Demo-Officer-1` | Security Officer | L3 | none | none |
| `lead_wrn` | `Demo-Lead-1` | Project Lead | L3 | WRN | (Leads see all sections) |
| `lead_bsl` | `Demo-Lead-2` | Project Lead | L3 | BSL | (Leads see all sections) |
| `eng_sw` | `Demo-Eng-2` | Engineer | L2 | WRN | WRN-SW, BSL-SW |
| `eng_ee` | `Demo-Eng-1` | Engineer | L1 | WRN, BSL | WRN-EE, BSL-EE |
| `newhire` | `Demo-New-0` | Engineer | L0 | none | none |

Fictional projects: **WRN Wren** (survey drone) and **BSL Basalt** (lunar rover). Each has Software, Electrical and Mechanical teams and four sections; the Integration section is shared by all three teams. Demo passwords only work with `DJANGO_DEBUG=1`.

| Script | Does |
|---|---|
| `npm run setup` | Checks prerequisites, creates `.venv`, installs Python and frontend packages |
| `npm run demo` | Migrates, reseeds the demo world, and serves the API and built frontend on :8000 |
| `npm run dev` | Django on :8000 and Vite on :5173 (API proxied) |
| `npm run build` | Builds the frontend into `backend/frontend_dist/` (committed) |
| `npm test` | Django tests and the TypeScript type-check |
| `npm run check` | Lint, tests, production settings check, stale-build check, README-only Markdown check |

No virtual environment to activate: `scripts/run.mjs` finds `.venv` on Windows, macOS and Linux.

## Stack

Django 5.2 + Django REST Framework, React 19 + TypeScript (strict) + Vite. SQLite by default, Postgres when `DATABASE_URL` is set. Django serves both the API and the built frontend from one origin.

## Access rule

A user sees a document only when all of these hold: it is not archived, their clearance is at least its classification, and it is L0 **or** they have an active (approved, unexpired, unrevoked) read-in to its project **and** are a Lead or on a team granted its section. Team membership alone grants nothing. Security Officers manage access but see only L0 unless read in.

The rule lives only in `backend/core/policy.py`; `Document.objects.visible_to(user)` applies it to every list. A table of cases in `core/tests/test_policy.py` checks the single-document and list versions against each other.

## Security notes

- Secrets come from `.env` (see `.env.example`); `.env` is never committed. With `DJANGO_DEBUG` off, the app refuses to start without `DJANGO_SECRET_KEY`.
- Content Security Policy with no inline scripts or styles, `X-Frame-Options: DENY`, `nosniff`, same-origin referrer policy.
- Markdown is rendered to HTML on save and cleaned with an allowlist (bleach): raw HTML, event handlers and `javascript:` links are dropped.
- The audit log is append-only: the model refuses to update or delete rows.
- Production: HTTPS redirect, HSTS, secure cookies. `npm run check` runs Django's `check --deploy` against production settings.

## AI assistance

Claude (Anthropic) helped scaffold code and tests; all code was reviewed and committed by me.
