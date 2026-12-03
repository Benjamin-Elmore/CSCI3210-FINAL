import { useEffect, useState, type FormEvent } from 'react';
import { ApiError, api } from '../api';
import { useAuth } from '../auth';
import Field, { describedBy } from '../components/Field';
import { useToast } from '../components/Toast';
import { usePageTitle } from '../usePageTitle';

const BIO_MAX = 500;

function date(value: string | null): string {
  return value ? new Date(value).toLocaleDateString() : 'No expiry';
}

export default function Profile() {
  const { user, setUser } = useAuth();
  const [bio, setBio] = useState(user?.bio ?? '');
  const notify = useToast();
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  usePageTitle('Profile');
  // Role, clearance, teams and read-ins can change while this tab is open (the Security Officer edits them).
  useEffect(() => {
    api.me().then(setUser).catch(() => {});
  }, [setUser]);
  if (!user) return null;

  async function save(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError('');
    try {
      const me = await api.updateBio(bio);
      setUser(me);
      setBio(me.bio);
      notify('Bio saved.');
    } catch (err) {
      setError(err instanceof ApiError ? (err.fields.bio?.join(' ') ?? err.message) : 'Save failed.');
    } finally {
      setBusy(false);
    }
  }

  const bioErrors = error ? [error] : undefined;

  return (
    <section className="section section--num" aria-labelledby="profile-title">
      <h1 id="profile-title" className="section__title"><span aria-hidden="true">03 / </span>Profile</h1>
      <table className="status-table">
        <caption>Account (set by a Security Officer)</caption>
        <tbody>
          <tr><th scope="row">Username</th><td>{user.username}</td></tr>
          <tr><th scope="row">Role</th><td>{user.role_label}</td></tr>
          <tr><th scope="row">Clearance</th><td>{user.clearance_label}</td></tr>
          <tr><th scope="row">Teams</th><td>{user.teams.length ? user.teams.join(', ') : 'None'}</td></tr>
        </tbody>
      </table>

      <h2 className="subhead">Active read-ins</h2>
      {user.read_ins.length ? (
        <table className="status-table">
          <thead><tr><th scope="col">Project</th><th scope="col">Expires</th></tr></thead>
          <tbody>
            {user.read_ins.map((r) => (
              <tr key={r.project_code}><th scope="row">{r.project_code} {r.project_name}</th><td>{date(r.expires_at)}</td></tr>
            ))}
          </tbody>
        </table>
      ) : (
        <p className="empty">You are not read into any project yet. A Project Lead can request a read-in for you.</p>
      )}

      <h2 className="subhead">Bio</h2>
      <form className="form" onSubmit={save} noValidate>
        <Field id="bio" label="Bio" errors={bioErrors} hint={`${bio.length} / ${BIO_MAX} characters`}>
          <textarea id="bio" rows={4} maxLength={BIO_MAX} value={bio}
            aria-invalid={Boolean(bioErrors)} aria-describedby={describedBy('bio', bioErrors, true)}
            onChange={(e) => setBio(e.target.value)} />
        </Field>
        <button className="button" type="submit" disabled={busy || bio === user.bio}>{busy ? 'Saving…' : 'Save bio'}</button>
      </form>
    </section>
  );
}
