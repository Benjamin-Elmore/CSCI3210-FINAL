"""Run Compartment locally. This is the only supported way to run it on your own computer.

Needs only Python 3.12+ (no Node: the built frontend is committed).

    python run.py                 set up if needed, rebuild the demo world, serve on http://127.0.0.1:8000
    python run.py --keep-data     keep the existing database (seed only if it is empty)
    python run.py --port 8080     serve on another port
    python run.py --open          also open the site in your browser

First run creates .venv and installs backend/requirements.txt; later runs reinstall only when that file changes.
It always runs the local demo: a .env file and any DJANGO_* or deploy settings in the shell are ignored,
and the site accepts sign-ins from both http://127.0.0.1:<port> and http://localhost:<port>.
"""

import argparse
import hashlib
import os
import secrets
import socket
import subprocess
import sys
import threading
import time
import venv
import webbrowser
from pathlib import Path

MIN_PYTHON = (3, 12)
ROOT = Path(__file__).resolve().parent
BACKEND = ROOT / "backend"
VENV = ROOT / ".venv"
VENV_PY = VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
REQUIREMENTS = BACKEND / "requirements.txt"
STAMP = VENV / ".requirements-sha256"


def fail(message):
    print(f"\n{message}\n", file=sys.stderr)
    sys.exit(1)


def run(args, **kwargs):
    result = subprocess.run(args, **kwargs)
    if result.returncode != 0:
        sys.exit(result.returncode)


def ensure_venv():
    if not VENV_PY.exists():
        print("Creating .venv ...")
        venv.create(VENV, with_pip=True)
    wanted = hashlib.sha256(REQUIREMENTS.read_bytes()).hexdigest()
    if STAMP.exists() and STAMP.read_text().strip() == wanted:
        return
    print("Installing Python packages (first run takes a minute) ...")
    run([str(VENV_PY), "-m", "pip", "install", "--disable-pip-version-check", "-q", "-r", str(REQUIREMENTS)])
    STAMP.write_text(wanted)


# Settings for the live site or a .env file; none of them apply to a local run.
DEPLOY_SETTINGS = (
    "DATABASE_URL", "MEDIA_ROOT", "SEED_PASSWORD", "CHIEF_PASSWORD", "TEST_LOGINS",
    "UMAMI_WEBSITE_ID", "UMAMI_SCRIPT_URL", "RENDER_EXTERNAL_HOSTNAME", "CORS_ALLOWED_ORIGINS", "FRONTEND_URL",
)


def local_env(port):
    """Always the local demo, whatever .env or the shell says, so every tester gets the same working site.

    One secret key for the whole run, so the dev server's auto-reload doesn't sign everyone out."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("DJANGO_") and k not in DEPLOY_SETTINGS}
    env.update(
        COMPARTMENT_LOCAL="1",  # settings.py skips .env
        DJANGO_DEBUG="1",
        DJANGO_SECRET_KEY=secrets.token_urlsafe(50),
        DJANGO_ALLOWED_HOSTS="127.0.0.1,localhost",
        DJANGO_CSRF_TRUSTED_ORIGINS=f"http://127.0.0.1:{port},http://localhost:{port}",
    )
    return env


def manage(args, env):
    run([str(VENV_PY), "manage.py", *args], cwd=BACKEND, env=env)


def port_free(port):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        return sock.connect_ex(("127.0.0.1", port)) != 0


def open_when_up(url, port):
    for _ in range(60):
        if not port_free(port):
            webbrowser.open(url)
            return
        time.sleep(0.5)


def main():
    parser = argparse.ArgumentParser(description="Run Compartment locally.")
    parser.add_argument("--port", type=int, default=8000, help="port to serve on (default 8000)")
    parser.add_argument("--keep-data", action="store_true", help="keep the existing database instead of reseeding")
    parser.add_argument("--open", action="store_true", help="open the site in your browser once it is up")
    args = parser.parse_args()
    sys.stdout.reconfigure(line_buffering=True)  # progress lines appear before Django's output

    if sys.version_info < MIN_PYTHON:
        fail(
            f"Python {'.'.join(map(str, MIN_PYTHON))}+ is required (this is {sys.version.split()[0]}). "
            "Install it from python.org."
        )
    if not (BACKEND / "frontend_dist" / "index.html").exists():
        fail("The built frontend is missing (backend/frontend_dist). Re-clone the repository or run: npm run build")
    if not port_free(args.port):
        fail(f"Port {args.port} is already in use. Stop the other server or pick one: python run.py --port 8080")

    ensure_venv()
    if (ROOT / ".env").exists():
        print("Note: .env is ignored by run.py (it only applies to a deploy).")
    env = local_env(args.port)
    manage(["migrate", "--noinput", "-v", "0"], env)
    if args.keep_data:
        # seed refuses to run on a database that already has users, which is what --keep-data wants.
        subprocess.run([str(VENV_PY), "manage.py", "seed"], cwd=BACKEND, env=env, stderr=subprocess.DEVNULL)
    else:
        manage(["seed", "--reset"], env)

    url = f"http://127.0.0.1:{args.port}"
    print(f"\nCompartment is running at {url}  (Ctrl+C to stop)")
    print("Open it in a browser on this computer. Demo logins are in README.md, e.g. lead_all / Demo-Lead-3\n")
    if args.open:
        threading.Thread(target=open_when_up, args=(url, args.port), daemon=True).start()
    try:
        subprocess.run([str(VENV_PY), "manage.py", "runserver", f"127.0.0.1:{args.port}"], cwd=BACKEND, env=env)
    except KeyboardInterrupt:
        pass
    print("\nStopped.")


if __name__ == "__main__":
    main()
