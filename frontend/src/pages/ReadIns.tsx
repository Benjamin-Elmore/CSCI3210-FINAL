import { useState, type FormEvent } from 'react';
import { useSearchParams } from 'react-router';
import { ApiError, api, endOfDay, formatDate, type FieldErrors, type ReadIn, type ReadInAction } from '../api';
import { useAuth } from '../auth';
import ConfirmDialog from '../components/ConfirmDialog';
import Field, { describedBy } from '../components/Field';
import Loading from '../components/Loading';
import { useToast } from '../components/Toast';
import { useLoad } from '../useLoad';
import { usePageTitle } from '../usePageTitle';

type Pending = { action: ReadInAction; item: ReadIn } | null;

const STATUS_OPTIONS = [
  { value: '', label: 'All' },
  { value: 'requested', label: 'Requested' },
  { value: 'active', label: 'Active' },
  { value: 'revoked', label: 'Revoked' },
];

const DIALOG: Record<ReadInAction, { title: string; message: string; confirm: string }> = {
  approve: {
    title: 'Approve read-in',
    message: 'The person will see this project\'s documents up to their clearance, in sections their teams can access.',
    confirm: 'Approve',
  },
  set_expiry: {
    title: 'Set expiry',
    message: 'Access ends at the end of the chosen day. Leave the date blank for no expiry.',
    confirm: 'Save expiry',
  },
  revoke: {
    title: 'Revoke read-in',
    message: 'Access ends now. The record stays in the history; a Lead can request a new read-in later.',
    confirm: 'Revoke',
  },
};

function today(): string {
  const now = new Date();
  return new Date(now.getTime() - now.getTimezoneOffset() * 60_000).toISOString().slice(0, 10);
}

function dayOf(value: string | null): string {
  if (!value) return '';
  const d = new Date(value);
  return new Date(d.getTime() - d.getTimezoneOffset() * 60_000).toISOString().slice(0, 10);
}

export default function ReadIns() {
  const { user } = useAuth();
  const [params, setParams] = useSearchParams();
  const status = params.get('status') ?? '';
  const list = useLoad(() => api.readIns(status), status);
  const isLead = user?.role === 'lead';
  const isOfficer = user?.role === 'security_officer';
  const people = useLoad(() => (isLead ? api.people() : Promise.resolve([])), `people-${isLead}`);
  const ledProjects = isLead ? (user?.read_ins ?? []) : [];

  const [person, setPerson] = useState('');
  const [project, setProject] = useState(ledProjects[0]?.project_code ?? '');
  const [requestErrors, setRequestErrors] = useState<FieldErrors>({});
  const [requestBusy, setRequestBusy] = useState(false);
  const notify = useToast();
  usePageTitle('Read-ins');
  const [error, setError] = useState('');

  const [pending, setPending] = useState<Pending>(null);
  const [expiry, setExpiry] = useState('');
  const [dialogBusy, setDialogBusy] = useState(false);
  const [dialogError, setDialogError] = useState('');

  if (!user) return null;

  async function submitRequest(event: FormEvent) {
    event.preventDefault();
    setRequestBusy(true);
    setRequestErrors({});
    setError('');
    try {
      const created = await api.requestReadIn(person.trim(), project);
      notify(`Requested a ${created.project} read-in for ${created.user}. A Security Officer will review it.`);
      setPerson('');
      list.reload();
    } catch (err) {
      if (err instanceof ApiError) {
        setRequestErrors(err.fields);
        if (!Object.keys(err.fields).length) setError(err.message);
      } else {
        setError('Request failed.');
      }
    } finally {
      setRequestBusy(false);
    }
  }

  function open(action: ReadInAction, item: ReadIn) {
    setPending({ action, item });
    setExpiry(action === 'set_expiry' ? dayOf(item.expires_at) : '');
    setDialogError('');
  }

  async function confirm() {
    if (!pending) return;
    const { action, item } = pending;
    setDialogBusy(true);
    setDialogError('');
    try {
      const updated = await api.updateReadIn(item.id, action, action === 'revoke' ? undefined : endOfDay(expiry));
      const verb = { approve: 'Approved', set_expiry: 'Updated the expiry of', revoke: 'Revoked' }[action];
      notify(`${verb} ${updated.user}'s ${updated.project} read-in.`);
      setError('');
      setPending(null);
      list.reload();
    } catch (err) {
      setDialogError(err instanceof ApiError ? (err.fields.expires_at?.join(' ') ?? err.message) : 'Action failed.');
    } finally {
      setDialogBusy(false);
    }
  }

  function setStatus(value: string) {
    setParams(value ? new URLSearchParams({ status: value }) : new URLSearchParams());
  }

  const rows = list.data ?? [];
  const dialog = pending ? DIALOG[pending.action] : null;
  const dialogTitle = pending && dialog ? `${dialog.title}: ${pending.item.user} / ${pending.item.project}` : '';

  return (
    <section className="section section--num" aria-labelledby="readins-title">
      <h1 id="readins-title" className="section__title"><span aria-hidden="true">04 / </span>Read-ins</h1>
      <p className="section__lede">
        {isOfficer
          ? 'Approve or deny requests from Project Leads, set expiry dates and revoke access. You cannot act on your own read-ins.'
          : 'Request read-ins to the projects you lead. A Security Officer approves or denies each request.'}
      </p>
      {error && <p className="alert alert--error" role="alert">{error}</p>}

      {isLead && (
        <>
          <h2 className="subhead">Request a read-in</h2>
          {ledProjects.length ? (
            <form className="form form--wide" onSubmit={submitRequest} noValidate>
              <div className="form__row">
                <Field id="ri-person" label="Person" errors={requestErrors.username}>
                  <input id="ri-person" list="ri-people" autoComplete="off" required maxLength={150} value={person}
                    aria-invalid={Boolean(requestErrors.username)} aria-describedby={describedBy('ri-person', requestErrors.username)}
                    onChange={(e) => setPerson(e.target.value)} />
                </Field>
                <datalist id="ri-people">
                  {people.data?.filter((name) => name !== user.username).map((name) => <option key={name} value={name} />)}
                </datalist>
                <Field id="ri-project" label="Project" errors={requestErrors.project}>
                  <select id="ri-project" value={project} aria-invalid={Boolean(requestErrors.project)}
                    aria-describedby={describedBy('ri-project', requestErrors.project)} onChange={(e) => setProject(e.target.value)}>
                    {ledProjects.map((p) => <option key={p.project_code} value={p.project_code}>{p.project_code} {p.project_name}</option>)}
                  </select>
                </Field>
              </div>
              <button className="button" type="submit" disabled={requestBusy || !person.trim()}>
                {requestBusy ? 'Requesting…' : 'Request read-in'}
              </button>
            </form>
          ) : (
            <p className="empty">You are not read into a project yet, so there is nothing you can request read-ins for.</p>
          )}
        </>
      )}

      <h2 className="subhead">{isOfficer ? 'All read-ins' : 'Read-ins to your projects'}</h2>
      <div className="filters filters--inline">
        <div className="field">
          <label htmlFor="ri-status">Status</label>
          <select id="ri-status" value={status} onChange={(e) => setStatus(e.target.value)}>
            {STATUS_OPTIONS.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
          </select>
        </div>
      </div>

      <div aria-live="polite">
        {list.loading ? <Loading label="Loading read-ins" /> : list.error ? (
          <p className="alert alert--error" role="alert">{list.error.message}</p>
        ) : !rows.length ? (
          <p className="empty">{status ? `No ${status} read-ins.` : 'No read-ins yet.'}</p>
        ) : (
          <div className="table-wrap">
            <table className="doc-table stack-table">
              <caption className="visually-hidden">Read-ins</caption>
              <thead>
                <tr>
                  <th scope="col">Person</th><th scope="col">Project</th><th scope="col">Status</th>
                  <th scope="col">Requested</th><th scope="col">Approved</th><th scope="col">Expires</th>
                  {isOfficer && <th scope="col"><span className="visually-hidden">Actions</span></th>}
                </tr>
              </thead>
              <tbody>
                {rows.map((r) => (
                  <tr key={r.id}>
                    <th scope="row" data-label="Person">{r.user}</th>
                    <td data-label="Project">{r.project} {r.project_name}</td>
                    <td data-label="Status">
                      <span className={`state state--${r.expired ? 'expired' : r.status}`}>{r.expired ? 'Expired' : r.status_label}</span>
                    </td>
                    <td data-label="Requested"><span>{r.requested_by}<br /><span className="meta mono">{formatDate(r.created_at)}</span></span></td>
                    <td data-label="Approved">
                      {r.approved_by ? <span>{r.approved_by}<br /><span className="meta mono">{r.approved_at && formatDate(r.approved_at)}</span></span> : '—'}
                    </td>
                    <td data-label="Expires" className="mono">
                      {r.status === 'revoked' ? `Revoked ${r.revoked_at ? formatDate(r.revoked_at) : ''}` : r.expires_at ? formatDate(r.expires_at) : 'No expiry'}
                    </td>
                    {isOfficer && (
                      <td data-label="Actions">
                        {r.user === user.username ? (
                          <span className="meta">Your own</span>
                        ) : (
                          <div className="button-row button-row--tight">
                            {r.status === 'requested' && (
                              <>
                                <button className="button" type="button" onClick={() => open('approve', r)}
                                  aria-label={`Approve ${r.user} for ${r.project}`}>Approve</button>
                                <button className="button button--quiet" type="button" onClick={() => open('revoke', r)}
                                  aria-label={`Deny ${r.user} for ${r.project}`}>Deny</button>
                              </>
                            )}
                            {r.status === 'active' && (
                              <>
                                <button className="button button--quiet" type="button" onClick={() => open('set_expiry', r)}
                                  aria-label={`Set expiry for ${r.user} on ${r.project}`}>Expiry</button>
                                <button className="button button--quiet" type="button" onClick={() => open('revoke', r)}
                                  aria-label={`Revoke ${r.user} from ${r.project}`}>Revoke</button>
                              </>
                            )}
                          </div>
                        )}
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <ConfirmDialog
        open={pending !== null}
        title={dialogTitle}
        message={pending?.action === 'revoke' && pending.item.status === 'requested'
          ? 'The request is denied and kept in the history. A Lead can request again later.'
          : (dialog?.message ?? '')}
        confirmLabel={pending?.action === 'revoke' && pending.item.status === 'requested' ? 'Deny' : (dialog?.confirm ?? '')}
        busy={dialogBusy}
        error={dialogError}
        onConfirm={confirm}
        onCancel={() => setPending(null)}
      >
        {pending && pending.action !== 'revoke' && (
          <div className="form form--dialog"><Field id="ri-expiry" label="Expires (optional)" hint="Blank means no expiry.">
            <input id="ri-expiry" type="date" min={today()} value={expiry} aria-describedby="ri-expiry-hint"
              onChange={(e) => setExpiry(e.target.value)} />
          </Field></div>
        )}
      </ConfirmDialog>
    </section>
  );
}
