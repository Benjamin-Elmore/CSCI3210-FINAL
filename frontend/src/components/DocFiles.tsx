import { useRef, useState, type FormEvent } from 'react';
import { Link } from 'react-router';
import { ApiError, api, fileContentUrl, formatDate, formatSize, type DocFile } from '../api';
import { useLoad } from '../useLoad';
import ConfirmDialog from './ConfirmDialog';
import Loading from './Loading';
import { useToast } from './Toast';

// The document's file list: preview, download, upload and remove. The API re-checks access on every call.
export default function DocFiles({ docId, onCountChange }: { docId: string; onCountChange?: (n: number) => void }) {
  const list = useLoad(() => api.files(docId), `files-${docId}`);
  const notify = useToast();
  const input = useRef<HTMLInputElement>(null);
  const [chosen, setChosen] = useState<File | null>(null);
  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState('');
  const [removing, setRemoving] = useState<DocFile | null>(null);
  const [busy, setBusy] = useState(false);
  const [removeError, setRemoveError] = useState('');

  const data = list.data;
  const maxMb = data ? Math.round(data.max_bytes / (1024 * 1024)) : 10;

  async function upload(event: FormEvent) {
    event.preventDefault();
    if (!chosen) return;
    if (data && chosen.size > data.max_bytes) {
      setUploadError(`Files must be ${maxMb} MB or smaller.`);
      return;
    }
    setUploading(true);
    setUploadError('');
    try {
      const saved = await api.uploadFile(docId, chosen);
      notify(`Added ${saved.name}.`);
      setChosen(null);
      if (input.current) input.current.value = '';
      list.reload();
      onCountChange?.((data?.files.length ?? 0) + 1);
    } catch (err) {
      setUploadError(err instanceof ApiError ? (err.fields.file?.join(' ') ?? err.message) : 'Upload failed.');
    } finally {
      setUploading(false);
    }
  }

  async function remove() {
    if (!removing) return;
    setBusy(true);
    setRemoveError('');
    try {
      await api.deleteFile(docId, removing.id);
      notify(`Removed ${removing.name}.`);
      setRemoving(null);
      list.reload();
      onCountChange?.(Math.max(0, (data?.files.length ?? 1) - 1));
    } catch (err) {
      setRemoveError(err instanceof ApiError ? err.message : 'Remove failed.');
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="doc-files" aria-labelledby="files-title">
      <h2 id="files-title" className="subhead">Files{data ? ` (${data.files.length})` : ''}</h2>
      <div aria-live="polite">
        {list.loading && !data ? <Loading label="Loading files" /> : list.error ? (
          <p className="alert alert--error" role="alert">{list.error.message}</p>
        ) : !data?.files.length ? (
          <p className="empty">No files yet.{data?.can_upload ? ' Add photos, PDFs, CSV data or source files below.' : ''}</p>
        ) : (
          <div className="table-wrap">
            <table className="doc-table stack-table">
              <caption className="visually-hidden">Files attached to this document</caption>
              <thead>
                <tr>
                  <th scope="col">Name</th><th scope="col">Type</th><th scope="col">Size</th>
                  <th scope="col">Added</th><th scope="col"><span className="visually-hidden">Actions</span></th>
                </tr>
              </thead>
              <tbody>
                {data.files.map((f) => (
                  <tr key={f.id}>
                    <th scope="row" data-label="Name"><Link to={`/documents/${docId}/files/${f.id}`}>{f.name}</Link></th>
                    <td data-label="Type">{f.kind_label}</td>
                    <td data-label="Size" className="mono">{formatSize(f.size)}</td>
                    <td data-label="Added"><span>{f.uploaded_by}<br /><span className="meta mono">{formatDate(f.created_at)}</span></span></td>
                    <td data-label="Actions">
                      <div className="button-row button-row--tight">
                        <a className="button button--quiet" href={fileContentUrl(docId, f.id, true)} download
                          aria-label={`Download ${f.name}`}>Download</a>
                        {f.can_delete && (
                          <button className="button button--quiet" type="button" onClick={() => { setRemoving(f); setRemoveError(''); }}
                            aria-label={`Remove ${f.name}`}>Remove</button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {data?.can_upload && (
        <form className="upload" onSubmit={upload} noValidate>
          <div className={uploadError ? 'field field--error' : 'field'}>
            <label htmlFor="upload-file">Add a file</label>
            <input id="upload-file" ref={input} type="file" accept={data.allowed.join(',')}
              aria-invalid={Boolean(uploadError)} aria-describedby={`upload-file-hint${uploadError ? ' upload-file-error' : ''}`}
              onChange={(e) => { setChosen(e.target.files?.[0] ?? null); setUploadError(''); }} />
            <p className="field__hint" id="upload-file-hint">
              Images, PDF, CSV and text or source files, up to {maxMb} MB. Files get the same access rule as this document.
            </p>
            {uploadError && <p className="field__error" id="upload-file-error">{uploadError}</p>}
          </div>
          <button className="button" type="submit" disabled={!chosen || uploading}>{uploading ? 'Uploading…' : 'Upload'}</button>
        </form>
      )}

      <ConfirmDialog
        open={removing !== null}
        title={`Remove ${removing?.name ?? 'file'}?`}
        message="The file is deleted for everyone. The audit log keeps a record that it existed."
        confirmLabel="Remove"
        busy={busy}
        error={removeError}
        onConfirm={remove}
        onCancel={() => setRemoving(null)}
      />
    </section>
  );
}
