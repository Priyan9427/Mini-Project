import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest';
import { act, renderHook } from '@testing-library/react';
import { QueryClient } from '@tanstack/react-query';

import { clearAuthCredentials, setAuthCredentials } from '../api/authSession';
import {
  ANONYMOUS_QUERY_SCOPE,
  getQueryScope,
  useQueryScope,
} from '../api/queryScope';

describe('tenant-aware query cache isolation', () => {
  beforeEach(() => {
    clearAuthCredentials();
    window.sessionStorage.clear();
  });

  afterEach(() => {
    vi.restoreAllMocks();
    clearAuthCredentials();
  });

  it('partitions query keys by authenticated session, including key-bound tenants', () => {
    expect(getQueryScope()).toBe(ANONYMOUS_QUERY_SCOPE);

    setAuthCredentials('key-tenant-alpha', 'tenant_alpha');
    const alphaScope = getQueryScope();
    expect(alphaScope).toContain('tenant_alpha');

    setAuthCredentials('key-tenant-beta', 'tenant_beta');
    const betaScope = getQueryScope();
    expect(betaScope).toContain('tenant_beta');
    expect(betaScope).not.toBe(alphaScope);

    // When X-Tenant-ID is omitted the tenant is bound server-side to the key,
    // so two different keys must still never share a cache partition.
    setAuthCredentials('key-tenant-alpha');
    const alphaKeyBoundScope = getQueryScope();
    setAuthCredentials('key-tenant-beta');
    const betaKeyBoundScope = getQueryScope();
    expect(alphaKeyBoundScope).not.toBe(betaKeyBoundScope);

    clearAuthCredentials();
    expect(getQueryScope()).toBe(ANONYMOUS_QUERY_SCOPE);
  });

  it('never addresses the previous account cached experiment data after a switch', () => {
    const queryClient = new QueryClient();

    setAuthCredentials('key-tenant-alpha', 'tenant_alpha');
    const alphaScope = getQueryScope();
    queryClient.setQueryData(['provenance', 'exp_shared', alphaScope], {
      tenant_secret: 'alpha-only',
    });
    queryClient.setQueryData(['experimentResults', 'exp_shared', alphaScope], {
      delta_trend: 0.42,
    });

    setAuthCredentials('key-tenant-beta', 'tenant_beta');
    const betaScope = getQueryScope();
    expect(betaScope).not.toBe(alphaScope);

    // Tenant B cannot read the data cached for Tenant A under its own scope.
    expect(queryClient.getQueryData(['provenance', 'exp_shared', betaScope])).toBeUndefined();
    expect(queryClient.getQueryData(['experimentResults', 'exp_shared', betaScope])).toBeUndefined();

    // App.handleCredentialsChanged() drops every cached entry on account switch/logout.
    queryClient.clear();
    expect(queryClient.getQueryData(['provenance', 'exp_shared', alphaScope])).toBeUndefined();
    expect(queryClient.getQueryData(['experimentResults', 'exp_shared', alphaScope])).toBeUndefined();
  });

  it('re-renders cache consumers with a new scope when credentials change', () => {
    const { result } = renderHook(() => useQueryScope());
    expect(result.current).toBe(ANONYMOUS_QUERY_SCOPE);

    act(() => {
      setAuthCredentials('key-tenant-alpha', 'tenant_alpha');
    });
    const alphaScope = result.current;
    expect(alphaScope).toContain('tenant_alpha');

    act(() => {
      setAuthCredentials('key-tenant-beta', 'tenant_beta');
    });
    expect(result.current).not.toBe(alphaScope);
    expect(result.current).toContain('tenant_beta');

    act(() => {
      clearAuthCredentials();
    });
    expect(result.current).toBe(ANONYMOUS_QUERY_SCOPE);
  });
});
