import { useState, type FormEvent } from 'react';
import { Link, Navigate, useNavigate } from 'react-router';
import { ApiError, api, type FieldErrors } from '../api';
import { useAuth } from '../auth';
import Field, { describedBy } from '../components/Field';
import { useToast } from '../components/Toast';
import { usePageTitle } from '../usePageTitle';

const USERNAME = /^[A-Za-z0-9_.-]{3,30}$/;

export default function Register() {
  const { user, setUser } = useAuth();
  const navigate = useNavigate();
  const notify = useToast();
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [confirm, setConfirm] = useState('');
  const [errors, setErrors] = useState<FieldErrors>({});
  const [message, setMessage] = useState('');
  const [busy, setBusy] = useState(false);
  usePageTitle('Create account');

  if (user) return <Navigate to="/" replace />;

  function validate(): FieldErrors {
    const found: FieldErrors = {};
    if (!USERNAME.test(username)) found.username = ['Use 3-30 letters, numbers, dots, dashes or underscores.'];
    if (password.length < 8) found.password = ['Use at least 8 characters.'];
    if (confirm !== password) found.confirm = ['Passwords do not match.'];
    return found;
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    const found = validate();
    setErrors(found);
    setMessage('');
    if (Object.keys(found).length) return;
    setBusy(true);
    try {
      const me = await api.register(username, password);
      setUser(me);
      notify(`Account created. Welcome, ${me.username}.`);
      navigate('/profile', { replace: true });
    } catch (err) {
      if (err instanceof ApiError) {
        setErrors(err.fields);
        setMessage(err.message);
      } else {
        setMessage('Registration failed.');
      }
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="section section--num section--narrow" aria-labelledby="register-title">
      <h1 id="register-title" className="section__title"><span aria-hidden="true">00 / </span>Create account</h1>
      <form className="form" onSubmit={submit} noValidate>
        {message && <p className="alert alert--error" role="alert">{message}</p>}
        <Field id="reg-username" label="Username" errors={errors.username} hint="3-30 letters, numbers, dots, dashes or underscores.">
          <input id="reg-username" autoComplete="username" required maxLength={30}
            aria-invalid={Boolean(errors.username)} aria-describedby={describedBy('reg-username', errors.username, true)}
            value={username} onChange={(e) => setUsername(e.target.value)} />
        </Field>
        <Field id="reg-password" label="Password" errors={errors.password} hint="At least 8 characters, not common, not all numbers.">
          <input id="reg-password" type="password" autoComplete="new-password" required maxLength={128}
            aria-invalid={Boolean(errors.password)} aria-describedby={describedBy('reg-password', errors.password, true)}
            value={password} onChange={(e) => setPassword(e.target.value)} />
        </Field>
        <Field id="reg-confirm" label="Confirm password" errors={errors.confirm}>
          <input id="reg-confirm" type="password" autoComplete="new-password" required maxLength={128}
            aria-invalid={Boolean(errors.confirm)} aria-describedby={describedBy('reg-confirm', errors.confirm)}
            value={confirm} onChange={(e) => setConfirm(e.target.value)} />
        </Field>
        <button className="button" type="submit" disabled={busy}>{busy ? 'Creating…' : 'Create account'}</button>
      </form>
      <p className="meta">Already have an account? <Link to="/login">Sign in</Link>.</p>
    </section>
  );
}
