import { useState, type FormEvent } from 'react';
import { Link, useLocation, useSearchParams } from 'react-router';
import { DOC_TYPES, LEVELS, STATUSES, api, formatDate } from '../api';
import Loading from '../components/Loading';
import { useLoad } from '../useLoad';

const FILTERS = ['project', 'section', 'level', 'type', 'status'] as const;

function notice(state: unknown): string {
  return typeof state === 'object' && state !== null && 'notice' in state && typeof state.notice === 'string'
    ? state.notice
    : '';
}

export default function Library() {
  const [params, setParams] = useSearchParams();
  const location = useLocation();
  const query = params.toString();
  const docs = useLoad(() => api.documents(params), query);
  const projects = useLoad(() => api.projects(), 'projects');
  const [search, setSearch] = useState(params.get('q') ?? '');

  const filtered = FILTERS.some((f) => params.get(f)) || Boolean(params.get('q'));
  const project = params.get('project') ?? '';
  const sections = projects.data?.find((p) => p.code === project)?.sections ?? [];
  const canCreate = (projects.data ?? []).some((p) => p.sections.length > 0);

  function setFilter(name: string, value: string) {
    const next = new URLSearchParams(params);
    if (value) next.set(name, value);
    else next.delete(name);
    if (name === 'project') next.delete('section');
    setParams(next);
  }

  function submitSearch(event: FormEvent) {
    event.preventDefault();
    setFilter('q', search.trim());
  }

  function clearAll() {
    setSearch('');
    setParams(new URLSearchParams());
  }

  return (
    <section className="section section--num" aria-labelledby="library-title">
      <h1 id="library-title" className="section__title"><span aria-hidden="true">01 / </span>Library</h1>
      <p className="section__lede">Documents you are cleared for and read into. Search covers title, number and body.</p>
      {notice(location.state) && <p className="alert alert--ok" role="status">{notice(location.state)}</p>}

      <div className="toolbar">
        <form className="search" role="search" onSubmit={submitSearch}>
          <label htmlFor="q" className="visually-hidden">Search documents</label>
          <input id="q" type="search" maxLength={100} placeholder="Search title, number or text"
            value={search} onChange={(e) => setSearch(e.target.value)} />
          <button className="button" type="submit">Search</button>
        </form>
        {canCreate && <Link className="button button--quiet" to="/documents/new">New document</Link>}
      </div>

      <fieldset className="filters">
        <legend className="visually-hidden">Filters</legend>
        <div className="field">
          <label htmlFor="f-project">Project</label>
          <select id="f-project" value={project} onChange={(e) => setFilter('project', e.target.value)}>
            <option value="">All projects</option>
            {projects.data?.map((p) => <option key={p.code} value={p.code}>{p.code} {p.name}</option>)}
          </select>
        </div>
        <div className="field">
          <label htmlFor="f-section">Section</label>
          <select id="f-section" value={params.get('section') ?? ''} disabled={!project}
            onChange={(e) => setFilter('section', e.target.value)}>
            <option value="">{project ? 'All sections' : 'Pick a project first'}</option>
            {sections.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
          </select>
        </div>
        <div className="field">
          <label htmlFor="f-level">Classification</label>
          <select id="f-level" value={params.get('level') ?? ''} onChange={(e) => setFilter('level', e.target.value)}>
            <option value="">All levels</option>
            {LEVELS.map((l) => <option key={l.value} value={l.value}>{l.label}</option>)}
          </select>
        </div>
        <div className="field">
          <label htmlFor="f-type">Type</label>
          <select id="f-type" value={params.get('type') ?? ''} onChange={(e) => setFilter('type', e.target.value)}>
            <option value="">All types</option>
            {DOC_TYPES.map((t) => <option key={t.value} value={t.value}>{t.label}</option>)}
          </select>
        </div>
        <div className="field">
          <label htmlFor="f-status">Status</label>
          <select id="f-status" value={params.get('status') ?? ''} onChange={(e) => setFilter('status', e.target.value)}>
            <option value="">All statuses</option>
            {STATUSES.map((s) => <option key={s.value} value={s.value}>{s.label}</option>)}
          </select>
        </div>
        {filtered && <button className="button button--quiet" type="button" onClick={clearAll}>Clear filters</button>}
      </fieldset>

      <div aria-live="polite">
        {docs.loading ? <Loading label="Loading documents" /> : docs.error ? (
          <p className="alert alert--error" role="alert">{docs.error.message}</p>
        ) : !docs.data?.length ? (
          <p className="empty">
            {filtered ? 'No documents match these filters.' : "No documents you're read into yet."}
          </p>
        ) : (
          <>
            <p className="meta">{docs.data.length} document{docs.data.length === 1 ? '' : 's'}</p>
            <div className="table-wrap">
              <table className="doc-table">
                <thead>
                  <tr>
                    <th scope="col">Number</th><th scope="col">Title</th><th scope="col">Section</th>
                    <th scope="col">Level</th><th scope="col">Type</th><th scope="col">Status</th><th scope="col">Updated</th>
                  </tr>
                </thead>
                <tbody>
                  {docs.data.map((d) => (
                    <tr key={d.id}>
                      <td className="mono">{d.number}</td>
                      <td><Link to={`/documents/${d.id}`}>{d.title}</Link></td>
                      <td>{d.project} / {d.section}</td>
                      <td><span className={`level level--l${d.classification}`}>{d.classification_label}</span></td>
                      <td>{d.doc_type_label}</td>
                      <td>{d.status_label}</td>
                      <td className="mono">{formatDate(d.updated_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        )}
      </div>
    </section>
  );
}
