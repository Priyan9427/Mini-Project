# Version Reconciliation: `0.5.0` vs `[7.3.1]`

## 1. Observed values

| Source | Value | Meaning |
|---|---|---|
| `pyproject.toml` → `[project].version` | `0.5.0` | Python distribution version |
| `oceanx/_version.py` | `0.5.0` | runtime `__version__` |
| `frontend/package.json` → `version` | `0.5.0` | SPA package version |
| Historical internal milestone label | `[7.3.1]` | remediation/program milestone (internal tracker no longer published) |

## 2. Interpretation

These are **two different numbering tracks**, not two values for one version:

- `0.5.0` is the application/distribution SemVer used by the wheel, the SPA
  package, and `GET /health`.
- `7.x` is the internal remediation/program milestone sequence (Phase 7
  statistical calibration, tenant security, Issue 1.3 closure). It is not a
  software release number and was never applied to `pyproject.toml`.

No file was changed to force agreement: inventing a `7.3.1` package version or
rewriting changelog dates would misrepresent the artifact. This note records the
discrepancy instead.

## 3. Recommendation (requires governance approval)

Choose one of:

1. **Adopt the program number** — set the package and frontend versions to a
   value that matches the changelog track, add a migration note for API clients
   that read `/health.version`, and tag the release. Requires an approved version
   and date.
2. **Keep the distribution track** — re-title the milestone headings so they
   are explicitly milestone IDs (for example `M7.3.1`) rather than package
   versions.
3. **Map them explicitly** — publish a table mapping distribution version →
   milestone, and reference it from `README.md` and the release checklist.

Until a decision is recorded, treat `0.5.0` as the artifact version and `[7.3.1]`
as a milestone label.
