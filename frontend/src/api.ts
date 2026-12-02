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
};
