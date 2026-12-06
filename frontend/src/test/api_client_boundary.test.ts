import { afterAll, beforeEach, describe, expect, it } from 'vitest';
import { AxiosError, type AxiosAdapter, type InternalAxiosRequestConfig } from 'axios';

import {
  api,
  apiClient,
  ApiAuthError,
  CancelExperimentResponseSchema,
  experimentPath,
  subscribeAuthFailures,
} from '../api/client';
import { clearAuthCredentials, setAuthCredentials } from '../api/authSession';

/**
 * Direct regression coverage for the API boundary (`src/api/client.ts`).
 *
 * View-level tests mock the `api` object, so request-path construction, header
 * injection and response validation were previously untested. A user-controlled
 * `exp` deep-link value reaches every experiment route, which makes the path
 * encoding and the mandatory Zod parsing security- and integrity-relevant.
 */

interface CapturedRequest {
  url: string;
  method: string;
  apiKey: string | null;
  tenantId: string | null;
}

interface AdapterReply {
  status?: number;
  data: unknown;
  headers?: Record<string, string>;
}

const originalAdapter = apiClient.defaults.adapter;
let captured: CapturedRequest[] = [];

function headerValue(config: InternalAxiosRequestConfig, name: string): string | null {
  const headers = config.headers as unknown as {
    get?: (key: string) => unknown;
    [key: string]: unknown;
  };
  if (typeof headers.get === 'function') {
    const value = headers.get(name);
    return value == null ? null : String(value);
  }
  const direct = headers[name] ?? headers[name.toLowerCase()];
  return direct == null ? null : String(direct);
}

function installAdapter(reply: AdapterReply | ((config: InternalAxiosRequestConfig) => AdapterReply)): void {
  captured = [];
  const adapter: AxiosAdapter = async (config) => {
    captured.push({
      url: String(config.url ?? ''),
      method: String(config.method ?? 'get').toUpperCase(),
      apiKey: headerValue(config, 'X-API-Key'),
      tenantId: headerValue(config, 'X-Tenant-ID'),
    });
    const resolved = typeof reply === 'function' ? reply(config) : reply;
    const status = resolved.status ?? 200;
    const response = {
      data: resolved.data,
      status,
      statusText: status >= 200 && status < 300 ? 'OK' : 'Error',
      headers: resolved.headers ?? {},
      config,
      request: {},
    };
    if (status >= 200 && status < 300) {
      return response;
    }
    throw new AxiosError(
      `Request failed with status code ${status}`,
      'ERR_BAD_RESPONSE',
      config,
      undefined,
      response,
    );
  };
  apiClient.defaults.adapter = adapter as unknown as typeof apiClient.defaults.adapter;
}

function statusPayload() {
  return {
    experiment_id: 'exp_1',
    status: 'COMPLETED',
    is_terminal: true,
    events_count: 3,
    completed_representations: 5,
    total_representations: 5,
    completed_comparisons: 4,
    total_comparisons: 4,
  };
}

beforeEach(() => {
  clearAuthCredentials();
  installAdapter({ data: {} });
});

afterAll(() => {
  apiClient.defaults.adapter = originalAdapter;
});

describe('experiment path construction', () => {
  it('keeps ordinary experiment ids unchanged', () => {
    expect(experimentPath('exp_2024')).toBe('/experiments/exp_2024');
    expect(experimentPath('exp_2024', '/status')).toBe('/experiments/exp_2024/status');
  });

  it('percent-encodes traversal and query characters so the route cannot change', () => {
    expect(experimentPath('../../sources/secret', '/status')).toBe(
      '/experiments/..%2F..%2Fsources%2Fsecret/status',
    );
    expect(experimentPath('a?b=c', '/cancel')).toBe('/experiments/a%3Fb%3Dc/cancel');
    expect(experimentPath('a#fragment', '/events')).toBe('/experiments/a%23fragment/events');
  });

  it('escapes bare dot-segment ids that URL normalization would collapse', () => {
    expect(experimentPath('..', '/status')).toBe('/experiments/%2E%2E/status');
    expect(experimentPath('.', '/cancel')).toBe('/experiments/%2E/cancel');
  });

  it('wires the encoded path through the real request layer', async () => {
    installAdapter({ data: statusPayload() });

    await api.getExperimentStatus('../../sources/secret');

    expect(captured).toHaveLength(1);
    expect(captured[0].url).toBe('/experiments/..%2F..%2Fsources%2Fsecret/status');
    expect(captured[0].url).not.toContain('/../');
  });

  it('encodes the experiment id for state-changing requests too', async () => {
    installAdapter({ data: { status: 'CANCELLING', message: 'Cancellation request delivered to runner.' } });

    await api.cancelExperiment('../investigations/other');

    expect(captured[0].method).toBe('POST');
    expect(captured[0].url).toBe('/experiments/..%2Finvestigations%2Fother/cancel');
  });
});

describe('session header injection', () => {
  it('sends the API key and tenant, then removes both after sign-out', async () => {
    installAdapter({
      data: {
        status: 'ok',
        timestamp_utc: '2026-01-01T00:00:00Z',
        version: '0.5.0',
        scientific_engine: 'OceanX',
      },
    });

    setAuthCredentials('super-secret', 'tenant_alpha');
    await api.getHealth();
    expect(captured[0].apiKey).toBe('super-secret');
    expect(captured[0].tenantId).toBe('tenant_alpha');

    clearAuthCredentials();
    await api.getHealth();
    expect(captured[1].apiKey).toBeNull();
    expect(captured[1].tenantId).toBeNull();
  });
});

describe('authentication failure mapping', () => {
  it('maps HTTP 401 to ApiAuthError and notifies subscribers', async () => {
    installAdapter({ status: 401, data: { detail: 'Invalid API key' } });
    const seen: ApiAuthError[] = [];
    const unsubscribe = subscribeAuthFailures((err) => seen.push(err));

    await expect(api.getExperimentStatus('exp_1')).rejects.toBeInstanceOf(ApiAuthError);
    unsubscribe();

    expect(seen).toHaveLength(1);
    expect(seen[0].statusCode).toBe(401);
    expect(seen[0].detail).toBe('Invalid API key');
  });

  it('maps HTTP 403 to ApiAuthError with the server detail', async () => {
    installAdapter({ status: 403, data: { detail: 'Tenant mismatch' } });
    const seen: ApiAuthError[] = [];
    const unsubscribe = subscribeAuthFailures((err) => seen.push(err));

    await expect(api.cancelExperiment('exp_1')).rejects.toBeInstanceOf(ApiAuthError);
    unsubscribe();

    expect(seen[0].statusCode).toBe(403);
    expect(seen[0].detail).toBe('Tenant mismatch');
  });
});

describe('mandatory response validation', () => {
  it('rejects a malformed experiment status payload', async () => {
    installAdapter({ data: { experiment_id: 'exp_1' } });

    await expect(api.getExperimentStatus('exp_1')).rejects.toThrow();
  });

  it('validates cancel responses instead of returning raw data', async () => {
    expect(
      CancelExperimentResponseSchema.safeParse({ status: 'CANCELLING', message: 'ok' }).success,
    ).toBe(true);

    installAdapter({ data: { status: 7, message: 'ok' } });
    await expect(api.cancelExperiment('exp_1')).rejects.toThrow();
  });

  it('validates controlled investigation reports', async () => {
    const report = {
      investigation_id: 'inv_1',
      evidence_origin: 'SYNTHETIC',
      is_synthetic: true,
      report: { sections: [] },
      markdown: '# Report',
    };

    installAdapter({ data: report });
    await expect(api.getControlledInvestigationReport('inv_1')).resolves.toEqual(report);

    installAdapter({ data: { investigation_id: 'inv_1' } });
    await expect(api.getControlledInvestigationReport('inv_1')).rejects.toThrow();
  });
});
