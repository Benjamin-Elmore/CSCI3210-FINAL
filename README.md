# Compartment

Engineering-documentation library with clearance levels and per-person project read-ins (need-to-know). CSCI 3210 final project, demoed with real CBU Robotics firmware documentation (Arsenal V2 and ARC). Clearance levels and access assignments are invented for the demo.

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
| `officer` | `Demo-Officer-1` | Security Officer (shared test login) | L2 | none | none |
| `chief` | `Demo-Chief-1` | Security Officer (private; the only one that sees Stats and Audit) | L3 | none | none |
| `lead_ars` | `Demo-Lead-1` | Project Lead | L3 | ARS | (Leads see all sections) |
| `lead_arc` | `Demo-Lead-2` | Project Lead | L3 | ARC | (Leads see all sections) |
| `lead_all` | `Demo-Lead-3` | Project Lead | L3 | ARS, ARC | (sees every document) |
| `eng_sw` | `Demo-Eng-2` | Engineer | L2 | ARS | ARS-SW, ARC-SW |
| `eng_ee` | `Demo-Eng-1` | Engineer | L1 | ARS, ARC | ARS-EE, ARC-EE |
| `newhire` | `Demo-New-0` | Engineer | L0 | none | none |

Demo projects: **ARS Arsenal V2** (the Ars2 sensor co-processor firmware) and **ARC** (its ESP-IDF rewrite for Arsenal 3). Each has Software, Electrical and Mechanical teams and four sections; the Integration section is shared by all three teams. Demo passwords only work with `DJANGO_DEBUG=1`.

### Test logins (for graders and testers)

Hand out these two. Their sign-ins are tracked (time, rough location, IP address, browser) and shown to `chief` on Stats and in the audit log.

| Login | Use it to test | Sees | Can't |
|---|---|---|---|
| `officer` | Security Officer tools: Users, Read-ins (approve, revoke, expiry) | The 7 public (L0) documents | Open Stats or Audit; change a Security Officer's account or read-ins |
| `lead_all` | Everything a reader sees: all 40 documents at L0 to L3 in both projects | All 40 documents | Open admin pages (Users, Stats, Audit) |

Keep `chief` private: it is the only account that sees Stats and Audit. On the live site the two test logins use `SEED_PASSWORD` and `chief` uses `CHIEF_PASSWORD`.

Documents summarise the real code; each one has files: source files from the repositories, bench and team photos from benjaminelmore.dev, the ARC architecture PDF, and a CSV of the bench readings. Sources: [Ars2Fork](https://github.com/Benjamin-Elmore/Ars2Fork) (fork of [AndrewWillis7/Ars2](https://github.com/AndrewWillis7/Ars2)) and [ARC](https://github.com/Benjamin-Elmore/ARC).

| Script | Does |
|---|---|
| `npm run setup` | Checks prerequisites, creates `.venv`, installs Python and frontend packages |
| `npm run demo` | Migrates, reseeds the demo world, and serves the API and built frontend on :8000 |
| `npm run dev` | Django on :8000 and Vite on :5173 (API proxied) |
| `npm run build` | Builds the frontend into `backend/frontend_dist/` (committed) |
| `npm test` | Django tests and the TypeScript type-check |
| `npm run check` | Lint, tests, production settings check, stale-build check, README-only Markdown check |

No virtual environment to activate: `scripts/run.mjs` finds `.venv` on Windows, macOS and Linux.

## The 15 features

| # | Feature | Where |
|---|---|---|
| 1 | Register an account (validated username and password; new accounts start as L0 Engineers; rate-limited) | Register page, `POST /api/auth/register/` |
| 2 | Sign in with a session cookie (rate-limited to 5 tries a minute) | Sign-in page, `POST /api/auth/login/` |
| 3 | Sign out (session flushed) | Header, `POST /api/auth/logout/` |
| 4 | Roles and clearance: Engineer, Project Lead, Security Officer; L0 to L3 | `core/policy.py`, `core/permissions.py` |
| 5 | Profile: role, clearance, active read-ins, editable bio | Profile page, `/api/me/` |
| 6 | Create a document in Markdown (cleaned server-side); add files on its page | New document, `POST /api/documents/` |
| 7 | Library of the documents you may see, with an empty state | Library page, `GET /api/documents/` |
| 8 | Edit a document; every save keeps a new revision of its text, with a change note | Edit page, `PATCH /api/documents/<id>/` |
| 9 | Archive a document (confirm dialog; permanent) | Document page, `DELETE /api/documents/<id>/` |
| 10 | Revision history: read any earlier version of the text and restore it | History page, `/api/documents/<id>/revisions/` |
| 11 | Filter by project and section | Library filters |
| 12 | Filter by classification, type and status | Library filters |
| 13 | Keyword search over titles, document numbers and text | Library search box, `?q=` |
| 14 | Read-ins: Leads request, the Security Officer approves, sets expiry or revokes | Read-ins page, `/api/read-ins/` |
| 15 | Administration: users, roles, clearance and teams; audit log with filters and CSV export | Users and Audit pages, `/api/admin/` |

Also: file previews (image, PDF, CSV, text and source), and a Stats page for the Security Officer (accounts, sign-ins, sign-ups). The shared test logins `officer` and `lead_all` (set with `TRACKED_ACCOUNTS`) can't open Stats or the audit log, or change a Security Officer's account. Their sign-ins are highlighted on both pages for `chief`, with time, rough location, IP address and browser. The location comes from ipapi.co, looked up only for those accounts and cached for a day; `GEO_LOOKUP=0` turns it off.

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
- Files: allowlisted types only (images, PDF, CSV, text/source), max 10 MB, and the bytes must match the extension. Stored under random names outside any public URL; every download goes through the document's access rule, is logged, and is sent `no-store`. Text is always served as `text/plain`, never HTML. Audit CSV export escapes spreadsheet formulas.
- Production: HTTPS redirect, HSTS, secure cookies. `npm run check` runs Django's `check --deploy` against production settings.

## Deploy (Render, HTTPS)

`render.yaml` is a Render Blueprint. In Render: **New → Blueprint**, pick this repository, and fill in two values:

- `SEED_PASSWORD`: one strong password for the demo accounts on the live site. The README passwords above only work locally.
- `CHIEF_PASSWORD`: a different strong password for `chief`, so people given the shared test logins can't sign in as it.
- `UMAMI_WEBSITE_ID`: from Umami Cloud (**Websites → Add website**). Leave it empty to turn analytics off.

Render builds with `pip`, runs migrations, seeds the demo world if the database is empty, and serves with gunicorn on `https://<name>.onrender.com`. The site's own host name is picked up from Render, and `DJANGO_SECRET_KEY` is generated. The free plan has no persistent disk: each restart (a deploy, or waking after about 15 idle minutes) starts a fresh demo world, so accounts made on the live site don't last.

Analytics: Umami counts page views without cookies. The script tag is only added when `UMAMI_WEBSITE_ID` is set, and the Content Security Policy then allows only that script's origin.

## AI assistance

Claude (Anthropic) helped scaffold code and tests; all code was reviewed and committed by me.
