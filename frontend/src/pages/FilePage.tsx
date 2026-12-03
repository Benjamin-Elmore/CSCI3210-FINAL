import { Link, useParams } from 'react-router';
import { api, fileContentUrl, formatDate, formatSize, type DocFile } from '../api';
import Banner from '../components/Banner';
import Loading from '../components/Loading';
import { useLoad } from '../useLoad';
import { usePageTitle } from '../usePageTitle';
import NotFound from './NotFound';

const TEXT_LIMIT = 200_000;
const CSV_ROW_LIMIT = 500;

// Minimal RFC 4180 parser: quoted fields, doubled quotes, commas and newlines inside quotes.
export function parseCsv(text: string): string[][] {
  const rows: string[][] = [];
  let row: string[] = [];
  let field = '';
  let quoted = false;
  for (let i = 0; i < text.length; i++) {
    const ch = text[i];
    if (quoted) {
      if (ch === '"' && text[i + 1] === '"') { field += '"'; i++; }
      else if (ch === '"') quoted = false;
      else field += ch;
    } else if (ch === '"') quoted = true;
    else if (ch === ',') { row.push(field); field = ''; }
    else if (ch === '\n' || ch === '\r') {
      if (ch === '\r' && text[i + 1] === '\n') i++;
      row.push(field); rows.push(row); row = []; field = '';
    } else field += ch;
  }
  if (field || row.length) { row.push(field); rows.push(row); }
  return rows;
}

function TextPreview({ docId, file }: { docId: string; file: DocFile }) {
  const text = useLoad(() => api.fileText(docId, String(file.id)), `text-${file.id}`);
  if (text.loading) return <Loading label="Loading file" />;
  if (text.error || text.data === null) return <p className="alert alert--error" role="alert">{text.error?.message ?? 'Could not load.'}</p>;
  const cut = text.data.length > TEXT_LIMIT;
  const body = cut ? text.data.slice(0, TEXT_LIMIT) : text.data;

  if (file.kind === 'csv') {
    const [header = [], ...rows] = parseCsv(body);
    return (
      <>
        <div className="table-wrap csv-wrap" tabIndex={0} aria-label={`${file.name} table, scrollable`}>
          <table className="doc-table csv-table">
            <caption className="visually-hidden">{file.name}</caption>
            <thead><tr>{header.map((h, i) => <th scope="col" key={i}>{h}</th>)}</tr></thead>
            <tbody>
              {rows.slice(0, CSV_ROW_LIMIT).map((r, i) => (
                <tr key={i}>{r.map((cell, j) => <td key={j} className="mono">{cell}</td>)}</tr>
              ))}
            </tbody>
          </table>
        </div>
        {(rows.length > CSV_ROW_LIMIT || cut) && <p className="meta">Showing the first rows. Download the file for all of it.</p>}
      </>
    );
  }
  return (
    <>
      <pre className="file-text" tabIndex={0} aria-label={`${file.name} contents, scrollable`}><code>{body}</code></pre>
      {cut && <p className="meta">Showing the first {TEXT_LIMIT.toLocaleString()} characters. Download the file for all of it.</p>}
    </>
  );
}

function Preview({ docId, file }: { docId: string; file: DocFile }) {
  const src = fileContentUrl(docId, file.id);
  if (file.kind === 'image') return <img className="file-image" src={src} alt={file.name} />;
  if (file.kind === 'pdf') {
    return (
      <>
        <iframe className="file-pdf" src={src} title={`${file.name} (PDF preview)`} />
        <p className="meta">PDF not showing? <a href={src} target="_blank" rel="noopener">Open it in a new tab</a>.</p>
      </>
    );
  }
  return <TextPreview docId={docId} file={file} />;
}

export default function FilePage() {
  const { id = '', fileId = '' } = useParams();
  const doc = useLoad(() => api.document(id), id);
  const file = useLoad(() => api.file(id, fileId), `${id}/${fileId}`);
  usePageTitle(file.data ? file.data.name : doc.error || file.error ? 'Not found' : null);

  if (doc.loading || file.loading) return <Loading label="Loading file" />;
  if (doc.error?.status === 404 || file.error?.status === 404) return <NotFound />;
  if (!doc.data || !file.data) {
    return <p className="alert alert--error" role="alert">{doc.error?.message ?? file.error?.message ?? 'Could not load.'}</p>;
  }
  const d = doc.data;
  const f = file.data;

  return (
    <article className="document" aria-labelledby="file-title">
      <Banner level={d.classification} label={d.classification_label} />
      <div className="page-header">
        <p><Link className="back-link" to={`/documents/${d.id}`}>← {d.number}</Link></p>
        <p className="eyebrow mono">{d.number} / Files</p>
        <h1 id="file-title" className="file-title">{f.name}</h1>
        <p className="meta">{f.kind_label}, {formatSize(f.size)}. Added by {f.uploaded_by}, {formatDate(f.created_at)}.</p>
      </div>
      <div className="button-row">
        <a className="button" href={fileContentUrl(d.id, f.id, true)} download>Download</a>
      </div>
      <div className="file-preview">
        <Preview docId={id} file={f} />
      </div>
      <Banner level={d.classification} label={d.classification_label} />
    </article>
  );
}
