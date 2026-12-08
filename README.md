# Compartment

Engineering-documentation library with clearance levels and per-person project read-ins (need-to-know). CSCI 3210 final project, demoed with real CBU Robotics firmware documentation (Arsenal V2 and ARC). Clearance levels and access assignments are invented for the demo.

**Live site:** https://benjamin-elmore.github.io/CSCI3210-FINAL/ (frontend on GitHub Pages; the API runs on Render's free plan at https://compartment.onrender.com, so the first visit after about 15 idle minutes takes up to a minute while it wakes up).

## Run locally

Prerequisite: **Python 3.12+**. Nothing else (no Node, no database server, no `.env`).

```sh
git clone https://github.com/Benjamin-Elmore/CSCI3210-FINAL.git
cd CSCI3210-FINAL
python run.py
```

Open **http://127.0.0.1:8000** (or http://localhost:8000) in a browser on the same computer. `run.py` is the only way to run the site locally. The first run creates `.venv` and installs packages; every run rebuilds the demo world. Options: `--keep-data` (keep accounts and edits from last time), `--port 8080`, `--open` (opens the browser for you).

It always runs the local demo: a `.env` file and any deploy settings in your shell are ignored, so sign-in works the same for every tester.

### Demo logins (local and live site)

| Login | Password | Role | Clearance | Read into | Teams |
|---|---|---|---|---|---|
| `officer` | `Demo-Officer-1` | Security Officer (shared test login) | L2 | none | none |
| `lead_ars` | `Demo-Lead-1` | Project Lead | L3 | ARS | (Leads see all sections) |
| `lead_arc` | `Demo-Lead-2` | Project Lead | L3 | ARC | (Leads see all sections) |
| `lead_all` | `Demo-Lead-3` | Project Lead | L3 | ARS, ARC | (sees every document) |
| `eng_sw` | `Demo-Eng-2` | Engineer | L2 | ARS | ARS-SW, ARC-SW |
| `eng_ee` | `Demo-Eng-1` | Engineer | L1 | ARS, ARC | ARS-EE, ARC-EE |
| `newhire` | `Demo-New-0` | Engineer | L0 | none | none |

Demo projects: **ARS Arsenal V2** (the Ars2 sensor co-processor firmware) and **ARC** (its ESP-IDF rewrite for Arsenal 3). Each has Software, Electrical and Mechanical teams and four sections; the Integration section is shared by all three teams. On the live site every demo password works except `chief`'s.

### Test logins (for graders and testers)

Hand out these two.

| Login | Use it to test | Sees | Can't |
|---|---|---|---|
| `officer` | Security Officer tools: Users, Read-ins (approve, revoke, expiry) | The 7 public (L0) documents | Open Stats or Audit; change a Security Officer's account or read-ins |
| `lead_all` | Everything a reader sees: all 40 documents at L0 to L3 in both projects | All 40 documents | Open admin pages (Users, Stats, Audit) |

They use the same passwords on the live site.

Documents summarise the real code; each one has files: source files from the repositories, bench and team photos from benjaminelmore.dev, the ARC architecture PDF, and a CSV of the bench readings. Sources: [Ars2Fork](https://github.com/Benjamin-Elmore/Ars2Fork) (fork of [AndrewWillis7/Ars2](https://github.com/AndrewWillis7/Ars2)) and [ARC](https://github.com/Benjamin-Elmore/ARC).

### Developer tools (Node 24+)

Only needed to change the frontend or run the checks; not needed to run the site.

| Script | Does |
|---|---|
| `npm run setup` | Checks prerequisites, creates `.venv`, installs Python and frontend packages |
| `npm run build` | Builds the frontend into `backend/frontend_dist/` (committed) |
| `npm test` | Django tests and the TypeScript type-check |
| `npm run check` | Lint, tests, production settings check, stale-build check, README-only Markdown check |

No virtual environment to activate: `scripts/run.mjs` finds `.venv` on Windows, macOS and Linux.

## The 15 features

| # | Feature | Where |
|---|---|---|
| 1 | Register an account (validated username and password; new accounts start as L0 Engineers; rate-limited) | Register page, `POST /api/auth/register/` |
| 2 | Sign in with a bearer token (stored hashed, expires after 8 hours; rate-limited to 5 tries a minute) | Sign-in page, `POST /api/auth/login/` |
| 3 | Sign out (that sign-in's token is deleted) | Header, `POST /api/auth/logout/` |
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

Also: file previews (image, PDF, CSV, text and source), and a Stats page for the Security Officer (accounts, sign-ins, sign-ups). The test logins `officer` and `lead_all` can't open Stats or the audit log, or change a Security Officer's account.

## Stack

Django 5.2 + Django REST Framework, React 19 + TypeScript (strict) + Vite. SQLite by default, Postgres when `DATABASE_URL` is set. Locally, Django serves both the API and the built frontend from one origin. Live, the frontend is on GitHub Pages and calls the API on Render.

## Access rule

A user sees a document only when all of these hold: it is not archived, their clearance is at least its classification, and it is L0 **or** they have an active (approved, unexpired, unrevoked) read-in to its project **and** are a Lead or on a team granted its section. Team membership alone grants nothing. Security Officers manage access but see only L0 unless read in.

The rule lives only in `backend/core/policy.py`; `Document.objects.visible_to(user)` applies it to every list. A table of cases in `core/tests/test_policy.py` checks the single-document and list versions against each other.

## Security notes

- Secrets come from `.env` (see `.env.example`); `.env` is never committed. With `DJANGO_DEBUG` off, the app refuses to start without `DJANGO_SECRET_KEY`.
- Sign-in is a bearer token, not a cookie, because the live frontend (GitHub Pages) and API (Render) are different sites. Each sign-in gets its own random token; only its SHA-256 is stored, it expires after 8 hours, and signing out deletes it. The page sends it in the `Authorization` header, which another site can't make the browser add, so there is no CSRF risk and no CSRF token.
- CORS: only the GitHub Pages origin may call the API from a browser (`CORS_ALLOWED_ORIGINS`), without cookies.
- File previews and downloads use signed links that name the user, document and file and expire after 10 minutes (an `<img>` or `<iframe>` can't send a header). The access rule is checked again on every fetch, so a link stops working as soon as access does.
- Content Security Policy with no inline scripts or styles (a header from Django; a `<meta>` tag in the Pages build), `X-Frame-Options: DENY`, `nosniff`, same-origin referrer policy.
- Markdown is rendered to HTML on save and cleaned with an allowlist (bleach): raw HTML, event handlers and `javascript:` links are dropped.
- The audit log is append-only: the model refuses to update or delete rows.
- Files: allowlisted types only (images, PDF, CSV, text/source), max 10 MB, and the bytes must match the extension. Stored under random names outside any public URL; every download goes through the document's access rule, is logged, and is sent `no-store`. Text is always served as `text/plain`, never HTML. Audit CSV export escapes spreadsheet formulas.
- Production: HTTPS redirect, HSTS (GitHub Pages also serves HTTPS only). `npm run check` runs Django's `check --deploy` against production settings.

## Deploy (Render API + GitHub Pages frontend, HTTPS)

**API on Render.** `render.yaml` is a Render Blueprint. In Render: **New → Blueprint**, pick this repository, and fill in one value:

- `CHIEF_PASSWORD`: a strong password for `chief`, the private Security Officer account (the only one that sees Stats and Audit). Every other demo account uses its README password on the live site too, so graders can sign in without being sent one; `chief` is the exception, so the public logins can't reach Stats or the audit log.

Render builds with `pip`, runs migrations, seeds the demo world if the database is empty, and serves with gunicorn on `https://<name>.onrender.com`. The site's own host name is picked up from Render, and `DJANGO_SECRET_KEY` is generated. `CORS_ALLOWED_ORIGINS` lets only the Pages site call the API, and `FRONTEND_URL` sends page visits on the Render host to the Pages site. The free plan has no persistent disk: each restart (a deploy, or waking after about 15 idle minutes) starts a fresh demo world, so accounts made on the live site don't last.

**Frontend on GitHub Pages.** `.github/workflows/pages.yml` builds the frontend on every push to `main` and publishes it to `https://benjamin-elmore.github.io/CSCI3210-FINAL/` (Settings → Pages → Source: **GitHub Actions**). It points the app at `https://compartment.onrender.com`; to use another API, set the repository variable `VITE_BACKEND_ORIGIN` (Settings → Secrets and variables → Actions → Variables) to its `https://` origin with no trailing slash, and add the Pages origin to that API's `CORS_ALLOWED_ORIGINS`.

Analytics: Umami counts page views without cookies. Set the repository variable `VITE_UMAMI_WEBSITE_ID` to the Website ID from Umami Cloud (**Websites → Add website**, domain `benjamin-elmore.github.io`); the Pages build then adds the script tag, and its Content Security Policy allows only that script's origin. Unset = no analytics.

## AI assistance

Claude (Anthropic) helped scaffold code and tests; all code was reviewed and committed by me.
