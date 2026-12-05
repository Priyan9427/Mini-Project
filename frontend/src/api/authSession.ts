export interface AuthCredentials {
  apiKey: string;
  tenantId?: string;
}

const SESSION_KEY = 'oceanx_session_credentials';

let memoryCredentials: AuthCredentials | null = null;
// Monotonic session generation: incremented on every credential change so that
// cached query data from a previous account can never be addressed by the next.
let authEpoch = 0;
const listeners = new Set<() => void>();

export function getAuthEpoch(): number {
  return authEpoch;
}

function notifyListeners(): void {
  listeners.forEach((cb) => cb());
}

function getSessionStorageSafe(): Storage | null {
  try {
    if (typeof window !== 'undefined' && window.sessionStorage) {
      return window.sessionStorage;
    }
  } catch {
    return null;
  }
  return null;
}

export function getAuthCredentials(): AuthCredentials | null {
  if (memoryCredentials) {
    return memoryCredentials;
  }
  const storage = getSessionStorageSafe();
  if (!storage) {
    return null;
  }
  const raw = storage.getItem(SESSION_KEY);
  if (!raw) {
    return null;
  }
  try {
    const parsed = JSON.parse(raw) as unknown;
    if (
      parsed &&
      typeof parsed === 'object' &&
      'apiKey' in parsed &&
      typeof (parsed as { apiKey: unknown }).apiKey === 'string' &&
      (parsed as { apiKey: string }).apiKey.trim().length > 0
    ) {
      const apiKey = (parsed as { apiKey: string }).apiKey.trim();
      const rawTenant = (parsed as { tenantId?: unknown }).tenantId;
      const tenantId = typeof rawTenant === 'string' && rawTenant.trim().length > 0 ? rawTenant.trim() : undefined;
      memoryCredentials = { apiKey, tenantId };
      return memoryCredentials;
    }
  } catch {
    storage.removeItem(SESSION_KEY);
  }
  return null;
}

export function setAuthCredentials(apiKey: string, tenantId?: string): AuthCredentials {
  const cleanKey = apiKey.trim();
  if (!cleanKey) {
    throw new Error('API key is required.');
  }
  const cleanTenant = tenantId && tenantId.trim().length > 0 ? tenantId.trim() : undefined;
  const creds: AuthCredentials = { apiKey: cleanKey, tenantId: cleanTenant };
  memoryCredentials = creds;
  authEpoch += 1;
  const storage = getSessionStorageSafe();
  if (storage) {
    storage.setItem(SESSION_KEY, JSON.stringify(creds));
  }
  notifyListeners();
  return creds;
}

export function clearAuthCredentials(): void {
  memoryCredentials = null;
  authEpoch += 1;
  const storage = getSessionStorageSafe();
  if (storage) {
    storage.removeItem(SESSION_KEY);
  }
  notifyListeners();
}

export function subscribeAuthCredentials(listener: () => void): () => void {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

export function maskApiKey(apiKey: string): string {
  const clean = apiKey.trim();
  if (clean.length <= 4) {
    return '••••';
  }
  return `••••${clean.slice(-4)}`;
}
