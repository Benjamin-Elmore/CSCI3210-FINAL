import { useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router';
import { ApiError, api, formatDate } from '../api';
import Banner from '../components/Banner';
import ConfirmDialog from '../components/ConfirmDialog';
import DocFiles from '../components/DocFiles';
import Loading from '../components/Loading';
import SafeHtml from '../components/SafeHtml';
import { useToast } from '../components/Toast';
import { useLoad } from '../useLoad';
import { usePageTitle } from '../usePageTitle';
import NotFound from './NotFound';

export default function DocumentPage() {
  const { id = '' } = useParams();
  const navigate = useNavigate();
  const { data: doc, error, loading } = useLoad(() => api.document(id), id);
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState('');
  const notify = useToast();
  usePageTitle(doc ? doc.number : error ? 'Not found' : null);

  if (loading) return <Loading label="Loading document" />;
  if (error?.status === 404) return <NotFound />;
  if (error || !doc) return <p className="alert alert--error" role="alert">{error?.message ?? 'Could not load.'}</p>;

  async function archive() {
    setBusy(true);
    setActionError('');
    try {
      await api.archiveDocument(id);
      notify(`${doc?.number ?? 'Document'} archived.`);
      navigate('/');
    } catch (err) {
      setActionError(err instanceof ApiError ? err.message : 'Archive failed.');
      setConfirming(false);
    } finally {
      setBusy(false);
    }
  }

  return (
    <article className="document" aria-labelledby="doc-title">
      <Banner level={doc.classification} label={doc.classification_label} />
      <div className="page-header">
        <p><Link className="back-link" to="/">← Library</Link></p>
        <p className="eyebrow mono">{doc.number}</p>
        <h1 id="doc-title">{doc.title}</h1>
      </div>
      <table className="status-table">
        <caption>Document details</caption>
        <tbody>
          <tr><th scope="row">Project / section</th><td>{doc.project} {doc.project_name} / {doc.section}</td></tr>
          <tr><th scope="row">Type / status</th><td>{doc.doc_type_label} / {doc.status_label}</td></tr>
          <tr><th scope="row">Author</th><td>{doc.author}</td></tr>
          <tr><th scope="row">Updated</th><td>{formatDate(doc.updated_at)} (revision {doc.revision_count})</td></tr>
        </tbody>
      </table>

      {actionError && <p className="alert alert--error" role="alert">{actionError}</p>}
      <div className="button-row">
        {doc.can_edit && <Link className="button" to={`/documents/${doc.id}/edit`}>Edit</Link>}
        <Link className="button button--quiet" to={`/documents/${doc.id}/revisions`}>History ({doc.revision_count})</Link>
        {doc.can_archive && (
          <button className="button button--quiet" type="button" onClick={() => setConfirming(true)}>Archive</button>
        )}
      </div>
      {!doc.can_edit && (
        <p className="meta">Read only: editing needs access to the {doc.section} section.</p>
      )}

      <SafeHtml className="doc-body" html={doc.body_html} />
      <DocFiles docId={id} />
      <Banner level={doc.classification} label={doc.classification_label} />

      <ConfirmDialog
        open={confirming}
        title={`Archive ${doc.number}?`}
        message="Archived documents disappear from the library for everyone. This cannot be undone in the app."
        confirmLabel="Archive"
        busy={busy}
        onConfirm={archive}
        onCancel={() => setConfirming(false)}
      />
    </article>
  );
}
