# OceanX Database Structure

- **Engine:** SQLite (WAL mode)
- **Schema version:** 7 (via `oceanx-migrate`)
- **Path:** Configured independently; production path at `data/oceanx_experiments.db` (read-only in worktree)

Migrations are explicit. The application does not silently upgrade a database.
Run `python -m oceanx.oceanx_engine.orchestration.migrate` to apply pending migrations.

---

## Tables

### `schema_version`
Tracks the applied migration version. Single row; `version = 7`.

---

### `experiments`
One row per registered experiment (a full analysis specification run).

| Column | Type | Description |
|---|---|---|
| `experiment_id` | TEXT PK | UUID experiment identifier |
| `name` | TEXT | Human-assigned label |
| `manifest_hash` | TEXT | SHA-256 of the full analysis manifest (seed, parameters, rep specs) |
| `status` | TEXT | `QUEUED`, `RUNNING`, `COMPLETED`, `FAILED` |
| `is_full_success` | INT | 1 when every representation completed successfully |
| `is_partial_scientific_failure` | INT | 1 when at least one rep is UNSUPPORTED or INVALID |
| `created_at_utc` | TEXT | ISO-8601 creation time |
| `started_at_utc` | TEXT | ISO-8601 start time |
| `completed_at_utc` | TEXT | ISO-8601 completion time |
| `duration_seconds` | REAL | Wall-clock seconds |
| `tenant_id` | TEXT | Owning tenant (enforced server-side) |

---

### `representations`
One row per alternative representation within an experiment.

| Column | Type | Description |
|---|---|---|
| `experiment_id` | TEXT FK→experiments | Parent experiment |
| `rep_id` | TEXT | Representation identifier (e.g. `REP_1`, `REP_3`) |
| `status` | TEXT | `COMPLETED`, `FAILED`, `UNSUPPORTED`, `INVALID` |
| `validation_passed` | INT | 1 if configuration was accepted |
| `regional_trend` | REAL | HAC trend estimate (°C/yr) |
| `hac_se` | REAL | HAC standard error |
| `seasonal_amplitude` | REAL | Fitted annual-cycle amplitude |
| `seasonal_phase_rad` | REAL | Phase (radians) |
| `config_json` | TEXT | Full evidence configuration JSON |
| `result_json` | TEXT | Full result payload JSON |

---

### `comparisons`
One row per baseline-vs-alternative comparison.

| Column | Type | Description |
|---|---|---|
| `experiment_id` | TEXT FK | Parent experiment |
| `comparison_id` | TEXT | Unique comparison identifier |
| `baseline_id` | TEXT | Baseline rep ID |
| `alternative_id` | TEXT | Alternative rep ID |
| `changed_dimension` | TEXT | Canonical dimension name |
| `status` | TEXT | `COMPLETED`, `FAILED` |
| `delta_trend` | REAL | trend_B − trend_A (°C/yr) |
| `paired_se` | REAL | Paired bootstrap SE |
| `tost_p_value` | REAL | TOST equivalence p-value |
| `stability_status` | TEXT | `STABLE`, `UNSTABLE`, `INCONCLUSIVE`, `DIRECTIONAL_REVERSAL`, `INVALID` |

---

### `evidence_configurations`
Versioned evidence configurations (baseline and alternative specs).

| Column | Type | Description |
|---|---|---|
| `config_id` | TEXT | Canonical config identifier |
| `version` | INT | Monotonically increasing version |
| `name` | TEXT | Human-readable label |
| `role` | TEXT | `baseline`, `alternative`, `standalone` |
| `parent_baseline_id` | TEXT | Config ID of the baseline this was derived from |
| `config_hash` | TEXT | SHA-256 of the full config JSON |
| `representation_hash` | TEXT | SHA-256 of only the representation spec |
| `tenant_id` | TEXT | Owning tenant |

---

### `evidence_validation_history`
Immutable validation results for each config version.

| Column | Type | Description |
|---|---|---|
| `validation_id` | TEXT PK | UUID |
| `config_id` | TEXT | Evidence config |
| `overall_outcome` | TEXT | `VALID`, `COMP_VALID`, `WARNING`, `UNSUPPORTED`, `INVALID` |
| `is_executable` | INT | 1 when outcome is VALID or COMP_VALID |
| `primary_reason` | TEXT | Human-readable primary finding |
| `result_json` | TEXT | Full validation result payload |

---

### `experiment_evidence_links`
Maps experiments to their registered evidence configurations.

---

### `controlled_investigations`
One row per multidimensional stability investigation.

| Column | Type | Description |
|---|---|---|
| `investigation_id` | TEXT PK | UUID |
| `name` | TEXT | Research label |
| `research_question` | TEXT | Declared scientific question |
| `status` | TEXT | `PENDING`, `RUNNING`, `COMPLETED`, `FAILED`, `CANCELLED` |
| `execution_mode` | TEXT | `sequential`, `parallel` |
| `baseline_config_id` | TEXT | Locked baseline configuration |
| `analysis_lock_sha256` | TEXT | SHA-256 of the locked analysis procedure |
| `overall_stability` | TEXT | Aggregated stability label |
| `tenant_id` | TEXT | Owning tenant |

---

### `controlled_investigation_runs`
One row per alternative representation run within an investigation.

| Column | Type | Description |
|---|---|---|
| `run_id` | TEXT PK | UUID |
| `investigation_id` | TEXT FK | Parent investigation |
| `rep_id` | TEXT | Representation identifier |
| `role` | TEXT | `baseline`, `alternative` |
| `config_id` / `config_hash` | TEXT | Evidence configuration identity |
| `outcome_status` | TEXT | `COMPLETED`, `FAILED`, `UNSUPPORTED_ANALYSIS`, `INVALID_CONFIGURATION` |
| `stability_status` | TEXT | Stability classification for this run |

---

### `provenance_records`
Immutable provenance JSON blobs for completed experiments, keyed by `canonical_sha256`.

---

### `replay_verifications`
Records of deterministic replay checks.

| Column | Type | Description |
|---|---|---|
| `replay_id` | TEXT PK | UUID |
| `experiment_id` | TEXT | Replayed experiment |
| `replay_status` | TEXT | `VERIFIED`, `DIVERGED`, `PARTIAL_DIVERGENCE`, `FAILED` |
| `manifest_hash_verified` | INT | 1 if manifest hash matches |
| `numerical_parity_verified` | INT | 1 if all numerics within 1e-12 |
| `classification_parity_verified` | INT | 1 if stability labels match |
| `max_numerical_diff` | REAL | Maximum absolute numerical difference |

A `DIVERGED` status means replay values differed from the stored values. A replay that cannot establish parity must not be reported as VERIFIED.

---

### `result_artifacts`
File-system artifact registry (NetCDF, JSON export files).

| Column | Type | Description |
|---|---|---|
| `artifact_id` | TEXT PK | UUID |
| `experiment_id` | TEXT | Owning experiment |
| `artifact_type` | TEXT | `netcdf_dataset`, `json_result`, etc. |
| `file_path` | TEXT | Absolute path under artifact root |
| `sha256_checksum` | TEXT | SHA-256 of file contents |

---

### `transformation_records`
Immutable log of representation transformations (coarsening, sampling, depth slices).

---

### `lifecycle_events`, `validation_diagnostics`
Audit trail and per-check validation detail rows.

---

## Isolation and security

- Production paths are blocked under test isolation (no test ever writes to `data/oceanx_experiments.db`).
- Tenant identity is enforced server-side on every data-bearing query.
- Multi-tenant writes use upsert isolation to prevent silent no-ops across tenants.
- Schema migrations are gated; the app starts only if `schema_version.version == REQUIRED_VERSION`.
