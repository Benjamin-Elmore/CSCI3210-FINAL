// Cross-platform runner behind the npm scripts: finds the venv Python on Windows or macOS/Linux,
// so nobody has to activate a virtual environment.
import { spawn, spawnSync } from 'node:child_process';
import { existsSync, mkdtempSync, readdirSync, readFileSync, rmSync, statSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, relative } from 'node:path';
import { fileURLToPath } from 'node:url';
import { randomBytes } from 'node:crypto';

const ROOT = fileURLToPath(new URL('..', import.meta.url));
const BACKEND = join(ROOT, 'backend');
const FRONTEND = join(ROOT, 'frontend');
const DIST = join(BACKEND, 'frontend_dist');
const IS_WIN = process.platform === 'win32';
const VENV_PY = IS_WIN ? join(ROOT, '.venv', 'Scripts', 'python.exe') : join(ROOT, '.venv', 'bin', 'python');
const MIN_PY = [3, 12];
const MIN_NODE = 24;

function fail(message) {
  console.error(`\n${message}\n`);
  process.exit(1);
}

function run(cmd, args, opts = {}) {
  const result = spawnSync(cmd, args, { stdio: 'inherit', cwd: ROOT, ...opts });
  if (result.error) fail(`Could not start ${cmd}: ${result.error.message}`);
  if (result.status !== 0) process.exit(result.status ?? 1);
}

// npm sets npm_execpath to its own CLI script; running it through node avoids Windows .cmd shims.
function npm(args, opts = {}) {
  const cli = process.env.npm_execpath;
  if (cli && cli.endsWith('.js')) run(process.execPath, [cli, ...args], opts);
  else run('npm', args, { shell: IS_WIN, ...opts });
}

function pythonVersion(cmd, args) {
  const r = spawnSync(cmd, [...args, '-c', 'import sys; print(sys.version_info[0], sys.version_info[1])'], {
    encoding: 'utf8',
  });
  if (r.status !== 0 || !r.stdout) return null;
  return r.stdout.trim().split(' ').map(Number);
}

function findSystemPython() {
  const candidates = IS_WIN ? [['py', ['-3']], ['python', []], ['python3', []]] : [['python3', []], ['python', []]];
  for (const [cmd, args] of candidates) {
    const v = pythonVersion(cmd, args);
    if (v && (v[0] > MIN_PY[0] || (v[0] === MIN_PY[0] && v[1] >= MIN_PY[1]))) return [cmd, args];
  }
  return null;
}

function requireVenv() {
  if (!existsSync(VENV_PY)) fail('Python environment not found. Run: npm run setup');
}

function manage(args, env = {}) {
  run(VENV_PY, ['manage.py', ...args], { cwd: BACKEND, env: { ...process.env, ...env } });
}

// Local runs: DEBUG on with a throwaway key, unless a .env file or the shell says otherwise.
function localEnv() {
  if (existsSync(join(ROOT, '.env')) || process.env.DJANGO_DEBUG !== undefined) return {};
  return { DJANGO_DEBUG: '1' };
}

function listFiles(root, dir = root) {
  const out = [];
  for (const name of readdirSync(dir)) {
    const full = join(dir, name);
    if (statSync(full).isDirectory()) out.push(...listFiles(root, full));
    else out.push(relative(root, full).split('\\').join('/'));
  }
  return out.sort();
}

function sameTree(a, b) {
  const fa = listFiles(a);
  const fb = listFiles(b);
  if (fa.join('\n') !== fb.join('\n')) return false;
  return fa.every((f) => readFileSync(join(a, f)).equals(readFileSync(join(b, f))));
}

const commands = {
  setup() {
    const major = Number(process.versions.node.split('.')[0]);
    if (major < MIN_NODE) fail(`Node ${MIN_NODE}+ is required (found ${process.versions.node}). Install it from nodejs.org.`);
    if (!existsSync(VENV_PY)) {
      const py = findSystemPython();
      if (!py) fail(`Python ${MIN_PY.join('.')}+ not found. Install it from python.org, then run: npm run setup`);
      console.log('Creating .venv ...');
      run(py[0], [...py[1], '-m', 'venv', '.venv']);
    }
    console.log('Installing Python packages ...');
    run(VENV_PY, ['-m', 'pip', 'install', '--disable-pip-version-check', '-q', '-r', join(BACKEND, 'requirements.txt')]);
    console.log('Installing frontend packages ...');
    npm(['ci', '--no-fund', '--no-audit'], { cwd: FRONTEND });
    console.log('\nSetup complete. Next: npm run demo');
  },

  demo() {
    requireVenv();
    if (!existsSync(join(DIST, 'index.html'))) fail('Frontend build missing. Run: npm run build');
    const env = localEnv();
    manage(['migrate', '--noinput'], env);
    manage(['seed', '--reset'], env);
    console.log('\nCompartment is running at http://127.0.0.1:8000  (Ctrl+C to stop)\n');
    manage(['runserver', '127.0.0.1:8000'], env);
  },

  dev() {
    requireVenv();
    const env = { ...process.env, ...localEnv() };
    // dev keeps its data between runs; only a brand-new local database gets the demo world.
    const freshDb = !existsSync(join(BACKEND, 'db.sqlite3')) && !process.env.DATABASE_URL;
    manage(['migrate', '--noinput'], env);
    if (freshDb) manage(['seed'], env);
    const cli = process.env.npm_execpath;
    const vite = cli && cli.endsWith('.js')
      ? spawn(process.execPath, [cli, 'run', 'dev'], { cwd: FRONTEND, stdio: 'inherit' })
      : spawn('npm', ['run', 'dev'], { cwd: FRONTEND, stdio: 'inherit', shell: IS_WIN });
    const django = spawn(VENV_PY, ['manage.py', 'runserver', '127.0.0.1:8000'], { cwd: BACKEND, stdio: 'inherit', env });
    console.log('\nDev servers: app http://127.0.0.1:5173 (API proxied to :8000)\n');
    const stop = () => { vite.kill(); django.kill(); };
    process.on('SIGINT', stop);
    process.on('SIGTERM', stop);
    vite.on('exit', stop);
    django.on('exit', stop);
  },

  build() {
    npm(['run', 'build'], { cwd: FRONTEND });
  },

  test() {
    requireVenv();
    manage(['test', 'core'], localEnv());
    npm(['run', 'typecheck'], { cwd: FRONTEND });
  },

  check() {
    requireVenv();

    console.log('Checking that README.md is the only Markdown file ...');
    const git = spawnSync('git', ['ls-files', '--cached', '--others', '--exclude-standard'], { cwd: ROOT, encoding: 'utf8' });
    if (git.status === 0) {
      const md = git.stdout.split('\n').filter((f) => /\.md$/i.test(f) && f !== 'README.md');
      if (md.length) fail(`Only README.md may exist. Remove: ${md.join(', ')}`);
    } else {
      console.log('  (not a git checkout, skipped)');
    }

    console.log('Linting Python (ruff) ...');
    run(VENV_PY, ['-m', 'ruff', 'check', 'backend']);

    console.log('Checking for model changes without a migration ...');
    manage(['makemigrations', '--check', '--dry-run'], localEnv());

    commands.test();

    console.log('Running the production settings check ...');
    manage(['check', '--deploy', '--fail-level', 'WARNING'], {
      DJANGO_DEBUG: '0',
      DJANGO_SECRET_KEY: randomBytes(48).toString('base64url'),
      DJANGO_ALLOWED_HOSTS: 'compartment.example',
    });

    console.log('Checking that the committed frontend build is up to date ...');
    const tmp = mkdtempSync(join(tmpdir(), 'compartment-build-'));
    try {
      npm(['run', 'build', '--', '--logLevel', 'warn'], { cwd: FRONTEND, env: { ...process.env, BUILD_OUT_DIR: tmp } });
      if (!existsSync(DIST) || !sameTree(tmp, DIST)) fail('backend/frontend_dist is stale. Run: npm run build, then commit it.');
    } finally {
      rmSync(tmp, { recursive: true, force: true });
    }
    console.log('\nAll checks passed.');
  },
};

const name = process.argv[2];
if (!commands[name]) fail(`Usage: node scripts/run.mjs <${Object.keys(commands).join('|')}>`);
commands[name]();
