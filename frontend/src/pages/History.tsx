import { useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router';
import { ApiError, api, formatDate } from '../api';
import Banner from '../components/Banner';
import ConfirmDialog from '../components/ConfirmDialog';
import Loading from '../components/Loading';
import SafeHtml from '../components/SafeHtml';
import { useToast } from '../components/Toast';
import { useLoad } from '../useLoad';
import { usePageTitle } from '../usePageTitle';
import NotFound from './NotFound';

export default function History() {
  const { id = '', number } = useParams();
  const navigate = useNavigate();
  const doc = useLoad(() => api.document(id), id);
  const list = useLoad(() => api.revisions(id), id);
  const selected = useLoad(() => (number ? api.revision(id, number) : Promise.resolve(null)), `${id}/${number ?? ''}`);
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const notify = useToast();
  usePageTitle(doc.data ? `${doc.data.number} history` : null);

  if (doc.loading || list.loading) return <Loading label="Loading history" />;
  if (doc.error?.status === 404 || list.error?.status === 404) return <NotFound />;
  if (!doc.data || !list.data) {
    return <p className="alert alert--error" role="alert">{doc.error?.message ?? list.error?.message ?? 'Could not load.'}</p>;
  }
  const d = doc.data;
  const rev = selected.data;
  const latest = list.data[0]?.number;

  async function restore() {
    if (!rev) return;
    setBusy(true);
    setError('');
    try {
      const restored = await api.restoreRevision(id, rev.number);
      notify(`Restored revision ${rev.number} as revision ${restored.revision_count}.`);
      navigate(`/documents/${id}`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Restore failed.');
      setConfirming(false);
    } finally {
      setBusy(false);
    }
  }

  return (
    <article className="document" aria-labelledby="history-title">
      <Banner level={d.classification} label={d.classification_label} />
      <div className="page-header">
        <p><Link className="back-link" to={`/documents/${d.id}`}>← {d.number}</Link></p>
        <h1 id="history-title">Revision history</h1>
        <p className="meta">{d.title}</p>
      </div>

      <ol className="revision-list" reversed>
        {list.data.map((r) => (
          <li key={r.number} className={String(r.number) === number ? 'is-current' : undefined}>
            <Link to={`/documents/${d.id}/revisions/${r.number}`}
              aria-current={String(r.number) === number ? 'page' : undefined}>
              <span className="mono">r{r.number}</span> {r.change_note}
            </Link>
            <span className="meta"> {r.author}, {formatDate(r.created_at)}{r.number === latest ? ' (current)' : ''}</span>
          </li>
        ))}
      </ol>

      {number && (
        <section aria-labelledby="rev-title" className="revision">
          {selected.loading ? <Loading label="Loading revision" /> : selected.error ? (
            <p className="alert alert--error" role="alert">
              {selected.error.status === 404 ? `Revision ${number} does not exist.` : selected.error.message}
            </p>
          ) : rev && (
            <>
              <h2 id="rev-title" className="subhead">Revision {rev.number}: {rev.change_note}</h2>
              {error && <p className="alert alert--error" role="alert">{error}</p>}
              {d.can_edit && rev.number !== latest && (
                <button className="button" type="button" onClick={() => setConfirming(true)}>Restore this revision</button>
              )}
              <SafeHtml className="doc-body" html={rev.body_html} />
            </>
          )}
        </section>
      )}
      <Banner level={d.classification} label={d.classification_label} />

      <ConfirmDialog
        open={confirming}
        title={`Restore revision ${rev?.number ?? ''}?`}
        message="Its text becomes a new revision on top of the history. Nothing is deleted."
        confirmLabel="Restore"
        busy={busy}
        onConfirm={restore}
        onCancel={() => setConfirming(false)}
      />
    </article>
  );
}
