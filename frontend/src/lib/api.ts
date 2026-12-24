function normalizeApiBase(rawBase?: string) {
  if (!rawBase) {
    return '/api'
  }

  const trimmed = rawBase.trim().replace(/\/$/, '')
  if (trimmed === '/api' || trimmed.endsWith('/api')) {
    return trimmed
  }

  return `${trimmed}/api`
}

// Vite exposes VITE_* variables; retain the old name as a compatibility fallback.
const API_BASE = normalizeApiBase(import.meta.env.VITE_BACKEND_URL || import.meta.env.REACT_APP_BACKEND_URL || 'https://taha-marketing-brain-api-test.onrender.com')

type RequestOptions = {
  method?: 'GET' | 'POST' | 'PUT' | 'DELETE'
  body?: unknown
}

export async function apiRequest<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, {
    method: options.method ?? 'GET',
    headers: {
      'Content-Type': 'application/json',
      ...(sessionStorage.getItem('taha_access_token') ? { Authorization: `Bearer ${sessionStorage.getItem('taha_access_token')}` } : {}),
    },
    body: options.body ? JSON.stringify(options.body) : undefined,
  })

  if (!response.ok) {
    let message = 'حدث خطأ أثناء الاتصال بالخدمة.'
    try {
      const errorBody = await response.json()
      message = errorBody.detail || errorBody.message || message
    } catch {
      message = response.statusText || message
    }
    throw new Error(message)
  }

  if (response.status === 204) {
    return undefined as T
  }

  return response.json() as Promise<T>
}

export const api = {
  get: <T,>(path: string) => apiRequest<T>(path),
  post: <T,>(path: string, body: unknown) => apiRequest<T>(path, { method: 'POST', body }),
  put: <T,>(path: string, body: unknown) => apiRequest<T>(path, { method: 'PUT', body }),
  delete: <T,>(path: string) => apiRequest<T>(path, { method: 'DELETE' }),
}

export { API_BASE }