# Final Remaining Issues Audit

> Note (18 December 2026): this report predates SDR-010 to SDR-012 in docs/FINAL_SPRINT/SCIENTIFIC_DECISIONS.md. The RSI value 0.5959143907173985 quoted here is withdrawn; the reported value is 0.5995581764290283.

- **Document ID:** `DOC-FINAL-REMAINING-AUDIT`
- **Date:** 2026-12-09
- **Repository:** `C:\Users\admin\Desktop\Mini-Project-reconciliation`
- **Branch / commit:** `reconcile/local-improvements` @ `ff82311ff6a13daa4619fd03a6dc310fe0af5953`
- **Scope:** Fresh, evidence-based audit of the remaining defects in the OceanX academic MVP after fixes F1–F5.
- **Constraint honoured:** the original checkout `C:\Users\admin\Desktop\Mini-Project` (`main` @ `3f73ead`) was not edited, and the real database was only ever opened read-only. Final live-UI acceptance added two new artifact directories additively (§13.3); no existing artifact or source file changed.

> **Prompt 3 update (2026-12-10):** this document is a historical audit. Every
> item marked "decision-pending" below (O3, O5, O6, O10, O12) has since been
> approved and implemented; see **§12** for the current status, evidence, and
> the O5 fixture reconciliation. The statements in §1, §10, and §11 describe
> the pre-remediation state and are preserved for the audit trail.

> **Prompt 5 update (2026-12-11):** the final responsive hardening, the
> standalone regression-import fix, the acceptance-instance demonstration, the
> generated-file cleanup, and the authorized branch push are recorded in **§14**.
> §13.3 describes the earlier release state and is preserved for the audit trail.

---

## 1. Executive summary

**No new P0 defect was found.** The F1–F5 fixes at `ff82311` are present and verified by inspection and by the full regression suite. The core MVP flow (configure baseline → run representations → compare → retrieve results/provenance/artifacts → report) is functional and covered by tests.

Two P1 code defects remain. Both are confined to the **spatial-subdomain** path, and one of them (`O3`) cannot be resolved without an explicit scientific decision:

| ID | Severity | Finding | Status | Blocks core MVP? |
|---|---|---|---|---|
| O2 | **P1** | Generated subdomain candidates are labelled `spatial_resolution`, so the validator rejects every one | Confirmed defect — fixed post-audit (§11) | No — blocks the advertised API capability only |
| O3 | **P1** | Stability normalizer rejects every bounding-box change as `INELIGIBLE_DOMAIN` | Confirmed defect, decision-blocked | No — blocks subdomain stability profiles only |
| O1 | P2 | Global `transformation_id` makes a second tenant's provenance insert a silent no-op | Confirmed defect - fixed post-audit (§11) | No - affects multi-tenant transformation replay only |
| O5 | P2 | Production reversal check ignores standard errors | Confirmed method gap, decision-blocked | No - scientifically material, must be disclosed |
| O6 | P2 | `UNSUPPORTED` runs are rated `INCONCLUSIVE` | Confirmed reporting gap, decision-blocked | No |
| O11 | P2 | Capability maps in code and docs disagree | Confirmed inconsistency - fixed post-audit (§11) | No - undermines honest capability claims |
| O12 | P3 | Public catalogue is gated on authentication while the banner says it is visible | Confirmed product inconsistency - documented, approval required (§11) | No - pre-existing E2E failure |
| O10 | P3 | Copying `.env.example` to `.env` makes Docker Compose run in development mode | Static risk, not runtime-verified - documented, approval required (§11) | No |
| E1 | **P1 (operational)** | Worktree DB is schema v3 and its 2,517 artifact paths point at the original checkout; worktree artifact root is empty | Confirmed operational blocker | **Yes for local acceptance unless the documented workaround is used** |

Not defects (honest limitations already documented): source-composition/observation-subset executability (`O4`), the canonical-RSI mismatch, and the `CALIBRATION_NOT_ACCEPTED` seasonal gate. These are scientific/governance matters, not software regressions, and must not be "fixed" by editing evidence or thresholds.

**Post-audit remediation:** `O2` was fixed during Prompt 2 in the working tree (uncommitted) with a RED→GREEN regression test; see §11. `O1` and `O11` were fixed in the same working tree, also test-first (§11). `O10` and `O12` are documented decision briefs with no code or policy change. `O3` remains decision-blocked and is unchanged.

**Release recommendation:** the software MVP can be accepted with the current honest documentation if (a) O2 is fixed (done in the working tree, §11) and O3 is either fixed or explicitly marked unsupported for the investigation path, (b) O5/O6 are disclosed as decision-pending, and (c) local acceptance runs against a DB copy with the artifact root resolved (E1). None of the confirmed defects corrupts stored scientific results.

---

## 2. Method and evidence

### 2.1 What was inspected

- Full diff and source of `ff82311` against the takeover record, including the F1–F5 fixes and the four independent-review corrections.
- `docs/PROJECT_TAKEOVER_STATUS.md`, `docs/SCIENTIFIC_VALIDATION.md`, `docs/ARCHITECTURE.md`.
- All API routers for tenant gating, rate-limit patterns, path handling, artifact download, and CORS.
- The representation generator, evidence validator, stability normalizer/comparator/profile, RSI, persistence layer, migration CLI, and the frontend experiment/workbench/multisource views.
- The worktree database in **read-only** mode (schema rows, row counts, artifact paths).

### 2.2 Runtime reproductions

`scratch/audit_repro.py` (git-ignored) reproduced O1, O2, O3, O5, and O6 against a temporary SQLite database and temporary artifact directory. It never opens `data/oceanx_experiments.db`. Key outputs are quoted in the findings below.

### 2.3 Test evidence

| Check | Command | Result |
|---|---|---|
| Backend regression | `python -m pytest tests/ -m "not real_noaa" -p no:cacheprovider` | **1,296 passed, 4 skipped, 17 deselected, exit 0** (1,397.36 s) |
| Frontend unit | `npm run test` | **8 files, 78/78 tests passed** |
| Backend skips | — | 3 × symlink creation not permitted on this Windows account; 1 × wheel build backend unavailable |
| Real NOAA | — | Not re-run in this audit; prior recorded result is 17/17 (reported, not independently re-verified here) |

### 2.4 Severity scale

- **P0** — data loss/corruption, cross-tenant breach, or core flow impossible. None found.
- **P1** — a user-visible scientific or functional result is wrong/misleading, or an advertised capability is unusable.
- **P2** — incorrect behaviour in a secondary path, or a method/reporting semantics gap requiring a decision.
- **P3** — documentation, product copy, or deployment hygiene.

---

## 3. Confirmed P1 defects

### O2 — Generated subdomain candidates are mislabelled and always rejected

**Severity:** P1 · **Confirmed by runtime reproduction** · **Not MVP-blocking for the SPA core flow**

**Remediation:** fixed in the working tree during Prompt 2; the as-found evidence below is preserved and the fix is recorded in §11.

**Location**

- `oceanx/oceanx_engine/representation/generators/protocol.py:311-314` — subdomain bounding boxes are appended to `spatial_specs`, the spatial-resolution list.
- `oceanx/oceanx_engine/representation/generators/protocol.py:372-382` — every entry in that list is emitted as `name="1D Spatial ({grid_resolution_deg}°)"`, `dimension_role="spatial_resolution"`.
- `oceanx/oceanx_engine/evidence/validator.py:943-955` — a bounding-box change is `NOT_COMPARABLE` unless `dimension_role == "spatial_subdomain"`.

**Reproduction**

`scratch/audit_repro.py`, section `=== O2`, calls `ControlledRepresentationGenerator.generate(...)` with only `spatial_subdomains=[{"lat_min":6,"lat_max":14,"lon_min":81,"lon_max":89}]`:

```
candidate: 1D Spatial (0.25°) | role: spatial_resolution | accepted: False | changed: ['spatial']
  rejection: [comparability:NOT_COMPARABLE] Alternative bounding_box {...} alters geographic
  support relative to baseline {...}; ... An intentional nested subdomain must declare
  dimension_role='spatial_subdomain'.
```

**Impact**

Any API caller of `POST /api/v1/representations/generate` that requests a spatial subdomain receives **zero accepted subdomain candidates**, with a rejection message that tells the caller to declare a role the generator itself never sets. The generated candidate is also semantically wrong: it is named and classified as a resolution change even though the grid resolution is unchanged (0.25°).

**Reachability**

- **API:** reachable directly via `spatial_subdomains` in the generation protocol.
- **SPA experiment path:** **not** affected. `ConfigureExperimentView` submits `spatial_subdomains` to the experiment endpoint, where `orchestration/manifest.py:387-403` builds the alternative with `dimension_role="spatial_subdomain"` and a correct representation id.
- **SPA workbench generator:** does not expose subdomain inputs, so it does not hit this path.

**Correction**

Generate subdomains as their own candidate list, with `dimension_role="spatial_subdomain"` and a distinct name (for example `1D Spatial Subdomain (lat/lon)`), instead of merging them into `spatial_specs`. Add a regression test asserting that a subdomain-only request is accepted with the subdomain role, and keep the 2D-combination logic aware of the new role. Note that fixing the label alone exposes **O3** on the investigation-profile path; the experiment path already works and must not regress.

**MVP-blocking:** No for the core SPA flow. Yes for the claim that the representation-generation API supports subdomains.

---

### O3 — Stability normalizer rejects every bounding-box change

**Severity:** P1 · **Confirmed by runtime reproduction** · **Decision-blocked (scientific semantics)**

**Location:** `oceanx/oceanx_engine/stability/normalizer.py:150-156`.

```python
b_bbox = baseline.evidence_configuration.get("bounding_box")
c_bbox = candidate.evidence_configuration.get("bounding_box")
if isinstance(b_bbox, dict) and isinstance(c_bbox, dict) and b_bbox != c_bbox:
    return (
        "INELIGIBLE_DOMAIN",
        f"Geographic bounding box changed ({b_bbox} -> {c_bbox}); "
        "regional averages have mismatched spatial support.",
    )
```

**Reproduction**

`scratch/audit_repro.py`, section `=== O3`, compares a baseline bbox `5–15°N, 80–90°E` with a nested subdomain `6–14°N, 81–89°E`:

```
eligibility: ('INELIGIBLE_DOMAIN', 'Geographic bounding box changed (...) ; regional averages
have mismatched spatial support.')
```

**Impact**

Even when a subdomain is correctly labelled (as on the experiment path), a controlled-investigation stability profile classifies the comparison as ineligible and reports `overall_finding_status=UNAVAILABLE`. This directly contradicts:

- `evidence/validator.py:943-964`, which explicitly accepts a validated nested subdomain;
- `representation/subdomain.py`, which defines the controlled nesting contract;
- `orchestration/manifest.py:387-462`, which constructs subdomain alternatives and describes the estimand shift;
- `docs/SCIENTIFIC_VALIDATION.md:168`, which lists `spatial_subdomain` as fully executable.

The code therefore encodes two incompatible answers: the validator accepts a nested subdomain, while the profile normalizer refuses to compare any bbox change.

**Correction options (requires an owner decision record)**

1. **Treat a validated nested subdomain as eligible** with an explicit caveat that the estimand is a different (nested) geographic population and that no cross-domain inference is licensed. This matches the existing validator/manifest contract.
2. **Declare investigation-path subdomains unsupported** and fail closed at generation with a clear message, then align the docs and capability map. This preserves today's conservative behaviour but removes the capability claim.

Either way, add a test that pins the chosen semantics. Do not silently relax the domain check for arbitrary bbox edits; the nesting/grid-alignment validation must still run.

**MVP-blocking:** No for the core flow. It blocks the subdomain stability-profile capability and any mentor demonstration of it.

---

## 4. Confirmed P2 findings

### O1 — A second tenant's transformation provenance is silently dropped

**Severity:** P2 · **Confirmed by runtime reproduction** · **Not MVP-blocking**

**Location**

- `oceanx/oceanx_engine/orchestration/persistence.py:3658-3664` — `INSERT ... ON CONFLICT(transformation_id) DO NOTHING`.
- `oceanx/oceanx_engine/orchestration/persistence.py:3684-3702` — reads filter on `tenant_id` **and** `transformation_id`.
- Schema v5 at `persistence.py:1061-1062` declares `transformation_id TEXT PRIMARY KEY` only.

**Reproduction**

`scratch/audit_repro.py`, section `=== O1`, using an isolated temp DB:

```
tenant_alpha after own save: True
tenant_beta before save: False
tenant_beta after own save: False
tenant_alpha still owns row: True
```

**Impact**

When two tenants generate byte-identical transformations (same config content → same id), the second `save_transformation_record` returns success but persists nothing. Its `GET /api/v1/representations/transformations/{id}` returns 404, its list omits the record, and replay is impossible. No existing row is corrupted and tenant A is unaffected, but the failure is silent — the caller has no way to detect the loss.

**Correction**

Introduce schema v7 with a composite primary key `(tenant_id, transformation_id)` (or derive the stored id from tenant + content hash while keeping the public content id). Add a cross-tenant insert/read/replay regression test. This must be coordinated with the pending v3→v6 production migration and needs owner sign-off; it is deliberately not attempted in this audit.

**MVP-blocking:** No, unless multi-tenant transformation provenance/replay is demonstrated. Single-tenant use is unaffected.

---

### O5 — Directional reversal ignores standard errors in production

**Severity:** P2 · **Confirmed method gap** · **Decision-blocked (scientific output)**

**Location**

- `oceanx/oceanx_engine/analysis/stability.py:218-227` — `check_directional_reversal` accepts optional `se_base` and `se_alt`.
- `oceanx/oceanx_engine/analysis/stability.py:394-401` — the production call site passes neither, so the fixed floor `DEFAULT_NOISE_FLOOR = 0.002 °C/yr` stands in for statistical distinguishability.

**Reproduction**

`scratch/audit_repro.py`, section `=== O5`, with baseline `+0.004 °C/yr`, alternative `-0.004 °C/yr`, per-trend SE `0.003`:

```
no-SE reversal: (True, ...)
SE-aware reversal: (False, ...)
production classify status: DIRECTIONAL_REVERSAL
```

Each individual trend is insignificant at 95% (`0.004 < 1.96 × 0.003 = 0.00588`), yet production reports a directional reversal because both trends exceed the fixed 0.002 floor and have opposing signs.

**Impact**

Borderline noise can be promoted to a scientific reversal, overstating instability and feeding the reversal penalty in the RSI. The SE-aware code path exists and is tested in isolation, but no production caller uses it.

**Correction**

Pass the per-trend SEs from the paired inference result into the reversal check, or formally adopt the fixed-floor rule in a decision record with explicit justification. Either way, add regression tests with (a) individually insignificant opposing trends and (b) genuinely significant opposing trends, so the chosen semantics are pinned. This changes scientific classifications and therefore must not be made silently.

**MVP-blocking:** No, but it is scientifically material and must be disclosed in the validation documentation while unresolved.

---

### O6 — `UNSUPPORTED` runs are rated `INCONCLUSIVE`

**Severity:** P2 · **Confirmed reporting gap** · **Decision-blocked (report semantics)**

**Location:** `oceanx/oceanx_engine/stability/profile.py:125`.

```python
rating: DimensionStabilityLevel = "INCONCLUSIVE" if invalid else "NOT_ASSESSED"
```

**Reproduction**

`scratch/audit_repro.py`, section `=== O6`, builds an invalid comparison with `eligibility="MISSING_DATA"` and reason `"Run outcome is UNSUPPORTED_ANALYSIS"`:

```
dimension rating: INCONCLUSIVE | notes: ...
```

**Impact**

"Unsupported" (the analysis cannot be executed against this dataset/method) collapses into "inconclusive" (the analysis ran but uncertainty is too wide). Reports and dimension ratings therefore overstate what was actually assessed, and the two required outcomes cannot be distinguished by a reader or a client.

**Correction**

Add a distinct `UNSUPPORTED` (or `NOT_ASSESSED` with an unsupported reason) dimension rating, propagate it through the profile payload, reporting text, and frontend types, and add a test that a reason carrying `UNSUPPORTED_ANALYSIS` does not become `INCONCLUSIVE`. This changes report semantics and needs a decision record.

**MVP-blocking:** No.

---

### O11 — Capability maps disagree across code, API, and docs

**Severity:** P2 · **Confirmed by inspection** · **Not MVP-blocking**

**Locations**

- `oceanx/oceanx_engine/representation/dimensions.py:161-187` — `DIMENSION_CAPABILITIES` marks `spatial_subdomain` as `IMPLEMENTED_AND_EXECUTABLE`, `temporal_window` as `PARTIALLY_IMPLEMENTED`, `depth_regime` as `UNSUPPORTED`, `source_composition` as `SCHEMA_ONLY`.
- `oceanx/api/services/dataset_service.py:724-765` — `get_representation_capabilities` returns a different dimension set (`temporal_resolution`, `spatial_resolution`, `sampling_density`, `multi_sensor_satellite`, `in_situ_argo`, `depth_representation`) and never mentions `spatial_subdomain`, `temporal_window`, or `source_composition`.
- `docs/SCIENTIFIC_VALIDATION.md:161-174` — states 4 of 7 fully executable, including `spatial_subdomain`.

**Impact**

The engine, the API, and the documentation answer "what is supported?" differently. This audit confirms that subdomains work on the experiment path but fail on the investigation path (O2/O3), so neither a flat "supported" nor a flat "unsupported" is accurate without naming the path. Clients and mentors cannot rely on a single capability answer.

**Correction**

Define one canonical capability source (ideally `DIMENSION_CAPABILITIES` plus per-path overrides), make the API serialize it, make the docs reference it, and add a contract test that the API payload and the engine map agree. Until then, capability text must say "experiment path only" for subdomains.

**MVP-blocking:** No, but it weakens the honest-reporting goal.

---

## 5. P3 and product decisions

### O12 — Public catalogue banner contradicts the authentication gate

**Severity:** P3 · **Confirmed by inspection** · **Pre-existing E2E failure**

`frontend/src/views/MultisourceView.tsx` gates the catalogue query on `enabled: isAuthenticated`, while the banner states that the public multisource catalogue is visible. The unit test (`frontend/src/test/frontend.test.tsx:1959`) asserts the catalogue is **not** fetched when unauthenticated; the opt-in E2E (`frontend/e2e/multisource_auth.spec.ts:227`) expects it to render. The `/sources/catalog` endpoint is public, static data.

**Correction:** product decision. Preferred: drop the `isAuthenticated` gate and update the unit test. Alternative: change the banner text and the E2E expectation. Either way, make the two test layers agree.

**MVP-blocking:** No.

### O10 — `.env.example` can switch Docker Compose to development mode

**Severity:** P3 · **Static risk; not runtime-verified (Docker unavailable)**

`.env.example` sets `OCEANX_ENV=development` and `OCEANX_DEV_MODE=1`; `docker-compose.yml` substitutes `${OCEANX_ENV:-production}` and `${OCEANX_DEV_MODE:-0}` from `.env`. Copying the example to `.env` — the documented local workflow — therefore runs the container in development mode rather than the production-safe default. The file is clearly labelled "LOCAL DEVELOPMENT ONLY", so this is a deployment footgun rather than a code defect.

**Correction:** separate development/production env examples, or add a compose-level guard that refuses `OCEANX_DEV_MODE=1` when `OCEANX_ENV=production`. Document the correct copy step.

**MVP-blocking:** No.

---

## 6. Honest limitations (not defects)

### O4 — Source composition / observation subsets are schema-only

Leave-one-source-out configurations have no production caller, and composition changes are always `NOT_COMPARABLE`. This is an explicitly documented feature gap (`docs/SCIENTIFIC_VALIDATION.md:170`), reported as `SCHEMA_ONLY`/`UNSUPPORTED` rather than silently faked. No code change is required for the MVP; the limitation must remain visible in reports and must not be described as an executable dimension.

### Canonical RSI mismatch

The governance value `0.5959143907173985` is not reproducible from the committed arithmetic; the reproducible mean is `0.5995581764290283` (difference `0.0036437857116298`). The documentation already marks this **unresolved** and describes the RSI as provisional descriptive guidance, not decision-approved. It must not be resolved by editing evidence or by redefining the metric post hoc. Resolution requires a scientific decision record that identifies the authoritative derivation.

### Seasonal calibration gate

The predeclared corridor is `0.005 ≤ rate ≤ 0.015`. The MA(1) `theta=+0.40` holdout observed `60/3982 = 1.5068%` (Wilson 95% CI `1.17%–1.93%`), whose upper bound exceeds the `1.5%` ceiling. The gate is therefore `CALIBRATION_NOT_ACCEPTED`. This is a scientific acceptance failure, not a software defect; no threshold was relaxed and none should be.

### RSI / evidence boundary

The committed evidence establishes implementation behaviour, not a validated scientific claim. `SCIENTIFICALLY_VALIDATED = 0` and overall classification `INCONCLUSIVE` remain the correct governance statements.

---

## 7. Operational acceptance constraint (E1)

**Severity:** P1 for local acceptance · **Not a code defect**

The worktree DB is at **schema v3** (rows 1, 2, 3) while the code expects **v6**. Read-only inspection found 286 experiments, 1,410 representations, 1,128 comparisons, and 2,517 artifact rows. All 2,517 stored artifact paths exist, but they point into the **original checkout**:

```
C:\Users\admin\Desktop\Mini-Project\data\artifacts\<tenant>\<experiment>\...
```

The worktree `data/artifacts` directory is empty. Consequences:

1. Starting the API with `OCEANX_DEV_MODE=1` would auto-migrate the only real DB (a verified backup is taken first, but the schema change is still implicit). **Do not do this.**
2. With the default `OCEANX_DB_MIGRATION_POLICY=manual`, startup fails closed with `SchemaMigrationRequiredError` — correct behaviour, but it blocks local acceptance until an explicit migration is run.
3. Even with a migrated DB, artifact downloads through the worktree API fail the containment check because the stored files are outside the configured worktree artifact root.

**Safe acceptance procedure**

1. Copy `data/oceanx_experiments.db` to a scratch location; never migrate the original.
2. Either copy the original artifact tree into the worktree or set `OCEANX_ARTIFACT_DIR` to the existing artifact root for read-only acceptance.
3. Run the migration CLI on the **copy** with its backup enabled, or keep `manual` and demonstrate the fail-closed startup as evidence.
4. Record the exact DB copy hash, schema version, and artifact root in the acceptance log.

No database write was performed during this audit.

---

## 8. What was verified clean

- **Tenant isolation:** every API router reviewed uses `get_current_tenant`/`require_role`; artifact download re-checks experiment ownership and tenant scope; transformation reads filter by tenant (except the O1 collision described above).
- **Artifact containment:** resolved paths must stay under the experiment directory; symlink/junction checks and SHA-256 verification are present.
- **F1 NetCDF locking:** the shared lock is used by runner writes, cache loads, ARGO/RAMA parsing, multisource reads, and the ingestion script; the AST drift guard and behavioural tests pass.
- **F2 artifact identity:** ids are experiment-scoped; persistence refuses cross-experiment reassignment; the repair tool is read-only by default.
- **F3 seasonal payload:** the workbench sends `[["JJAS"], ["DJF"]]`; the backend contract test passes.
- **F4 registered-experiment window guard:** temporal windows/seasons fail closed on the registered experiment path with a pointer to controlled investigations.
- **F5 hardening:** UNC/device screening precedes resolution, the allowlist is lexical, the resolved target must retain a NetCDF extension, development keys are blocklisted, expensive POST patterns match real routes, and the drift guard passes.
- **Rate limiting / CORS:** identity is peer-address based; CORS rejects `*` with credentials and warns when production uses the development allowlist.
- **Frontend:** 78/78 unit tests pass; no `dangerouslySetInnerHTML`; credentials live in `sessionStorage`, not `localStorage`.
- **No dangerous primitives:** no `eval`, `pickle.loads`, `yaml.load`, `os.system`, or `shell=True` under `oceanx/`.

---

## 9. Decision dependency map

| Decision | Findings affected | Consequence of deferral |
|---|---|---|
| Is a nested subdomain "the same evidence re-represented"? | O3 (and O2 once labelled) | Subdomain stability profiles stay `UNAVAILABLE`; capability claim must say "experiment path only" |
| Should reversal use per-trend SEs instead of the fixed floor? | O5 | Borderline reversals can be overstated; disclose as provisional |
| Should reports distinguish `UNSUPPORTED` from `INCONCLUSIVE`? | O6 | Dimension ratings overstate what was assessed |
| Apply schema v7 composite transformation key? | O1 | Code and scratch-DB migration fixed in the working tree (§11); applying it to the production DB still needs owner/ops approval under E1 |
| Resolve canonical RSI provenance? | RSI mismatch | RSI remains non-reproducible and provisional |
| Public catalogue without authentication? | O12 | Banner and tests stay contradictory |
| Migrate production DB and repair artifacts? | E1 / F2 recovery | Local acceptance needs a copy/workaround; 874 historical artifact rows remain unrestored in the real DB |

---

## 10. Acceptance verdict

- **Core software MVP:** **PASS with conditions.** No P0 defect; 1,296 backend tests and 78 frontend tests pass; the primary experiment path is functional.
- **Subdomain capability claim:** **FAIL on the investigation path** (O2 + O3); **PASS on the experiment path**. The docs must not claim a single flat "fully executable" status until the decision is made.
- **Scientific claim readiness:** **NOT READY** by design — `INCONCLUSIVE`, `CALIBRATION_NOT_ACCEPTED`, RSI unresolved, O5/O6 decision-pending. This is already the documented governance position and must remain so.
- **Local acceptance environment:** **BLOCKED until E1's safe procedure is followed** (DB copy + artifact root). No production data was modified.

**Single next action:** obtain the owner decisions in §9, then either implement or explicitly downgrade O3; keep all remediation uncommitted until the final local release step.

---

## 11. Prompt 2 remediation log

### O2 — FIXED in the working tree (uncommitted)

**Change:** `ControlledRepresentationGenerator` now keeps subdomain bounding boxes in a separate `subdomain_specs` list instead of merging them into `spatial_specs`. One-factor subdomain candidates are emitted with:

- `dimension_role="spatial_subdomain"`;
- a coordinate-bearing name (`1D Spatial Subdomain 6-14°N, 81-89°E`);
- unchanged grid resolution (0.25°) and cadence (daily).

Subdomains are not multiplied into 2D/3D combinations: the validator requires the exact `spatial_subdomain` role for any bounding-box change, so those combinations were always rejected. Resolution candidates keep the existing `spatial_resolution` role and naming.

**Regression tests:** `tests/orchestration/test_spatial_subdomain_generation.py` (new, 3 tests):

1. a generated subdomain is accepted with the explicit role and validator warning `COMP_EXPLICIT_NESTED_SUBDOMAIN`;
2. a resolution candidate keeps `spatial_resolution` and its `1D Spatial (...)` name;
3. a mixed request produces zero rejected candidates and exactly one one-factor subdomain.

**Verification:**

| Step | Command | Result |
|---|---|---|
| RED (before fix) | `pytest tests/orchestration/test_spatial_subdomain_generation.py -q` | 2 failed (1 rejected subdomain; 3 rejected 2D combinations) |
| GREEN (after fix) | same | 3 passed, exit 0 |
| Related suites | subdomain generation + manifest + e2e + protocol contract + controlled 2D test | 15 passed, exit 0 |

**Residual interaction:** fixing the label means generated subdomain configurations now validate for the **experiment path**, which already had explicit subdomain support. A controlled-investigation stability profile built from them still returns `INELIGIBLE_DOMAIN` (`O3`), so the investigation path remains decision-blocked and must be described as "experiment path only" until O3 is resolved. O2 is therefore closed as a labelling/validation defect, not as a claim that every subdomain profile is now available.

**Not changed:** no scientific threshold, validator rule, normalizer semantics, or stored evidence was modified. The change is uncommitted, as required until the final local release step.

---

### O1 - FIXED in the working tree (uncommitted)

**Original behaviour:** `transformation_records` was keyed on `transformation_id TEXT PRIMARY KEY`. The ID is content-addressed (`make_transformation_id`) from the parent/output configuration content and the dimension, so two tenants running byte-identical configurations derive the same ID. The insert used `ON CONFLICT(transformation_id) DO NOTHING`, so the second tenant's `record()` succeeded silently while persisting nothing. That tenant then received 404 from the read/replay endpoints for its own transformation.

**Root cause:** a scientific identity (content hash) was also used as the database ownership key. Provenance content is global, but record ownership is tenant-scoped.

**Fix:**

- `ExperimentDatabase.SCHEMA_VERSION` is now `7`.
- `_apply_schema_v7` rebuilds `transformation_records` with `PRIMARY KEY (tenant_id, transformation_id)`, copying every existing row verbatim before renaming the new table. It also recreates the two tenant-prefixed lookup indexes.
- The insert conflict target is now `ON CONFLICT(tenant_id, transformation_id) DO NOTHING`.
- The generator and public API keep the content-addressed ID unchanged; only the database namespace is tenant-scoped.

**Files:** `oceanx/oceanx_engine/orchestration/persistence.py` (schema version, v7 migration, conflict target), `tests/orchestration/test_transformation_tenant_isolation.py` (new), `tests/orchestration/test_migration_v3_to_v6.py`, `tests/orchestration/test_migration_policy.py`, `tests/orchestration/test_controlled_investigation_engine.py` (version expectations).

**Regression coverage (4 new tests):**

1. two tenants independently own and replay the same content-addressed transformation (two raw rows, same `canonical_sha256`);
2. a tenant cannot read, overwrite, or claim another tenant's record, and cross-tenant replay raises `KeyError`;
3. a tenant's own record is immutable on duplicate save (unchanged payload and one raw row);
4. a populated v6 database upgrades to v7 without losing the legacy record and gains the composite key.

**Verification:**

| Step | Command | Result |
|---|---|---|
| RED (before fix) | `pytest tests/orchestration/test_transformation_tenant_isolation.py -q` | 3 failed of 4 (cross-tenant ownership, isolation, v7 migration) |
| GREEN (after fix) | same | 4 passed, exit 0 |
| Migration + isolation suites | `pytest tests/orchestration/test_transformation_tenant_isolation.py tests/orchestration/test_migration_v3_to_v6.py tests/orchestration/test_migration_policy.py -o addopts="-ra"` | **41 passed in 12.87s**, exit 0 |
| Adjacent integrity/representation/API suites | `pytest tests/test_data_integrity_remediation.py tests/orchestration/test_controlled_investigation_engine.py tests/orchestration/test_representation_generators.py tests/orchestration/test_phase3_multidim_pipeline.py::test_api_phase3_capabilities_and_validation tests/api/test_phase4a_workspace.py -o addopts="-ra"` | **18 passed, 1 warning in 89.71s**, exit 0 |

**Limitations / approval status:** the production database is still schema v3 and untouched. This build expects v7, so starting it in development mode would auto-migrate the real database; that must not be done outside the approved E1 procedure (DB copy + artifact root). The v3 -> v7 upgrade is covered only on scratch databases in `tmp_path`; the production migration remains an owner/ops action with the existing pre-migration backup. No scientific threshold, formula, or canonical ID definition changed.

---

### O11 - FIXED in the working tree (uncommitted)

**Original behaviour:** the API's `get_representation_capabilities()` returned a hand-maintained map with six legacy keys. It never mentioned `spatial_subdomain`, `temporal_window`, or `source_composition`, and its statuses were not derived from the engine's `DIMENSION_CAPABILITIES` / `capability_report()`. Clients and documentation could therefore read different, mutually inconsistent capability claims.

**Root cause:** duplicated capability truth. The engine taxonomy was authoritative for execution but the API was a second, independently edited source.

**Fix (`oceanx/api/services/dataset_service.py`):**

- `canonical_dimensions` is now serialized verbatim from `capability_report()`.
- Every canonical dimension is present in `dimensions`, annotated with `execution_capability` taken from `DIMENSION_CAPABILITIES`.
- New canonical entries carry honest notes, path scope, and limitations: `spatial_subdomain` (experiment path only, O3 investigation limitation), `temporal_window` (controlled-investigation path, partially implemented), `depth_regime` (source inspection only, no cross-depth TOST), `source_composition` (`SCHEMA_ONLY`).
- All legacy keys are preserved for existing clients. Unsupported/partial/schema-only capabilities map to `UNSUPPORTED` / `PARTIAL` / `SCHEMA_ONLY`; no dimension is advertised as `SUPPORTED` unless the canonical value is `IMPLEMENTED_AND_EXECUTABLE`.

**Files:** `oceanx/api/services/dataset_service.py`, `tests/representation/test_capability_map_contract.py` (new), `tests/orchestration/test_phase3_multidim_pipeline.py` (API assertions extended).

**Regression coverage (5 new tests + API assertions):**

1. the API serializes `capability_report()` verbatim and covers all seven canonical dimensions;
2. each dimension's `execution_capability` and status match the engine;
3. no `SUPPORTED` entry exists without `IMPLEMENTED_AND_EXECUTABLE`, and depth/source-composition/temporal-window keep their conservative capabilities;
4. all legacy keys remain;
5. `spatial_subdomain` states `path_scope="experiment"` and its investigation limitation.

**Verification:**

| Step | Command | Result |
|---|---|---|
| RED (before fix) | `pytest tests/representation/test_capability_map_contract.py -q` | 4 failed of 5 (missing canonical map, missing dimensions, missing `execution_capability`) |
| GREEN (after fix) | same | 5 passed, exit 0 |
| Taxonomy suites | `pytest tests/representation/test_capability_map_contract.py tests/representation/test_dimension_taxonomy.py -o addopts="-ra"` | **73 passed in 2.43s**, exit 0 |
| API capability test + workspace suite | `pytest tests/orchestration/test_phase3_multidim_pipeline.py::test_api_phase3_capabilities_and_validation tests/api/test_phase4a_workspace.py` | 2 passed, exit 0 |

**Limitations / approval status:** this aligns reporting with the existing engine taxonomy; it does not change what the engine can execute. The `spatial_subdomain` investigation limitation and the `temporal_window` partial status remain scientific/product decisions (`O3`, `O5`) and are stated, not resolved. No threshold, formula, or canonical RSI value changed.

---

### O10 / O12 - DOCUMENTED decision briefs (no fix applied, approval required)

**O12 - public catalogue gated in the SPA.** The backend `/api/v1/sources/catalog` is public (no tenant dependency), but the frontend enables the catalogue query only when `isAuthenticated`, while its unauthenticated banner says "Public multisource catalog and NOAA spatial overlay are visible". The same gate covers `/dataset/grid-sample`, which *is* authenticated, so that half of the banner is accurate. The unit test (`frontend/src/test/frontend.test.tsx`, ~line 1959) asserts that no unauthenticated catalogue fetch occurs; the opt-in Playwright spec (`frontend/e2e/multisource_auth.spec.ts`, ~line 227) expects the NOAA catalogue entry to render. The unit and E2E layers therefore encode different intended products.

**Decision required:** choose one policy -

1. **Public catalogue in the SPA:** remove the `isAuthenticated` gate from `catalogQ`, keep it on datasets/grid, and update the unit test. Consistent with the public backend route.
2. **Authenticated-only product:** keep the gate, change the banner text to require sign-in, and update the E2E expectation. This changes no backend access control.

No code or policy was changed because either direction changes the product's public/authenticated surface, which requires explicit owner approval.

**O10 - `.env.example` can switch Compose to development mode.** `.env.example` sets `OCEANX_ENV=development` and `OCEANX_DEV_MODE=1`, and `docker-compose.yml` substitutes `${OCEANX_ENV:-production}` / `${OCEANX_DEV_MODE:-0}` from `.env`. Copying the example to `.env` - the documented local workflow - therefore runs the container in development mode with seeded development credentials instead of the production-safe defaults. The startup guard only rejects `OCEANX_ENV=production` with `OCEANX_DEV_MODE=1`, so this combination starts successfully. The risk is configuration-level and was not runtime-verified against a running container.

**Decision required:** choose one policy -

1. **Separate local template:** keep `.env.example` production-safe (`production` / `0`) and add a clearly named local-development template (for example `.env.local.example`) with the development values.
2. **Explicit override template:** keep the development values but rename the file and update the documentation so `cp .env.example .env` is no longer the instructed path.
3. **Startup guard extension:** also reject development mode when Compose-managed production defaults are present. This is behaviour change in deployment safety and needs sign-off.

No file was changed because the compose defaults are an approved deployment baseline.

**Verification for O10/O12:** findings verified by code inspection - `oceanx/api/routes/sources.py:130` (public catalogue), `oceanx/api/routes/dataset.py:73-79` (authenticated grid sample), `frontend/src/views/MultisourceView.tsx:52-68,269-272` (gates and banner), `frontend/src/test/frontend.test.tsx:1955-1965` (unit expectation), `frontend/e2e/multisource_auth.spec.ts:206-229` (E2E expectation), `.env.example:17,21` and `docker-compose.yml:15,26` (substitution). No runtime container was launched and no policy was altered.

**Status:** decision-pending with the owner. These are the only two items in this log with no code change.

---

## 12. Prompt 3 remediation log (all decisions implemented)

**Date:** 2026-12-10
**Branch:** `reconcile/local-improvements`
**Base HEAD:** `ff82311ff6a13daa4619fd03a6dc310fe0af5953`

Every item previously marked "decision-pending" in §11 has now been implemented
under the approved decisions. Nothing in this section changes a threshold, a
calibration parameter, a holdout result, the canonical RSI value, or the
governance classification.

### 12.1 Status table

| ID | Decision | Status | Primary evidence |
|---|---|---|---|
| O1 | Tenant-scoped transformation records (`(tenant_id, transformation_id)`, schema v7) | **Implemented** | `orchestration/persistence.py`; `tests/orchestration/test_transformation_tenant_isolation.py` |
| O2 | Generated subdomain candidates labelled `spatial_subdomain`, one factor only, never `spatial_resolution` | **Implemented** | `representation/generators/protocol.py`; `tests/orchestration/test_spatial_subdomain_generation.py` |
| O3 | Nested subdomains eligible only with an explicit role and a different-geographic-estimand qualification; incompatible support rejected; bboxes/areas/nesting/coverage recorded | **Implemented** | `stability/normalizer.py`, `stability/comparator.py`, `stability/profile.py`, `stability/reporting.py`; `tests/analysis/test_spatial_support_and_unsupported.py` |
| O5 | Reversal requires opposite signs and both estimates distinguishable from zero under `max(noise_floor, 1.96*SE)`; missing/invalid SE blocks reversal | **Implemented** | `analysis/stability.py`; `tests/analysis/test_uncertainty_aware_reversal.py` |
| O6 | `UNSUPPORTED` separated from `INCONCLUSIVE` through profile, API, report, and frontend; excluded from stability/instability/RSI counts | **Implemented** | `stability/*`, `orchestration/investigation_engine.py`, frontend client/components/views; `tests/analysis/test_spatial_support_and_unsupported.py`; `frontend/src/test/unsupported_status_rendering.test.tsx` |
| O10 | Production-safe Compose defaults; development requires an explicit override file | **Implemented (static verification)** | `docker-compose.yml`, `docker-compose.dev.yml`, `README.md`; `tests/security/test_production_hardening.py` |
| O11 | One canonical capability map consumed by API/docs/tests; stale subdomain limitation corrected | **Implemented** | `representation/dimensions.py`, `api/services/dataset_service.py`; `tests/representation/test_capability_map_contract.py` |
| O12 | Catalogue remains authenticated; banner corrected; frontend/backend/E2E aligned | **Implemented** | `api/routes/sources.py`, `frontend/src/views/MultisourceView.tsx`; `tests/api/test_phase4b_multisource.py`; `frontend/src/test/def036_multisource_history.test.tsx` |
| E1 | Acceptance on a byte-identical database copy with a read-only artifact tree | **Executed** | `docs/validation/LOCAL_ACCEPTANCE_DATABASE_PROTOCOL.md`; `scratch/acceptance_e1_verify.py`; `scratch/acceptance_e1_api_smoke.py` |

### 12.2 O3 semantics as implemented

| Baseline bbox | Alternative bbox | Declared role | Relationship | Eligible? | Qualification |
|---|---|---|---|---|---|
| Present | Equal | any | `SAME_SUPPORT` | Yes | None |
| Absent | Absent | any | `SAME_SUPPORT` | Yes | None |
| Present | Strictly nested, strictly smaller | `spatial_subdomain` | `NESTED_SUBDOMAIN` | Yes | Different geographic estimand (restricted support) |
| Present | Strictly nested | any other role | `INCOMPATIBLE_SUPPORT` | No | `INELIGIBLE_DOMAIN` |
| Present | Partial overlap / disjoint / larger | any | `INCOMPATIBLE_SUPPORT` | No | `INELIGIBLE_DOMAIN` |
| Present | Missing (or missing to present), no declared spatial change | any | `UNKNOWN_SUPPORT` | Yes | "Identical support unconfirmed" + profile warning |
| Declared subdomain | Missing/unverifiable bbox | `spatial_subdomain` | `INCOMPATIBLE_SUPPORT` | No | `INELIGIBLE_DOMAIN` |

The comparison record stores both bounding boxes, both areas, nesting status,
area fraction, changed-support status, and the human-readable qualification. The
profile and report surface a nested-subdomain warning; a nested result is never
reported as same-estimand stability.

### 12.3 O5 implementation and fixture reconciliation

`classify_finding_stability` now passes `paired_result.se_baseline` and
`paired_result.se_alternative` into `check_directional_reversal`. A missing,
non-finite, zero, or negative SE on either side returns "no reversal" with an
explicit reason; it never silently confirms a reversal. Production call sites
populate both SEs from the paired bootstrap (`analysis/paired.py:462-463`).

Two pre-existing synthetic fixtures were constructed before O5 and no longer
represented a statistically established reversal:

| Fixture | Measured baseline | O5 floor | Cause | Fix |
|---|---|---|---|---|
| `tests/analysis/test_benchmark_suite.py` CASE_D | `+0.01499` | `0.02774` | Shared noise realization depressed the measured trend below `1.96*SE` | Reduced synthetic noise `0.05` to `0.02`, preserving the declared `+0.035 / -0.020` ground truth |
| `tests/analysis/test_synthetic_scenarios.py` scenario 2 | `+0.04782` | `0.05729` | Shared noise realization depressed the measured trend below `1.96*SE` | Reduced synthetic noise `0.10` to `0.02`, preserving the declared `+0.030 / -0.020` ground truth |

The assertions were **not** weakened: both tests still require
`is_directional_reversal is True`; the synthetic ground truth was made strong
enough to satisfy the approved definition. No production threshold changed.

### 12.4 O6 boundaries

- `UNSUPPORTED` is a distinct eligibility and comparison category.
- Unsupported runs are excluded from valid-comparison, stability, instability,
  and RSI evidence, including the RSI coverage denominator.
- The report publishes `unsupported_count` separately from
  `inconclusive_count`.
- The frontend renders `UNSUPPORTED_ANALYSIS` distinctly from `INCONCLUSIVE`.
- Historical records are read as stored; this work does not rewrite them.

### 12.5 O10/O12 deployment and auth notes

- Base `docker-compose.yml` hardcodes `OCEANX_ENV=production`,
  `OCEANX_DEV_MODE=0`, and `OCEANX_DB_MIGRATION_POLICY=manual`.
- `docker-compose.dev.yml` is the only opt-in to development mode, automatic
  migration, and interactive docs.
- Docker is not installed on this host, so Compose was verified statically and by
  the production fail-closed startup check, not by launching a container.
- The catalogue route requires `get_current_tenant`; unauthenticated access is
  `401`. The frontend banner and tests now state the authenticated behaviour.
- `.env.example` edits remain denied by the host permission layer; the base
  Compose file's hardcoded production values prevent a copied `.env` from
  switching the container to development mode.

### 12.6 E1 acceptance summary

| Item | Result |
|---|---|
| Copy SHA-256 before migration | `687C280D9B8B4FB80463C5A776E230F20EB5955B0A09170CF2D4C83965E4089D` (identical to source) |
| Copy size | `21,262,336` bytes |
| Migration | v3 to v7, verified backup `fe257560aa1850b747b092ca782cf653e48e1fd4b11cf19af1f620cc93ac7a63` |
| Structural acceptance | `PASS` - integrity `ok`, 0 FK violations, 0 orphans, 2,517/2,517 artifact files present |
| API acceptance | `PASS` - health/catalogue/experiments/summary/artifacts/results/comparisons/report; catalogue `401` unauthenticated, `200` authenticated |
| Real DB after acceptance | SHA-256 unchanged |
| Artifact repair `--apply` | Not run |

Full command ledger and outcomes are in
`docs/validation/OCEANX_MVP_VALIDATION_REPORT.md` §5 and
`docs/validation/LOCAL_ACCEPTANCE_DATABASE_PROTOCOL.md`.

---

## 13. Prompt 4 live UI acceptance and remediation

**Scope:** final-tree running application on `127.0.0.1:8000` (E1 copy,
`scratch/acceptance_e1/oceanx_experiments.db`) and `127.0.0.1:5173`, using the
shared original artifact tree. Existing artifacts were read only; two new
experiment directories were added by the acceptance runs. The real database was
never opened for writes. No scientific threshold, result, or governance
statement was changed.

### 13.1 Findings and disposition

| ID | Finding | Severity | Disposition |
|---|---|---|---|
| UI-1 | Replay started while an experiment was still `RUNNING` produced a false `NUMERICAL_MISMATCH` (`rep_68e24d24161f`, max diff 2.8356); the same experiment replayed `VERIFIED` with 0.0 diff after completion (`rep_aede146be54d`) | P1 (reproducibility hazard) | **FIXED** - service rejects non-terminal experiments in both replay paths; Provenance control disabled with "Awaiting Run Completion"; deterministic regression test added |
| UI-2 | Demonstration-stepper control row overflowed the 390 px mobile viewport by 122 px on every page (document width 512 px) | P2 | **FIXED** - controls wrap below `xl`, select width-constrained, reference pill `xl`-only; re-measured 390/390 px, 0 offenders |
| UI-3 | Lazy Plotly boundary rendered an empty box during the first ~15 s chunk load | P3 | **FIXED** - visible "Loading chart runtime..." fallback; chart logic unchanged |
| UI-4 | Dataset Explorer appeared to hang in the first sweep | Not a defect | **DISMISSED** - cold load is 4.7 s (`info` 178 ms, `coverage` 1,532 ms, `grid-sample` 4,113 ms), longer than the 2.2 s sweep window; 2 charts render correctly |
| UI-5 | Default experiment selection is the latest run, which in the scratch DB is an unrelated failed test artifact | Not a defect | **ACCEPTED** product behaviour; the dashboard CTA creates a fresh, valid run |

### 13.2 Verification evidence

All live checks were run with `key-tenant-alpha` against the E1 copy; scratch
captures were kept under `scratch/ui_audit/` at the time and were superseded by
the final `scratch/final_audit/` evidence before cleanup. They are intentionally
untracked.

| Check | Result |
|---|---|
| 14-section desktop/mobile sweep | **PASS** - 0 console errors, 0 page errors, 0 HTTP >= 400 |
| Dashboard synthetic launch | **PASS** - `5f7de959-3206-4268-9cbf-583059ea0d42` COMPLETED/STABLE, RSI `0.9999999992163141`, 25.43 s |
| Report downloads | **PASS** - Markdown 15,341 B, JSON 94,917 B, CSV 870 B |
| Dataset and Configure validation | **PASS** - both date-range errors displayed as specified |
| Replay guard live check | **PASS** - HTTP 400 for a QUEUED/RUNNING run; UI disabled then re-enabled after completion |
| Backend restart recovery | **PASS** - URL state preserved, run completed, 15 artifact rows, no post-completion console/network failures |
| Workbench end-to-end | **PASS** - `inv_d661db6a2e67` COMPLETED/STABLE, RSI `0.9856018249215123`; replay `EXACT_REPLAY`, `max_abs_diff=0`, all six runs parity true |
| Docker Compose runtime | **BLOCKED** - Docker unavailable on this host; static hardening evidence only |
| In-app browser screenshots | **BLOCKED** - tab visibility limitation; headless Playwright used instead |
| Full backend suite rerun after the guard change | **NOT RUN** - the change is confined to two replay entry points; the replay files and the new regression test were run (**5 passed**), and the full suite passed on the prior tree |

### 13.3 Release state

- Implementation commit: `276524479bac1486333535dc2cc3623aefd2cf87`
- Documentation commit: follows on the same branch.
- Real DB SHA-256 unchanged: `687C280D9B8B4FB80463C5A776E230F20EB5955B0A09170CF2D4C83965E4089D`.
- Original artifact tree: existing files unchanged; 2 new experiment directories
  (`5f7de959-3206-4268-9cbf-583059ea0d42`, `26d3a9fc-f7b6-4195-9a8d-cf50059472b0`)
  with 15 files each were added by the live acceptance runs.
- Branch `reconcile/local-improvements`; no push, merge, PR, reset, or history
  rewrite at the time of this section. The branch was later pushed without force
  under explicit user authorization; see §14.3.

---

## 14. Prompt 5 final demonstration hardening (2026-12-11)

### 14.1 Findings and fixes

| ID | Finding | Severity | Disposition |
|---|---|---|---|
| UI-6 | Six views overflowed narrow viewports at 320/390 px: Execution Monitor, Reports, Interpretation, Provenance, Multisource, Evaluation Platform. Wide tables, fixed-width controls, and non-wrapping flex rows pushed the document wider than the screen. | P2 | **FIXED** — responsive table wrappers, `min-w-0`/`flex-wrap`, and width-constrained controls; 56-view sweep at 320/390/768/1024 px reports 0 overflows |
| T-1 | `pytest tests/regression` failed collection when run standalone: `ImportError: cannot import name 'HarmonicRegression' from partially initialized module 'oceanx.oceanx_engine.regression.harmonic'`. Cycle: `regression.harmonic → analysis.contracts → analysis.__init__ → analysis.hac/bootstrap/paired → regression.harmonic`. Normal app startup masked it through a different import order. | P1 (test integrity; latent runtime fragility) | **FIXED** — lazy `HarmonicRegression` imports in `analysis/hac.py`, `analysis/bootstrap.py`, `analysis/paired.py`; `test_regression_package_imports_standalone_without_cycle` added; regression suite 96/96 |

No P0 defect was found. No threshold, calibration parameter, scientific value,
stored result, or governance classification was changed.

### 14.2 Verification evidence

| Check | Result |
|---|---|
| Frontend unit/component | **9 files, 83/83 passed, exit 0** (includes new selector regressions) |
| Frontend production build | **exit 0** (pre-existing Plotly chunk-size warning only) |
| Responsive E2E guard | **passed** — `frontend/e2e/responsive_layout.spec.ts` |
| Responsive sweep | **56/56 views, 0 overflows, 0 console/page errors** at 320/390/768/1024 px (`scratch/final_audit/prod/responsive_sweep.json`) |
| Backend regression suite | **96/96 passed** after the import fix (`scratch/final_audit/backend_regression_final3.txt`) |
| Backend API + security | **231 passed, 2 skipped** (symlink creation not permitted), 1 real_noaa deselected (`scratch/final_audit/backend_api_security_final2.txt`) |
| Full backend suite | Prior complete run **1,334 passed, 4 skipped**; the fresh rerun was stopped by the 40-minute shell limit at 48% with zero failures and is not counted as a pass |
| 15-step browser demonstration | **16/16 checks passed** on `127.0.0.1:8021`; 0 console errors, 0 page errors, 0 failed responses (`scratch/final_audit/demo/demo_15_ui.json`) |
| Acceptance security probe | **48/48 passed**, including cross-tenant ARGO/RAMA source reads returning 404 (`scratch/final_audit/security_acceptance/security_probe.json`) |
| Real report downloads | Markdown `17,392 B`; JSON `285,845 B`; CSV `895 B` |
| Acceptance DB | `61642199C19CBF3A3B84533808A25C6C9667914A25A7E941BCE576892662F30A`, `21,843,968 B` — unchanged |
| Real DB | `687C280D9B8B4FB80463C5A776E230F20EB5955B0A09170CF2D4C83965E4089D` — unchanged |
| Cache manifest | `C29E54668DE799363CA2650A0D22D1E3E86AE0B867EF0BFE53CB6C76F62BE1A5` — unchanged |
| Original sources catalogue | `C7E91FFBFEF76B4691D07677197CC2B1ED6F5E0D1509154156272BE055A6EF43` — unchanged |

The demonstration used the original artifact tree and the original 1,826-file
cache read-only. ARGO/RAMA metadata came from
`scratch/acceptance_e1/sources_live`, a byte-identical copy of the original
catalogue (`C7E91FFB...EF43`), so the inventories could be displayed without
writing to the production sources directory.

### 14.3 Release state and cleanup

- Final hardening commits: `be9c0310ec1ba5e77b3c17529969f1444618f09f` (six
  responsive views, responsive E2E guard, frontend selector tests) and
  `831d2d8909db10709a653bcee6511c923aec888a` (lazy-import fix, standalone-import
  regression test). This documentation commit records the final evidence.
- Branch pushed to `origin` without force after the final commit; no merge, PR,
  reset, or history rewrite.
- Generated-file cleanup removed only git-ignored scratch/output trees:
  superseded `scratch/ui_audit`, the duplicated nested audit output, old UI probe
  scripts and error logs, `.pytest_temp` (≈852 MB), `.pytest_cache`, all
  `__pycache__`, `frontend/test-results`, and `frontend/playwright-report`.
- Preserved: `scratch/acceptance_e1` (acceptance DB, backup, sources copy),
  `scratch/final_audit` final evidence, `data/` (real DB, cache, sources,
  artifacts reference), `frontend/dist`, `frontend/node_modules`, and every
  tracked file.
- Real database, acceptance database, cache manifest, and original sources
  catalogue remained byte-identical throughout.
