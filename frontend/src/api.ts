// The one place the frontend talks to the API. Session cookie + CSRF header; no tokens in storage.

export type Role = 'engineer' | 'lead' | 'security_officer';
export type Level = 0 | 1 | 2 | 3;

export interface ReadInSummary {
  project_code: string;
  project_name: string;
  approved_at: string | null;
  expires_at: string | null;
}

export interface Me {
  id: number;
  username: string;
  role: Role;
  role_label: string;
  clearance: Level;
  clearance_label: string;
  bio: string;
  read_ins: ReadInSummary[];
  teams: string[];
}

export type DocType = 'SPEC' | 'ICD' | 'TR' | 'DR';
export type DocStatus = 'draft' | 'review' | 'released';

export const LEVELS: readonly { value: Level; label: string }[] = [
  { value: 0, label: 'L0 Public' },
  { value: 1, label: 'L1 Internal' },
  { value: 2, label: 'L2 Restricted' },
  { value: 3, label: 'L3 Compartmented' },
];
export const DOC_TYPES: readonly { value: DocType; label: string }[] = [
  { value: 'SPEC', label: 'Spec' },
  { value: 'ICD', label: 'ICD' },
  { value: 'TR', label: 'Test Report' },
  { value: 'DR', label: 'Design Review' },
];
export const STATUSES: readonly { value: DocStatus; label: string }[] = [
  { value: 'draft', label: 'Draft' },
  { value: 'review', label: 'Review' },
  { value: 'released', label: 'Released' },
];

export interface DocumentSummary {
  id: number;
  number: string;
  title: string;
  project: string;
  section: string;
  section_id: number;
  classification: Level;
  classification_label: string;
  doc_type: DocType;
  doc_type_label: string;
  status: DocStatus;
  status_label: string;
  author: string;
  updated_at: string;
}

export interface DocumentDetail extends DocumentSummary {
  project_name: string;
  body_md: string;
  body_html: string;
  created_at: string;
  revision_count: number;
  can_edit: boolean;
  can_archive: boolean;
}

export interface DocumentInput {
  title: string;
  section: number;
  classification: Level;
  doc_type: DocType;
  status: DocStatus;
  body_md: string;
  change_note?: string;
}

export interface RevisionSummary {
  number: number;
  change_note: string;
  author: string;
  created_at: string;
}

export interface RevisionDetail extends RevisionSummary {
  body_md: string;
  body_html: string;
}

export interface ProjectAccess {
  code: string;
  name: string;
  sections: { id: number; name: string }[];
}

export type FieldErrors = Record<string, string[]>;

export class ApiError extends Error {
  readonly status: number;
  readonly fields: FieldErrors;

  constructor(status: number, message: string, fields: FieldErrors = {}) {
    super(message);
    this.status = status;
    this.fields = fields;
  }
}

function csrfToken(): string {
  const match = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
  return match?.[1] ? decodeURIComponent(match[1]) : '';
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

function toError(status: number, body: unknown): ApiError {
  if (status === 429) return new ApiError(status, 'Too many attempts. Wait a minute and try again.');
  if (!isRecord(body)) return new ApiError(status, `Request failed (${status}).`);
  const fields: FieldErrors = {};
  let message = typeof body.detail === 'string' ? body.detail : '';
  for (const [key, value] of Object.entries(body)) {
    if (key === 'detail') continue;
    const list = Array.isArray(value) ? value.filter((v): v is string => typeof v === 'string') : [];
    if (key === 'non_field_errors') message = list.join(' ');
    else if (list.length) fields[key] = list;
  }
  if (!message) message = Object.keys(fields).length ? 'Check the highlighted fields.' : `Request failed (${status}).`;
  return new ApiError(status, message, fields);
}

type Method = 'GET' | 'POST' | 'PATCH' | 'DELETE';

export async function request<T>(method: Method, path: string, body?: unknown): Promise<T> {
  const headers: Record<string, string> = { Accept: 'application/json' };
  if (method !== 'GET') headers['X-CSRFToken'] = csrfToken();
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  let response: Response;
  try {
    response = await fetch(`/api/${path}`, {
      method,
      headers,
      credentials: 'same-origin',
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiError(0, 'Could not reach the server. Check your connection and try again.');
  }
  const text = await response.text();
  let data: unknown = null;
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = null;
    }
  }
  if (!response.ok) throw toError(response.status, data);
  return data as T;
}

export const api = {
  session: () => request<{ user: Me | null }>('GET', 'auth/session/'),
  me: () => request<Me>('GET', 'me/'),
  updateBio: (bio: string) => request<Me>('PATCH', 'me/', { bio }),
  login: (username: string, password: string) => request<Me>('POST', 'auth/login/', { username, password }),
  register: (username: string, password: string) => request<Me>('POST', 'auth/register/', { username, password }),
  logout: () => request<null>('POST', 'auth/logout/', {}),
  projects: () => request<ProjectAccess[]>('GET', 'projects/'),
  documents: (filters: URLSearchParams) => {
    const query = filters.toString();
    return request<DocumentSummary[]>('GET', `documents/${query ? `?${query}` : ''}`);
  },
  document: (id: string) => request<DocumentDetail>('GET', `documents/${encodeURIComponent(id)}/`),
  createDocument: (input: DocumentInput) => request<DocumentDetail>('POST', 'documents/', input),
  updateDocument: (id: string, input: Partial<DocumentInput>) =>
    request<DocumentDetail>('PATCH', `documents/${encodeURIComponent(id)}/`, input),
  archiveDocument: (id: string) => request<null>('DELETE', `documents/${encodeURIComponent(id)}/`),
  revisions: (id: string) => request<RevisionSummary[]>('GET', `documents/${encodeURIComponent(id)}/revisions/`),
  revision: (id: string, n: string) =>
    request<RevisionDetail>('GET', `documents/${encodeURIComponent(id)}/revisions/${encodeURIComponent(n)}/`),
  restoreRevision: (id: string, n: number) =>
    request<DocumentDetail>('POST', `documents/${encodeURIComponent(id)}/revisions/${n}/restore/`, {}),
};

export function formatDate(value: string): string {
  return new Date(value).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' });
}
