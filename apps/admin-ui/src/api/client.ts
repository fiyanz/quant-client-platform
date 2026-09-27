const BASE_URL = import.meta.env.VITE_API_URL !== undefined 
  ? import.meta.env.VITE_API_URL 
  : (import.meta.env.DEV ? 'http://localhost:8000' : '');

const TOKEN_KEY = 'token';
const LOGIN_PATH = '/login';

export class ApiError extends Error {
  status: number;
  /** Field-level validation errors, keyed by field name, when the API sends them. */
  fieldErrors: Record<string, string>;
  constructor(message: string, status: number, fieldErrors: Record<string, string> = {}) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.fieldErrors = fieldErrors;
  }
}

export function getToken(): string | null {
  const token = localStorage.getItem(TOKEN_KEY);
  // Guard against the string "undefined"/"null" that a bad JSON parse used to
  // persist; sending those as a bearer token produces a confusing 401 loop.
  if (!token || token === 'undefined' || token === 'null' || token.trim() === '') {
    return null;
  }
  return token;
}

export function setToken(token: string): void {
  localStorage.setItem(TOKEN_KEY, token);
}

export function clearToken(): void {
  localStorage.removeItem(TOKEN_KEY);
}

export function isAuthenticated(): boolean {
  return getToken() !== null;
}

/** JSON payload accepted by the API. Narrower than `any` on purpose. */
export type JsonValue =
  | string
  | number
  | boolean
  | null
  | JsonValue[]
  | { [key: string]: JsonValue };

export type Query = Record<string, string | number | boolean | undefined>;

function buildUrl(endpoint: string, query?: Query): string {
  const url = new URL(`${BASE_URL}${endpoint}`, window.location.origin);
  if (query) {
    for (const [key, value] of Object.entries(query)) {
      if (value !== undefined) url.searchParams.set(key, String(value));
    }
  }
  // Keep the path (and query) from the endpoint even when BASE_URL is absolute.
  return `${BASE_URL}${url.pathname}${url.search}`;
}

function parseFieldErrors(payload: unknown): Record<string, string> {
  if (!payload || typeof payload !== 'object') return {};
  const detail = (payload as { detail?: unknown }).detail;
  if (!Array.isArray(detail)) return {};
  const out: Record<string, string> = {};
  for (const item of detail) {
    if (item && typeof item === 'object' && 'loc' in item && 'msg' in item) {
      const entry = item as { loc: unknown[]; msg: string };
      const field = entry.loc[entry.loc.length - 1];
      if (typeof field === 'string') out[field] = entry.msg;
    }
  }
  return out;
}

function errorMessage(payload: unknown, fallback: string): string {
  if (payload && typeof payload === 'object' && 'detail' in payload) {
    const detail = (payload as { detail: unknown }).detail;
    if (typeof detail === 'string') return detail;
    if (Array.isArray(detail) && detail.length > 0) {
      const first = detail[0];
      if (first && typeof first === 'object' && 'msg' in first) {
        return String((first as { msg: unknown }).msg);
      }
    }
  }
  return fallback;
}

async function request<T>(
  endpoint: string,
  options: RequestInit & { query?: Query } = {},
): Promise<T> {
  const { query, ...init } = options;
  const token = getToken();

  const headers: Record<string, string> = {
    ...(init.body ? { 'Content-Type': 'application/json' } : {}),
    ...(init.headers as Record<string, string> | undefined),
  };
  if (token) headers.Authorization = `Bearer ${token}`;

  const response = await fetch(buildUrl(endpoint, query), { ...init, headers });

  if (response.status === 401) {
    clearToken();
    if (window.location.pathname !== LOGIN_PATH) {
      window.location.href = LOGIN_PATH;
    }
    throw new ApiError('Sesi berakhir, silakan masuk kembali.', 401);
  }

  if (!response.ok) {
    const payload = await response.json().catch(() => null);
    throw new ApiError(
      errorMessage(payload, response.statusText || 'Permintaan gagal.'),
      response.status,
      parseFieldErrors(payload),
    );
  }

  if (response.status === 204) return {} as T;
  if (response.headers.get('Content-Length') === '0') return {} as T;
  return (await response.json()) as T;
}

export const api = {
  get: <T>(endpoint: string, options?: RequestInit & { query?: Query }) =>
    request<T>(endpoint, { ...options, method: 'GET' }),
  post: <T>(endpoint: string, data?: JsonValue, options?: RequestInit & { query?: Query }) =>
    request<T>(endpoint, {
      ...options,
      method: 'POST',
      body: JSON.stringify(data ?? {}),
    }),
  put: <T>(endpoint: string, data?: JsonValue, options?: RequestInit & { query?: Query }) =>
    request<T>(endpoint, { ...options, method: 'PUT', body: JSON.stringify(data ?? {}) }),
  patch: <T>(endpoint: string, data?: JsonValue, options?: RequestInit & { query?: Query }) =>
    request<T>(endpoint, { ...options, method: 'PATCH', body: JSON.stringify(data ?? {}) }),
  delete: <T>(endpoint: string, options?: RequestInit & { query?: Query }) =>
    request<T>(endpoint, { ...options, method: 'DELETE' }),
};
