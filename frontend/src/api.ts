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
  can_view_metrics: boolean;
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
  file_count: number;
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

export type ReadInStatus = 'requested' | 'active' | 'revoked';

export interface ReadIn {
  id: number;
  user: string;
  project: string;
  project_name: string;
  status: ReadInStatus;
  status_label: string;
  expired: boolean;
  requested_by: string;
  approved_by: string | null;
  created_at: string;
  approved_at: string | null;
  expires_at: string | null;
  revoked_at: string | null;
}

export type ReadInAction = 'approve' | 'revoke' | 'set_expiry';

export interface TeamRef {
  id: number;
  name: string;
}

export interface AdminUser {
  id: number;
  username: string;
  role: Role;
  role_label: string;
  clearance: Level;
  clearance_label: string;
  is_active: boolean;
  teams: TeamRef[];
  read_ins: string[];
  date_joined: string;
}

export interface AdminUserInput {
  role?: Role;
  clearance?: Level;
  teams?: number[];
}

export const ROLES: readonly { value: Role; label: string }[] = [
  { value: 'engineer', label: 'Engineer' },
  { value: 'lead', label: 'Project Lead' },
  { value: 'security_officer', label: 'Security Officer' },
];

export interface AuditEntry {
  id: number;
  created_at: string;
  actor: string | null;
  action: string;
  target_type: string;
  target_id: string;
  allowed: boolean;
  ip: string | null;
}

export interface AuditPage {
  count: number;
  page: number;
  pages: number;
  actions: string[];
  results: AuditEntry[];
}

export interface CountRow<T> { value: T; label: string; count: number }

export interface Stats {
  days: number;
  windows: number[];
  accounts: {
    total: number;
    active: number;
    inactive: number;
    new_in_window: number;
    signed_in_7d: number;
    signed_in_30d: number;
    never_signed_in: number;
    by_role: CountRow<Role>[];
    by_clearance: CountRow<number>[];
  };
  activity: {
    logins: number;
    failed_logins: number;
    registrations: number;
    unique_users: number;
    daily: { date: string; logins: number; failed: number; registrations: number }[];
  };
  recent: { username: string | null; action: string; created_at: string }[];
}

export type FileKind = 'image' | 'pdf' | 'text' | 'csv';

export interface DocFile {
  id: number;
  name: string;
  kind: FileKind;
  kind_label: string;
  size: number;
  uploaded_by: string;
  created_at: string;
  can_delete: boolean;
  /** Signed 10-minute link to the bytes (an <img>/<iframe> can't send the sign-in header). */
  content_url: string;
}

export interface FileList {
  files: DocFile[];
  can_upload: boolean;
  allowed: string[];
  max_bytes: number;
}

export type FieldErrors = Record<string, string[]>;

interface SignedIn {
  token: string;
  user: Me;
}

export class ApiError extends Error {
  readonly status: number;
  readonly fields: FieldErrors;

  constructor(status: number, message: string, fields: FieldErrors = {}) {
    super(message);
    this.status = status;
    this.fields = fields;
  }
}

// Where the API lives. Empty = this same site (python run.py); the GitHub Pages build sets the Render URL.
const API_ORIGIN = (import.meta.env.VITE_BACKEND_ORIGIN ?? '').replace(/\/$/, '');

/** Full URL for an API path the server gave us (e.g. a file's content_url). */
export function apiUrl(path: string): string {
  return `${API_ORIGIN}${path}`;
}

// Sign-in token. Kept in localStorage so it survives a reload; sent only in the Authorization header, which
// a page on another site can't make the browser add (so no CSRF token is needed). Expires on the server.
const TOKEN_KEY = 'compartment.token';

function getToken(): string {
  try {
    return localStorage.getItem(TOKEN_KEY) ?? '';
  } catch {
    return '';
  }
}

function setToken(token: string | null) {
  try {
    if (token) localStorage.setItem(TOKEN_KEY, token);
    else localStorage.removeItem(TOKEN_KEY);
  } catch {
    // Storage blocked (private mode): the sign-in lasts until the page is closed.
  }
  memoryToken = token ?? '';
}

let memoryToken = '';

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

// Plain-words fallback when the server sent no message of its own.
function statusMessage(status: number): string {
  if (status >= 500) return 'The server hit a problem. Try again in a moment.';
  if (status === 403) return "You don't have access to this.";
  if (status === 404) return 'Not found. It may have been archived, or you may not have access.';
  return 'Something went wrong. Try again.';
}

let signedOutHandler: (() => void) | null = null;

/** AuthProvider registers this so an expired session signs the user out everywhere. */
export function onSignedOut(handler: (() => void) | null) {
  signedOutHandler = handler;
}

function toError(status: number, body: unknown): ApiError {
  if (status === 429) return new ApiError(status, 'Too many attempts. Wait a minute and try again.');
  if (status === 401) {
    // Missing, expired or revoked token: forget it and sign out everywhere.
    setToken(null);
    signedOutHandler?.();
    return new ApiError(status, 'Your session ended. Sign in again.');
  }
  if (!isRecord(body)) return new ApiError(status, statusMessage(status));
  const fields: FieldErrors = {};
  let message = typeof body.detail === 'string' ? body.detail : '';
  for (const [key, value] of Object.entries(body)) {
    if (key === 'detail') continue;
    const list = Array.isArray(value) ? value.filter((v): v is string => typeof v === 'string') : [];
    if (key === 'non_field_errors') message = list.join(' ');
    else if (list.length) fields[key] = list;
  }
  if (!message) message = Object.keys(fields).length ? 'Check the highlighted fields.' : statusMessage(status);
  return new ApiError(status, message, fields);
}

type Method = 'GET' | 'POST' | 'PATCH' | 'DELETE';

export async function request<T>(method: Method, path: string, body?: unknown): Promise<T> {
  const headers: Record<string, string> = { Accept: 'application/json' };
  const token = getToken() || memoryToken;
  if (token) headers.Authorization = `Bearer ${token}`;
  // FormData (file uploads) sets its own multipart Content-Type with the boundary.
  const isForm = body instanceof FormData;
  if (body !== undefined && !isForm) headers['Content-Type'] = 'application/json';
  let response: Response;
  try {
    response = await fetch(apiUrl(`/api/${path}`), {
      method,
      headers,
      credentials: 'omit',
      body: body === undefined ? undefined : isForm ? body : JSON.stringify(body),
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
  session: async () => {
    // No token: nobody is signed in. Still asks, so a sleeping free-plan server starts waking up.
    if (!getToken() && !memoryToken) {
      await request<{ user: Me | null }>('GET', 'auth/session/').catch(() => null);
      return { user: null };
    }
    return request<{ user: Me | null }>('GET', 'auth/session/');
  },
  me: () => request<Me>('GET', 'me/'),
  updateBio: (bio: string) => request<Me>('PATCH', 'me/', { bio }),
  login: async (username: string, password: string) => {
    const result = await request<SignedIn>('POST', 'auth/login/', { username, password });
    setToken(result.token);
    return result.user;
  },
  register: async (username: string, password: string) => {
    const result = await request<SignedIn>('POST', 'auth/register/', { username, password });
    setToken(result.token);
    return result.user;
  },
  logout: async () => {
    try {
      await request<null>('POST', 'auth/logout/', {});
    } finally {
      setToken(null);
    }
  },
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
  files: (id: string) => request<FileList>('GET', `documents/${encodeURIComponent(id)}/files/`),
  file: (id: string, fileId: string) =>
    request<DocFile>('GET', `documents/${encodeURIComponent(id)}/files/${encodeURIComponent(fileId)}/`),
  uploadFile: (id: string, file: File) => {
    const form = new FormData();
    form.append('file', file);
    return request<DocFile>('POST', `documents/${encodeURIComponent(id)}/files/`, form);
  },
  deleteFile: (id: string, fileId: number) =>
    request<null>('DELETE', `documents/${encodeURIComponent(id)}/files/${fileId}/`),
  fileText: async (file: DocFile): Promise<string> => {
    const response = await fetch(fileUrl(file), { credentials: 'omit' });
    if (!response.ok) throw new ApiError(response.status, `Could not load the file. ${statusMessage(response.status)}`);
    return response.text();
  },
  readIns: (status: string) => request<ReadIn[]>('GET', `read-ins/${status ? `?status=${encodeURIComponent(status)}` : ''}`),
  requestReadIn: (username: string, project: string) => request<ReadIn>('POST', 'read-ins/', { username, project }),
  updateReadIn: (id: number, action: ReadInAction, expiresAt?: string | null) =>
    request<ReadIn>('PATCH', `read-ins/${id}/`, expiresAt === undefined ? { action } : { action, expires_at: expiresAt }),
  people: () => request<string[]>('GET', 'people/'),
  adminUsers: () => request<AdminUser[]>('GET', 'admin/users/'),
  updateUser: (id: number, input: AdminUserInput) => request<AdminUser>('PATCH', `admin/users/${id}/`, input),
  teams: () => request<TeamRef[]>('GET', 'admin/teams/'),
  stats: (days: number) => request<Stats>('GET', `admin/stats/?days=${days}`),
  audit: (filters: URLSearchParams) => {
    const query = filters.toString();
    return request<AuditPage>('GET', `admin/audit/${query ? `?${query}` : ''}`);
  },
};

/** The file's signed link on the API host; download=true asks the server to send it as an attachment. */
export function fileUrl(file: DocFile, download = false): string {
  const url = apiUrl(file.content_url);
  return download ? `${url}&download=1` : url;
}

export function formatSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

// Plain link target (not fetch) so the browser downloads the file with the session cookie.
export function auditExportUrl(filters: URLSearchParams): string {
  const next = new URLSearchParams(filters);
  next.delete('page');
  const query = next.toString();
  return `/api/admin/audit/export.csv${query ? `?${query}` : ''}`;
}

// A date input's day, as the end of that day in the user's time zone.
export function endOfDay(day: string): string | null {
  return day ? new Date(`${day}T23:59:59`).toISOString() : null;
}

export function formatDate(value: string): string {
  return new Date(value).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' });
}
