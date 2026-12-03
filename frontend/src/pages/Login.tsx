import { useState, type FormEvent } from 'react';
import { Link, Navigate, useLocation, useNavigate } from 'react-router';
import { ApiError, api } from '../api';
import { useAuth } from '../auth';
import Field from '../components/Field';
import { useToast } from '../components/Toast';
import { usePageTitle } from '../usePageTitle';

function returnPath(state: unknown): string {
  if (typeof state === 'object' && state !== null && 'from' in state && typeof state.from === 'string') {
    return state.from.startsWith('/') && !state.from.startsWith('//') ? state.from : '/';
  }
  return '/';
}

export default function Login() {
  const { user, setUser } = useAuth();
  const location = useLocation();
  const navigate = useNavigate();
  const notify = useToast();
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  usePageTitle('Sign in');

  if (user) return <Navigate to={returnPath(location.state)} replace />;

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError('');
    try {
      const me = await api.login(username.trim(), password);
      setUser(me);
      notify(`Signed in as ${me.username}.`);
      navigate(returnPath(location.state), { replace: true });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Sign-in failed.');
      setPassword('');
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="section section--num section--narrow" aria-labelledby="login-title">
      <h1 id="login-title" className="section__title"><span aria-hidden="true">00 / </span>Sign in</h1>
      <form className="form" onSubmit={submit} noValidate>
        {error && <p className="alert alert--error" role="alert">{error}</p>}
        <Field id="login-username" label="Username">
          <input id="login-username" autoComplete="username" required maxLength={150}
            value={username} onChange={(e) => setUsername(e.target.value)} />
        </Field>
        <Field id="login-password" label="Password">
          <input id="login-password" type="password" autoComplete="current-password" required maxLength={128}
            value={password} onChange={(e) => setPassword(e.target.value)} />
        </Field>
        <button className="button" type="submit" disabled={busy || !username.trim() || !password}>
          {busy ? 'Signing in…' : 'Sign in'}
        </button>
      </form>
      <p className="meta">New here? <Link to="/register">Create an account</Link>. New accounts start at L0 with no read-ins.</p>
    </section>
  );
}
