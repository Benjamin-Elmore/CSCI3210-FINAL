import { useState } from 'react';
import { Link } from 'react-router';
import { ApiError, LEVELS, ROLES, api, type AdminUser, type Level, type Role } from '../api';
import { useAuth } from '../auth';
import ConfirmDialog from '../components/ConfirmDialog';
import Field from '../components/Field';
import Loading from '../components/Loading';
import { useToast } from '../components/Toast';
import { useLoad } from '../useLoad';
import { usePageTitle } from '../usePageTitle';

interface Draft {
  role: Role;
  clearance: Level;
  teams: number[];
}

export default function Users() {
  const { user } = useAuth();
  const users = useLoad(() => api.adminUsers(), 'users');
  const teams = useLoad(() => api.teams(), 'teams');
  const [editing, setEditing] = useState<AdminUser | null>(null);
  const [draft, setDraft] = useState<Draft>({ role: 'engineer', clearance: 0, teams: [] });
  const [busy, setBusy] = useState(false);
  const [dialogError, setDialogError] = useState('');
  const notify = useToast();
  usePageTitle('Users');

  if (!user) return null;

  function edit(person: AdminUser) {
    setEditing(person);
    setDraft({ role: person.role, clearance: person.clearance, teams: person.teams.map((t) => t.id) });
    setDialogError('');
  }

  function toggleTeam(id: number, on: boolean) {
    setDraft((d) => ({ ...d, teams: on ? [...d.teams, id] : d.teams.filter((t) => t !== id) }));
  }

  async function save() {
    if (!editing) return;
    setBusy(true);
    setDialogError('');
    try {
      const saved = await api.updateUser(editing.id, draft);
      notify(`Saved ${saved.username}: ${saved.role_label}, ${saved.clearance_label}.`);
      setEditing(null);
      users.reload();
    } catch (err) {
      setDialogError(err instanceof ApiError ? err.message : 'Save failed.');
    } finally {
      setBusy(false);
    }
  }

  // Group team checkboxes by project code ("ARS-SW" -> "ARS").
  const byProject = new Map<string, { id: number; name: string }[]>();
  for (const team of teams.data ?? []) {
    const code = team.name.split('-')[0] ?? team.name;
    byProject.set(code, [...(byProject.get(code) ?? []), team]);
  }

  return (
    <section className="section section--num" aria-labelledby="users-title">
      <h1 id="users-title" className="section__title"><span aria-hidden="true">05 / </span>Users</h1>
      <p className="section__lede">
        Set each person's role, clearance and teams. Read-ins are managed on the <Link to="/read-ins">Read-ins</Link> page.
        You cannot change your own account.
      </p>

      <div aria-live="polite">
        {users.loading ? <Loading label="Loading users" /> : users.error ? (
          <p className="alert alert--error" role="alert">{users.error.message}</p>
        ) : !users.data?.length ? (
          <p className="empty">No users yet.</p>
        ) : (
          <div className="table-wrap">
            <table className="doc-table stack-table">
              <caption className="visually-hidden">Users</caption>
              <thead>
                <tr>
                  <th scope="col">Username</th><th scope="col">Role</th><th scope="col">Clearance</th>
                  <th scope="col">Teams</th><th scope="col">Read into</th><th scope="col"><span className="visually-hidden">Actions</span></th>
                </tr>
              </thead>
              <tbody>
                {users.data.map((u) => (
                  <tr key={u.id}>
                    <th scope="row" data-label="Username">{u.username}{u.is_active ? '' : ' (inactive)'}</th>
                    <td data-label="Role">{u.role_label}</td>
                    <td data-label="Clearance"><span className={`level level--l${u.clearance}`}>{u.clearance_label}</span></td>
                    <td data-label="Teams" className="mono">{u.teams.length ? u.teams.map((t) => t.name).join(', ') : 'None'}</td>
                    <td data-label="Read into" className="mono">{u.read_ins.length ? u.read_ins.join(', ') : 'None'}</td>
                    <td data-label="Actions">
                      {u.id === user.id ? <span className="meta">You</span> : (
                        <button className="button button--quiet" type="button" onClick={() => edit(u)}
                          aria-label={`Edit ${u.username}`}>Edit</button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <ConfirmDialog
        open={editing !== null}
        title={editing ? `Edit ${editing.username}` : ''}
        message="Changes apply on the person's next request. Lowering clearance hides documents above the new level at once."
        confirmLabel="Save"
        busy={busy}
        error={dialogError}
        onConfirm={save}
        onCancel={() => setEditing(null)}
      >
        <div className="form form--dialog">
          <Field id="u-role" label="Role">
            <select id="u-role" value={draft.role} onChange={(e) => setDraft({ ...draft, role: e.target.value as Role })}>
              {ROLES.map((r) => <option key={r.value} value={r.value}>{r.label}</option>)}
            </select>
          </Field>
          <Field id="u-clearance" label="Clearance">
            <select id="u-clearance" value={draft.clearance}
              onChange={(e) => setDraft({ ...draft, clearance: Number(e.target.value) as Level })}>
              {LEVELS.map((l) => <option key={l.value} value={l.value}>{l.label}</option>)}
            </select>
          </Field>
          {teams.error ? <p className="alert alert--error" role="alert">{teams.error.message}</p> : (
            [...byProject.entries()].map(([code, list]) => (
              <fieldset key={code} className="checks">
                <legend>{code} teams</legend>
                {list.map((t) => (
                  <label key={t.id} className="check">
                    <input type="checkbox" checked={draft.teams.includes(t.id)} onChange={(e) => toggleTeam(t.id, e.target.checked)} />
                    {t.name}
                  </label>
                ))}
              </fieldset>
            ))
          )}
        </div>
      </ConfirmDialog>
    </section>
  );
}
