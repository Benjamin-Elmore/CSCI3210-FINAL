import { useEffect, useState, type FormEvent } from 'react';
import { Link, useNavigate, useParams } from 'react-router';
import {
  ApiError, DOC_TYPES, LEVELS, STATUSES, api,
  type DocStatus, type DocType, type DocumentDetail, type DocumentInput, type FieldErrors, type Level, type ProjectAccess,
} from '../api';
import { useAuth } from '../auth';
import Field, { describedBy } from '../components/Field';
import Loading from '../components/Loading';
import { useToast } from '../components/Toast';
import { usePageTitle } from '../usePageTitle';
import NotFound from './NotFound';

interface Draft {
  title: string;
  section: string;
  classification: string;
  doc_type: DocType;
  status: DocStatus;
  body_md: string;
  change_note: string;
}

const EMPTY: Draft = { title: '', section: '', classification: '0', doc_type: 'SPEC', status: 'draft', body_md: '', change_note: '' };
const BODY_MAX = 50_000;

function fromDoc(doc: DocumentDetail): Draft {
  return {
    title: doc.title, section: String(doc.section_id), classification: String(doc.classification),
    doc_type: doc.doc_type, status: doc.status, body_md: doc.body_md, change_note: '',
  };
}

export default function DocumentForm() {
  const { id } = useParams();
  const editing = id !== undefined;
  const { user } = useAuth();
  const navigate = useNavigate();
  const [projects, setProjects] = useState<ProjectAccess[] | null>(null);
  const [doc, setDoc] = useState<DocumentDetail | null>(null);
  const [draft, setDraft] = useState<Draft>(EMPTY);
  const [loadError, setLoadError] = useState<ApiError | null>(null);
  const [errors, setErrors] = useState<FieldErrors>({});
  const [message, setMessage] = useState('');
  const [busy, setBusy] = useState(false);
  const notify = useToast();
  usePageTitle(editing ? (doc ? `Edit ${doc.number}` : 'Edit document') : 'New document');

  useEffect(() => {
    let current = true;
    Promise.all([api.projects(), editing ? api.document(id) : Promise.resolve(null)])
      .then(([p, d]) => {
        if (!current) return;
        setProjects(p);
        setDoc(d);
        if (d) setDraft(fromDoc(d));
      })
      .catch((err: unknown) => {
        if (current) setLoadError(err instanceof ApiError ? err : new ApiError(0, 'Could not load.'));
      });
    return () => { current = false; };
  }, [editing, id]);

  if (loadError?.status === 404) return <NotFound />;
  if (loadError) return <p className="alert alert--error" role="alert">{loadError.message}</p>;
  if (!projects || (editing && !doc) || !user) return <Loading />;
  if (doc && !doc.can_edit) {
    return (
      <section className="section section--page">
        <h1>Read only</h1>
        <p className="meta">Editing {doc.number} needs access to its section. <Link to={`/documents/${doc.id}`}>Back to the document</Link>.</p>
      </section>
    );
  }

  // Edits can move a document between sections of its own project only.
  const choices = doc ? projects.filter((p) => p.code === doc.project) : projects;
  const levels = LEVELS.filter((l) => l.value <= user.clearance);
  const set = (field: keyof Draft) => (e: { target: { value: string } }) =>
    setDraft((d) => ({ ...d, [field]: e.target.value }));

  function validate(): FieldErrors {
    const found: FieldErrors = {};
    if (!draft.title.trim()) found.title = ['Give the document a title.'];
    if (!draft.section) found.section = ['Choose a section.'];
    if (!draft.body_md.trim()) found.body_md = ['The body cannot be empty.'];
    if (editing && !draft.change_note.trim()) found.change_note = ['Describe what changed.'];
    return found;
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    const found = validate();
    setErrors(found);
    setMessage('');
    if (Object.keys(found).length) {
      setMessage('Check the highlighted fields.');
      return;
    }
    const input: DocumentInput = {
      title: draft.title.trim(),
      section: Number(draft.section),
      classification: Number(draft.classification) as Level,
      doc_type: draft.doc_type,
      status: draft.status,
      body_md: draft.body_md,
    };
    if (draft.change_note.trim()) input.change_note = draft.change_note.trim();
    setBusy(true);
    try {
      const saved = editing ? await api.updateDocument(id, input) : await api.createDocument(input);
      notify(editing ? `Saved revision ${saved.revision_count} of ${saved.number}.` : `Created ${saved.number}.`);
      navigate(`/documents/${saved.id}`);
    } catch (err) {
      if (err instanceof ApiError) {
        setErrors(err.fields);
        setMessage(err.message);
      } else {
        setMessage('Save failed.');
      }
    } finally {
      setBusy(false);
    }
  }

  if (!choices.some((p) => p.sections.length)) {
    return (
      <section className="section section--page">
        <h1>New document</h1>
        <p className="empty">You need a read-in to a project and access to one of its sections before you can create documents.</p>
      </section>
    );
  }

  const title = doc ? `Edit ${doc.number}` : 'New document';
  return (
    <section className="section section--num" aria-labelledby="form-title">
      <p><Link className="back-link" to={doc ? `/documents/${doc.id}` : '/'}>← {doc ? doc.number : 'Library'}</Link></p>
      <h1 id="form-title" className="section__title"><span aria-hidden="true">02 / </span>{title}</h1>
      <form className="form form--wide" onSubmit={submit} noValidate>
        {message && <p className="alert alert--error" role="alert">{message}</p>}
        <Field id="d-title" label="Title" errors={errors.title}>
          <input id="d-title" required maxLength={120} value={draft.title} onChange={set('title')}
            aria-invalid={Boolean(errors.title)} aria-describedby={describedBy('d-title', errors.title)} />
        </Field>
        <div className="form__row">
          <Field id="d-section" label="Section" errors={errors.section}>
            <select id="d-section" required value={draft.section} onChange={set('section')}
              aria-invalid={Boolean(errors.section)} aria-describedby={describedBy('d-section', errors.section)}>
              <option value="">Choose a section</option>
              {choices.map((p) => (
                <optgroup key={p.code} label={`${p.code} ${p.name}`}>
                  {p.sections.map((s) => <option key={s.id} value={s.id}>{p.code} / {s.name}</option>)}
                </optgroup>
              ))}
            </select>
          </Field>
          <Field id="d-level" label="Classification" errors={errors.classification} hint={`Up to your clearance, L${user.clearance}.`}>
            <select id="d-level" value={draft.classification} onChange={set('classification')}
              aria-invalid={Boolean(errors.classification)} aria-describedby={describedBy('d-level', errors.classification, true)}>
              {levels.map((l) => <option key={l.value} value={l.value}>{l.label}</option>)}
            </select>
          </Field>
          <Field id="d-type" label="Type" errors={errors.doc_type}>
            <select id="d-type" value={draft.doc_type} onChange={set('doc_type')}>
              {DOC_TYPES.map((t) => <option key={t.value} value={t.value}>{t.label}</option>)}
            </select>
          </Field>
          <Field id="d-status" label="Status" errors={errors.status}>
            <select id="d-status" value={draft.status} onChange={set('status')}>
              {STATUSES.map((s) => <option key={s.value} value={s.value}>{s.label}</option>)}
            </select>
          </Field>
        </div>
        <Field id="d-body" label="Body (Markdown)" errors={errors.body_md}
          hint={`${draft.body_md.length.toLocaleString()} / ${BODY_MAX.toLocaleString()} characters. Headings, lists, tables, code and links; raw HTML is removed.`}>
          <textarea id="d-body" className="field__code" rows={16} maxLength={BODY_MAX} value={draft.body_md} onChange={set('body_md')}
            aria-invalid={Boolean(errors.body_md)} aria-describedby={describedBy('d-body', errors.body_md, true)} />
        </Field>
        <Field id="d-note" label={editing ? 'Change note' : 'Change note (optional)'} errors={errors.change_note}
          hint={editing ? 'Saved with the new revision.' : 'Defaults to "Initial draft".'}>
          <input id="d-note" maxLength={200} value={draft.change_note} onChange={set('change_note')} required={editing}
            aria-invalid={Boolean(errors.change_note)} aria-describedby={describedBy('d-note', errors.change_note, true)} />
        </Field>
        <div className="button-row">
          <button className="button" type="submit" disabled={busy}>
            {busy ? 'Saving…' : editing ? 'Save new revision' : 'Create document'}
          </button>
          <Link className="button button--quiet" to={doc ? `/documents/${doc.id}` : '/'}>Cancel</Link>
        </div>
      </form>
    </section>
  );
}
