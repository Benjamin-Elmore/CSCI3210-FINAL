import { useState, type FormEvent } from 'react';
import { useSearchParams } from 'react-router';
import { api, auditExportUrl, formatDate } from '../api';
import Loading from '../components/Loading';
import { useLoad } from '../useLoad';
import { usePageTitle } from '../usePageTitle';

const FILTERS = ['actor', 'action', 'allowed', 'from', 'to'] as const;

export default function Audit() {
  const [params, setParams] = useSearchParams();
  const query = params.toString();
  const log = useLoad(() => api.audit(params), query);
  const [actor, setActor] = useState(params.get('actor') ?? '');
  usePageTitle('Audit log');

  const filtered = FILTERS.some((f) => params.get(f));
  const page = log.data?.page ?? 1;
  const pages = log.data?.pages ?? 1;

  function setFilter(name: string, value: string) {
    const next = new URLSearchParams(params);
    if (value) next.set(name, value);
    else next.delete(name);
    if (name !== 'page') next.delete('page');
    setParams(next);
  }

  function submitActor(event: FormEvent) {
    event.preventDefault();
    setFilter('actor', actor.trim());
  }

  function clearAll() {
    setActor('');
    setParams(new URLSearchParams());
  }

  const fieldError = (name: string) => log.error?.fields[name]?.join(' ');

  return (
    <section className="section section--num" aria-labelledby="audit-title">
      <h1 id="audit-title" className="section__title"><span aria-hidden="true">07 / </span>Audit log</h1>
      <p className="section__lede">
        Every sign-in, document view and edit, read-in decision and denied attempt, newest first. Rows cannot be changed or deleted.
      </p>

      <div className="toolbar">
        <form className="search" role="search" onSubmit={submitActor}>
          <label htmlFor="a-actor" className="visually-hidden">Filter by username</label>
          <input id="a-actor" type="search" maxLength={150} placeholder="Username" value={actor}
            onChange={(e) => setActor(e.target.value)} />
          <button className="button" type="submit">Filter</button>
        </form>
        <a className="button button--quiet" href={auditExportUrl(params)} download>Export CSV</a>
      </div>

      <fieldset className="filters">
        <legend className="visually-hidden">Filters</legend>
        <div className="field">
          <label htmlFor="a-action">Action</label>
          <select id="a-action" value={params.get('action') ?? ''} onChange={(e) => setFilter('action', e.target.value)}>
            <option value="">All actions</option>
            {log.data?.actions.map((a) => <option key={a} value={a}>{a}</option>)}
          </select>
        </div>
        <div className="field">
          <label htmlFor="a-allowed">Result</label>
          <select id="a-allowed" value={params.get('allowed') ?? ''} onChange={(e) => setFilter('allowed', e.target.value)}>
            <option value="">All results</option>
            <option value="true">Allowed</option>
            <option value="false">Denied</option>
          </select>
        </div>
        {(['from', 'to'] as const).map((name) => (
          <div key={name} className={fieldError(name) ? 'field field--error' : 'field'}>
            <label htmlFor={`a-${name}`}>{name === 'from' ? 'From' : 'To'}</label>
            <input id={`a-${name}`} type="date" value={params.get(name) ?? ''} onChange={(e) => setFilter(name, e.target.value)}
              aria-invalid={fieldError(name) ? true : undefined}
              aria-describedby={fieldError(name) ? `a-${name}-error` : undefined} />
            {fieldError(name) && <p className="field__error" id={`a-${name}-error`}>{fieldError(name)}</p>}
          </div>
        ))}
        {filtered && <button className="button button--quiet" type="button" onClick={clearAll}>Clear filters</button>}
      </fieldset>

      <div aria-live="polite">
        {log.loading ? <Loading label="Loading audit log" /> : log.error ? (
          <p className="alert alert--error" role="alert">{log.error.message}</p>
        ) : !log.data?.results.length ? (
          <p className="empty">{filtered ? 'No entries match these filters.' : 'The audit log is empty.'}</p>
        ) : (
          <>
            <p className="meta">{log.data.count} entr{log.data.count === 1 ? 'y' : 'ies'}, page {page} of {pages}</p>
            <div className="table-wrap">
              <table className="doc-table stack-table">
                <caption className="visually-hidden">Audit log entries</caption>
                <thead>
                  <tr>
                    <th scope="col">Time</th><th scope="col">Who</th><th scope="col">Action</th>
                    <th scope="col">Target</th><th scope="col">Result</th><th scope="col">IP</th>
                    <th scope="col">Browser</th>
                  </tr>
                </thead>
                <tbody>
                  {log.data.results.map((e) => (
                    <tr key={e.id} className={e.tracked ? 'row--tracked' : undefined}>
                      <td data-label="Time" className="mono">{formatDate(e.created_at)}</td>
                      <td data-label="Who">
                        {e.actor ?? 'anonymous'}
                        {e.tracked && <span className="tag tag--tracked">Test login</span>}
                      </td>
                      <td data-label="Action" className="mono">{e.action}</td>
                      <td data-label="Target" className="mono">{e.target_type ? `${e.target_type} ${e.target_id}` : '—'}</td>
                      <td data-label="Result"><span className={`state state--${e.allowed ? 'active' : 'revoked'}`}>{e.allowed ? 'Allowed' : 'Denied'}</span></td>
                      <td data-label="IP" className="mono">{e.ip ?? '—'}</td>
                      <td data-label="Browser">{e.browser || '—'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {pages > 1 && (
              <nav className="pager" aria-label="Audit log pages">
                <button className="button button--quiet" type="button" disabled={page <= 1}
                  onClick={() => setFilter('page', String(page - 1))}>Previous</button>
                <span className="mono">{page} / {pages}</span>
                <button className="button button--quiet" type="button" disabled={page >= pages}
                  onClick={() => setFilter('page', String(page + 1))}>Next</button>
              </nav>
            )}
          </>
        )}
      </div>
    </section>
  );
}
