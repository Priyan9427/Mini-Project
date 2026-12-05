import { useSyncExternalStore } from 'react';
import {
  getAuthCredentials,
  getAuthEpoch,
  subscribeAuthCredentials,
} from './authSession';

/**
 * Non-secret cache partition identifier for the current authenticated session.
 *
 * Query keys for tenant-scoped data must include this scope so that data cached
 * for one tenant can never be addressed by another tenant sharing the same
 * browser. The value intentionally excludes the raw API key: it combines the
 * server-verified tenant hint with a monotonic session epoch that changes on
 * every login / logout / account switch (including switches where the optional
 * X-Tenant-ID is left blank and the tenant is bound server-side to the key).
 */
export const ANONYMOUS_QUERY_SCOPE = 'anonymous';

export function getQueryScope(): string {
  const credentials = getAuthCredentials();
  if (!credentials) {
    return ANONYMOUS_QUERY_SCOPE;
  }
  const tenant = credentials.tenantId ?? 'key-bound';
  return `auth:${tenant}:${getAuthEpoch()}`;
}

/** React hook that re-renders when the authenticated session (and its scope) changes. */
export function useQueryScope(): string {
  return useSyncExternalStore(
    subscribeAuthCredentials,
    getQueryScope,
    () => ANONYMOUS_QUERY_SCOPE,
  );
}
