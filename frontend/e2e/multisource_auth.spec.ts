import { execFileSync } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import { test, expect, type Page } from '@playwright/test';

import { scratchSourcesDir } from './paths';
import { repoRoot, resolvePythonExecutable } from './python';

const pythonExe = resolvePythonExecutable();

function requireE2EKey(): string {
  const key = process.env.OCEANX_E2E_API_KEY;
  if (!key) {
    throw new Error('OCEANX_E2E_API_KEY environment variable is required for authenticated E2E verification.');
  }
  return key;
}

function createIsolatedLocalArgoFixture(filename: string): string {
  const outPath = path.join(scratchSourcesDir, 'argo', filename);
  const py = [
    'from pathlib import Path',
    'import numpy as np',
    'import xarray as xr',
    `out = Path(${JSON.stringify(outPath)})`,
    'out.parent.mkdir(parents=True, exist_ok=True)',
    'ds = xr.Dataset(',
    '    data_vars={',
    '        "platform_number": (("profile",), np.array(["2909888"])),',
    '        "cycle_number": (("profile",), np.array([3])),',
    '        "time": (("profile",), np.array(["2024-01-12T06:00:00"], dtype="datetime64[s]")),',
    '        "latitude": (("profile",), np.array([10.125])),',
    '        "longitude": (("profile",), np.array([85.125])),',
    '        "position_qc": (("profile",), np.array(["1"])),',
    '        "data_mode": (("profile",), np.array(["D"])),',
    '        "rowSize": (("profile",), np.array([2])),',
    '        "pres": (("obs",), np.array([2.5, 110.0])),',
    '        "temp": (("obs",), np.array([28.45, 20.15])),',
    '        "temp_qc": (("obs",), np.array(["1", "1"])),',
    '        "pres_adjusted": (("obs",), np.array([2.5, 110.0])),',
    '        "temp_adjusted": (("obs",), np.array([28.5, 20.2])),',
    '        "temp_adjusted_qc": (("obs",), np.array(["1", "1"])),',
    '    }',
    ')',
    'ds.to_netcdf(out)',
  ].join('\n');
  execFileSync(pythonExe, ['-c', py], { cwd: repoRoot, stdio: 'pipe' });
  return outPath;
}

async function authenticateViaModal(page: Page, apiKey: string, tenantId?: string): Promise<void> {
  const modalVisible = await page.locator('#oceanx-api-key-input').isVisible().catch(() => false);
  if (!modalVisible) {
    await page.getByTestId('auth-session-button').click();
  }
  await expect(page.locator('#oceanx-api-key-input')).toBeVisible();
  await page.locator('#oceanx-api-key-input').fill(apiKey);
  await page.locator('#oceanx-tenant-id-input').fill(tenantId ?? '');
  await page.getByRole('button', { name: /Save Credentials/i }).click();
}

test.describe('DEF-041: Authenticated Multisource API & UI E2E Verification', () => {
  test('1. API rejects unauthenticated/unauthorized multisource requests and allows authenticated access under isolated sources dir', async ({
    request,
  }) => {
    const e2eApiKey = requireE2EKey();
    const authHeaders = { 'X-API-Key': e2eApiKey };

    // The source catalogue is tenant-scoped and rejects unauthenticated requests.
    const unauthCatalog = await request.get('/api/v1/sources/catalog');
    expect(unauthCatalog.status()).toBe(401);
    expect(unauthCatalog.headers()['www-authenticate']).toContain('Bearer');

    // Every protected multisource endpoint rejects unauthenticated requests with 401
    const unauthChecks: Array<() => Promise<import('@playwright/test').APIResponse>> = [
      () => request.get('/api/v1/sources/catalog'),
      () => request.get('/api/v1/sources/datasets'),
      () => request.get('/api/v1/sources/datasets/argo_b12b502e0dbd'),
      () => request.get('/api/v1/sources/datasets/argo_b12b502e0dbd/observations'),
      () => request.post('/api/v1/sources/ingest/argo', { data: { mode: 'local', local_files: ['x.nc'] } }),
      () => request.post('/api/v1/sources/ingest/rama', { data: { feed: 'local', local_files: ['x.nc'] } }),
      () =>
        request.post('/api/v1/sources/compatibility/evaluate', {
          data: { baseline_dataset_id: 'noaa_oisst_v21_bob', comparison_dataset_id: 'argo_b12b502e0dbd' },
        }),
      () =>
        request.post('/api/v1/sources/experiment-plan', {
          data: { baseline_dataset_id: 'noaa_oisst_v21_bob', candidate_dataset_ids: ['argo_b12b502e0dbd'] },
        }),
    ];
    for (const call of unauthChecks) {
      const resp = await call();
      expect(resp.status()).toBe(401);
      expect(resp.headers()['www-authenticate']).toContain('Bearer');
    }

    // Spoofed tenant header without credentials or invalid API key returns 401
    const spoofResp = await request.get('/api/v1/sources/datasets', {
      headers: { 'X-Tenant-ID': 'tenant_alpha' },
    });
    expect(spoofResp.status()).toBe(401);

    const forgedResp = await request.get('/api/v1/sources/datasets', {
      headers: { 'X-API-Key': 'forged-e2e-invalid-key' },
    });
    expect(forgedResp.status()).toBe(401);

    // Valid credential with unauthorized tenant override returns 403
    const mismatchResp = await request.get('/api/v1/sources/datasets', {
      headers: { 'X-API-Key': e2eApiKey, 'X-Tenant-ID': 'tenant_beta' },
    });
    expect(mismatchResp.status()).toBe(403);

    // Authenticated source catalogue, dataset listing, metadata inspection, and depth-filtered observations work
    const catResp = await request.get('/api/v1/sources/catalog', { headers: authHeaders });
    expect(catResp.status()).toBe(200);
    const catBody = await catResp.json();
    const systems = (catBody.sources as Array<{ source_system: string }>).map((s) => s.source_system);
    expect(systems).toEqual(expect.arrayContaining(['noaa_oisst', 'argo', 'rama']));

    const listResp = await request.get('/api/v1/sources/datasets', { headers: authHeaders });
    expect(listResp.status()).toBe(200);
    const listJson = await listResp.json();
    const datasetIds = (listJson.datasets as Array<{ source_dataset_id: string }>).map((d) => d.source_dataset_id);
    expect(datasetIds).toEqual(
      expect.arrayContaining(['noaa_oisst_v21_bob', 'argo_b12b502e0dbd', 'rama_492a38ce44cd'])
    );

    const detailResp = await request.get('/api/v1/sources/datasets/argo_b12b502e0dbd', { headers: authHeaders });
    expect(detailResp.status()).toBe(200);
    const detailJson = await detailResp.json();
    expect(detailJson.observation_geometry).toBe('lagrangian_profile');
    expect(detailJson.qc_accounting.accepted_measurements).toBeGreaterThan(0);

    const obsResp = await request.get(
      '/api/v1/sources/datasets/argo_b12b502e0dbd/observations?min_depth_m=0&max_depth_m=5&limit=50',
      { headers: authHeaders }
    );
    expect(obsResp.status()).toBe(200);
    const obsJson = await obsResp.json();
    expect(obsJson.returned_count).toBeGreaterThan(0);
    for (const obs of obsJson.observations as Array<{ depth_m: number }>) {
      expect(obs.depth_m).toBeLessThanOrEqual(5.0);
    }

    // Outside-root local file ingestion is blocked (422), while isolated scratch source ingestion succeeds (200)
    const outsideAttempt = await request.post('/api/v1/sources/ingest/argo', {
      headers: authHeaders,
      data: {
        mode: 'local',
        local_files: [path.join(repoRoot, 'data', 'cache', 'cache_manifest.json')],
      },
    });
    expect(outsideAttempt.status()).toBe(422);

    const fixtureNc = createIsolatedLocalArgoFixture('pw_def041_local_argo.nc');
    try {
      const ingestResp = await request.post('/api/v1/sources/ingest/argo', {
        headers: authHeaders,
        data: {
          mode: 'local',
          local_files: [fixtureNc],
          dataset_label: 'PW DEF-041 Isolated ARGO Fixture',
        },
      });
      expect(ingestResp.status()).toBe(200);
      const ingested = await ingestResp.json();
      expect(ingested.dataset_label).toBe('PW DEF-041 Isolated ARGO Fixture');
      expect(ingested.qc_accounting.accepted_measurements).toBe(2);

      // Compatibility & experiment-plan endpoints succeed with explicit unsupported cross-sensor inference guardrail
      const compatResp = await request.post('/api/v1/sources/compatibility/evaluate', {
        headers: authHeaders,
        data: {
          baseline_dataset_id: 'noaa_oisst_v21_bob',
          comparison_dataset_id: ingested.source_dataset_id,
          near_surface_max_depth_m: 5.0,
        },
      });
      expect(compatResp.status()).toBe(200);
      const compatJson = await compatResp.json();
      expect(compatJson.report.statistical_inference_supported).toBe(false);
      expect(compatJson.report.inference_policy_status).toBe('UNSUPPORTED');

      const planResp = await request.post('/api/v1/sources/experiment-plan', {
        headers: authHeaders,
        data: {
          baseline_dataset_id: 'noaa_oisst_v21_bob',
          candidate_dataset_ids: [ingested.source_dataset_id],
          near_surface_max_depth_m: 5.0,
          include_source_removal: true,
        },
      });
      expect(planResp.status()).toBe(200);

      // Verify observation storage record resides inside scratch/e2e_pw_sources/records/tenant_alpha
      const expectedIsolatedObsFile = path.join(
        scratchSourcesDir,
        'records',
        'tenant_alpha',
        `${ingested.source_dataset_id}.observations.json`
      );
      expect(fs.existsSync(expectedIsolatedObsFile)).toBe(true);
    } finally {
      if (fs.existsSync(fixtureNc)) {
        fs.unlinkSync(fixtureNc);
      }
    }
  });

  test('2. Unauthenticated browser context never leaks protected multisource data or issues protected queries', async ({
    browser,
  }) => {
    const context = await browser.newContext();
    const page = await context.newPage();
    const protectedRequests: string[] = [];

    page.on('request', (req) => {
      const url = req.url();
      if (
        url.includes('/api/v1/sources/catalog') ||
        url.includes('/api/v1/sources/datasets') ||
        url.includes('/api/v1/sources/ingest') ||
        url.includes('/api/v1/sources/compatibility') ||
        url.includes('/api/v1/sources/experiment-plan')
      ) {
        protectedRequests.push(`${req.method()} ${url}`);
      }
    });

    await page.goto('/?tab=sources');

    const authPanel = page.getByTestId('multisource-auth');
    await expect(authPanel).toBeVisible({ timeout: 15_000 });
    await expect(authPanel).toContainText('Multisource inspection requires a tenant-authenticated session.');
    await expect(page.getByTestId('multisource-catalog-auth')).toContainText(
      'The source catalogue is tenant-scoped.'
    );
    await expect(page.getByTestId('multisource-map-auth')).toContainText(
      'Geographic overlay requires an authenticated session.'
    );
    await expect(page.getByTestId('multisource-compatibility-auth')).toContainText(
      'Compatibility evaluation requires an authenticated session.'
    );

    const bodyText = await page.locator('body').innerText();
    expect(bodyText).not.toContain('BoB Genuine ARGO Full');
    expect(bodyText).not.toContain('BoB Genuine PMEL BOBOA');
    expect(bodyText).not.toContain('OVERALL COMPATIBILITY:');
    expect(bodyText).not.toContain('CROSS-SENSOR STATISTICAL INFERENCE:');
    expect(bodyText).not.toContain('PW DEF-041 Isolated ARGO Fixture');

    // Ingestion forms are hidden while signed out, and the overlay selector has zero protected options
    await expect(page.getByRole('button', { name: /Ingest ARGO Profiles/i })).toHaveCount(0);
    await expect(page.getByRole('button', { name: /Ingest Mooring Dataset/i })).toHaveCount(0);
    const datasetSelect = page.getByLabel('Select overlay dataset');
    expect(await datasetSelect.locator('option').count()).toBe(0);
    expect(protectedRequests).toEqual([]);

    // Requesting authentication from the auth-required panel opens the credential dialog
    await authPanel.getByRole('button', { name: /Authenticate API/i }).click();
    await expect(page.getByRole('dialog')).toBeVisible();
    await expect(page.locator('#oceanx-api-key-input')).toBeVisible();
    expect(protectedRequests).toEqual([]);

    await context.close();
  });

  test('3. Frontend visibly surfaces 401/403 authentication failures and recovers after valid login', async ({
    browser,
  }) => {
    const e2eApiKey = requireE2EKey();
    const context = await browser.newContext();
    const page = await context.newPage();

    await page.goto('/?tab=sources');
    await expect(page.getByText(/Multisource Evidence, Depth Structure/i)).toBeVisible();

    // 401 Invalid API Key
    const invalid401Promise = page.waitForResponse(
      (res) => res.url().includes('/api/v1/sources/datasets') && res.status() === 401
    );
    await authenticateViaModal(page, 'invalid-pw-e2e-key-401');
    await invalid401Promise;

    await expect(page.getByRole('alert').first()).toContainText(/Invalid or expired authentication credentials/i, {
      timeout: 15_000,
    });
    await expect(page.getByRole('dialog')).toBeVisible({ timeout: 15_000 });
    await expect(page.getByLabel('Select overlay dataset').locator('option')).toHaveCount(0);

    // 403 Tenant Mismatch Override
    const forbidden403Promise = page.waitForResponse(
      (res) => res.url().includes('/api/v1/sources/datasets') && res.status() === 403
    );
    await authenticateViaModal(page, e2eApiKey, 'tenant_beta');
    await forbidden403Promise;

    await expect(page.getByRole('alert').first()).toContainText(
      /Credentials are not authorized for tenant 'tenant_beta'/i,
      { timeout: 15_000 }
    );
    await expect(page.getByText(/Credentials are not authorized for tenant 'tenant_beta'/i).first()).toBeVisible();
    await expect(page.getByLabel('Select overlay dataset').locator('option')).toHaveCount(0);

    // Recover with valid researcher key and blank tenant override
    const recovered200Promise = page.waitForResponse(
      (res) => res.url().includes('/api/v1/sources/datasets') && res.status() === 200
    );
    await authenticateViaModal(page, e2eApiKey, '');
    await recovered200Promise;

    await expect(page.getByTestId('auth-session-button')).toContainText('Session');
    await expect(
      page.getByLabel('Select overlay dataset').locator('option', { hasText: 'BoB Genuine ARGO Full' })
    ).toHaveCount(1);

    await context.close();
  });

  test('4. Authenticated UI workflow renders dataset listing, observation depth metadata, compatibility diagnostics, and clears on sign-out', async ({
    browser,
  }) => {
    const e2eApiKey = requireE2EKey();
    const context = await browser.newContext();
    const page = await context.newPage();
    const runtimeErrors: string[] = [];
    page.on('pageerror', (err) => runtimeErrors.push(err.message));

    await page.goto('/?tab=sources');

    const datasetsRespPromise = page.waitForResponse(
      (res) => res.url().endsWith('/api/v1/sources/datasets') && res.status() === 200
    );
    await authenticateViaModal(page, e2eApiKey);
    await datasetsRespPromise;

    // Session credentials remain ephemeral (never written to localStorage)
    const lsCreds = await page.evaluate(() => window.localStorage.getItem('oceanx_session_credentials'));
    expect(lsCreds).toBeNull();
    const ssCreds = await page.evaluate(() => window.sessionStorage.getItem('oceanx_session_credentials'));
    expect(ssCreds).not.toBeNull();

    // Verify dataset selector contains NOAA baseline, ARGO, and RAMA records
    const overlaySelect = page.getByLabel('Select overlay dataset');
    await expect(overlaySelect.locator('option', { hasText: 'BoB Genuine ARGO Full (Jan 2024)' })).toHaveCount(1);
    await expect(overlaySelect.locator('option', { hasText: 'Genuine PMEL RAMA Hourly (Indian Ocean)' })).toHaveCount(1);

    // Inspect ARGO Full metadata, depth observations, and compatibility output
    const argoObsPromise = page.waitForResponse(
      (res) => res.url().includes('/api/v1/sources/datasets/argo_b12b502e0dbd/observations') && res.status() === 200
    );
    await overlaySelect.selectOption('argo_b12b502e0dbd');
    await argoObsPromise;

    await expect(page.getByText('lagrangian_profile', { exact: true })).toBeVisible();
    await expect(page.getByText('depth_resolved', { exact: true })).toBeVisible();
    await expect(page.getByText(/Binned strata \[0,5\) to \[500,2000\] m contain/i)).toBeVisible();

    const compatSelect = page.getByLabel('Select comparison dataset');
    const currentCompatVal = await compatSelect.inputValue();
    if (currentCompatVal !== 'argo_b12b502e0dbd') {
      const argoCompatPromise = page.waitForResponse(
        (res) => res.url().includes('/api/v1/sources/compatibility/evaluate') && res.status() === 200
      );
      await compatSelect.selectOption('argo_b12b502e0dbd');
      await argoCompatPromise;
    }

    await expect(page.getByText(/OVERALL COMPATIBILITY: COMPATIBLE_WITH_LIMITATIONS/)).toBeVisible();
    await expect(page.getByText(/CROSS-SENSOR STATISTICAL INFERENCE: UNSUPPORTED/)).toBeVisible();
    await expect(page.getByText(/Methodological Guardrail:/i)).toBeVisible();
    await expect(page.getByText(/Descriptive Point-vs-NOAA Colocation Diagnostic \(DESCRIPTIVE_ONLY\)/i)).toBeVisible();

    // Switch to RAMA hourly dataset and inspect updated metadata
    const ramaObsPromise = page.waitForResponse(
      (res) => res.url().includes('/api/v1/sources/datasets/rama_492a38ce44cd/observations') && res.status() === 200
    );
    await overlaySelect.selectOption('rama_492a38ce44cd');
    await ramaObsPromise;
    await expect(page.getByText('fixed_station', { exact: true })).toBeVisible();
    await expect(page.getByText('1141 (100%)')).toBeVisible();

    // Signing out hides protected multisource data immediately
    await page.getByTestId('auth-session-button').click();
    await page.getByRole('button', { name: /Clear Session/i }).click();
    const authPanelAfterSignOut = page.getByTestId('multisource-auth');
    await expect(authPanelAfterSignOut).toBeVisible();
    await expect(authPanelAfterSignOut).toContainText(
      'Multisource inspection requires a tenant-authenticated session.'
    );
    await expect(page.getByRole('button', { name: /Ingest ARGO Profiles/i })).toHaveCount(0);
    await expect(overlaySelect.locator('option')).toHaveCount(0);
    await expect(page.getByText(/OVERALL COMPATIBILITY:/)).toHaveCount(0);

    expect(runtimeErrors).toEqual([]);
    await context.close();
  });

  test('5. Multisource UI renders visible error alerts on API 500 failures instead of silent empty success', async ({
    browser,
  }) => {
    const e2eApiKey = requireE2EKey();
    const context = await browser.newContext();
    const page = await context.newPage();

    // Failure A: /api/v1/sources/datasets returns HTTP 500
    await page.route('**/api/v1/sources/datasets', (route) =>
      route.fulfill({
        status: 500,
        contentType: 'application/json',
        body: JSON.stringify({ detail: 'Simulated multisource catalog failure (DEF-041)' }),
      })
    );

    await page.goto('/?tab=sources');
    await authenticateViaModal(page, e2eApiKey);

    await expect(page.getByRole('alert').first()).toContainText('Simulated multisource catalog failure (DEF-041)', {
      timeout: 15_000,
    });
    const mapError = page.getByTestId('multisource-map-error');
    await expect(mapError).toBeVisible();
    await expect(mapError).toContainText('REQUEST FAILED');
    await expect(mapError).toContainText('The geographic overlay could not be loaded.');
    await expect(mapError).toContainText('Simulated multisource catalog failure (DEF-041)');
    const compatDatasetsError = page.getByTestId('multisource-compatibility-datasets-error');
    await expect(compatDatasetsError).toBeVisible();
    await expect(compatDatasetsError).toContainText(
      'Source dataset records could not be loaded for compatibility evaluation.'
    );
    await expect(compatDatasetsError).toContainText('Simulated multisource catalog failure (DEF-041)');
    await expect(page.getByTestId('multisource-compatibility-empty')).toHaveCount(0);
    await expect(page.getByText(/Ingest an ARGO or RAMA\/BOBOA dataset above/i)).toHaveCount(0);

    // Failure B: datasets load normally, /api/v1/sources/compatibility/evaluate returns HTTP 500
    await page.unroute('**/api/v1/sources/datasets');
    await page.route('**/api/v1/sources/compatibility/evaluate', (route) =>
      route.fulfill({
        status: 500,
        contentType: 'application/json',
        body: JSON.stringify({ detail: 'Simulated compatibility evaluation failure (DEF-041)' }),
      })
    );

    await page.reload();
    await expect(
      page.getByLabel('Select overlay dataset').locator('option', { hasText: 'BoB Genuine ARGO Full' })
    ).toHaveCount(1, {
      timeout: 15_000,
    });
    const compatError = page.getByTestId('multisource-compatibility-error');
    await expect(compatError).toBeVisible({ timeout: 15_000 });
    await expect(compatError).toContainText('REQUEST FAILED');
    await expect(compatError).toContainText('Compatibility evaluation failed.');
    await expect(compatError).toContainText('Simulated compatibility evaluation failure (DEF-041)');

    await context.close();
  });
});
