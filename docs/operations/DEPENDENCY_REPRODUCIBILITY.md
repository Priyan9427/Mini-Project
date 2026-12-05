# Dependency Reproducibility

OceanX pins **every** production dependency, direct and transitive, and embeds
SHA-256 hashes for every artifact. Locks are generated for all supported
platforms in one universal file; pip evaluates the environment markers.

**Status (2026-12-04, Task 12B):** hash-pinned locks generated and verified by
installation on Windows with Python 3.12.16 and 3.13.12. Linux dependency
resolution is verified, but an actual Linux installation was not executed in this
environment (see §8).

---

## 1. Canonical lock strategy

| File | Role | Generated? |
|---|---|---|
| `requirements.in` | Direct runtime dependencies (mirrors `pyproject.toml`) | No — human-maintained |
| `requirements.txt` | Hash-pinned runtime lock, universal (all platforms) | Yes |
| `requirements-dev.in` | Runtime + test toolchain (`pytest`, `pytest-cov`, `httpx`) | No — human-maintained |
| `requirements-dev.txt` | Hash-pinned development superset, universal | Yes |
| `requirements.lock` | Aggregate entry point: `-r requirements-dev.txt` | No |
| `pyproject.toml` | Declared direct dependencies and `requires-python` | No |

`requirements.txt` and `requirements-dev.txt` are the **only** pin sources.
`requirements.lock` does not repeat versions; it includes the dev lock so a single
install reproduces the complete tested environment.

Resolver: `uv 0.13.7` (`uv pip compile`), which emits the same
`package==version --hash=sha256:...` format as `pip-compile --generate-hashes` and
supports universal (cross-platform) resolution. It was used because `pip-compile`
was unavailable in the earlier session; the output is consumable by pip directly.

---

## 2. Python version support

**Supported: Python 3.12 and 3.13** (`requires-python = ">=3.12"`).

Evidence:

- `numpy 2.5.5` and `scipy 1.18.1` declare `Requires-Python >=3.12` and publish no
  Python 3.11 wheels.
- `uv pip compile --python-version 3.11` fails with
  `numpy==2.5.5 depends on Python>=3.12`.
- Clean installations succeeded on Python 3.12.16 and 3.13.12.
- CI, Docker, and the validated virtual environment use 3.13.

Python 3.11 is no longer supported. Keeping it would require downgrading NumPy,
SciPy, and possibly Pandas/Xarray; that would change the verified scientific
environment and was rejected.

---

## 3. Platform-specific dependencies

The lock is universal: one file, with environment markers evaluated by pip.

| Package | Marker in the lock | Why |
|---|---|---|
| `uvloop==0.23.0` | `platform_python_implementation != 'PyPy' and sys_platform != 'cygwin' and sys_platform != 'win32'` | Pulled by `uvicorn[standard]` on Linux/macOS; never installed on Windows |
| `colorama==0.4.6` | `sys_platform == 'win32'` | Retained from the Task 11 runtime set; `pytest` also requires it on Windows |

`uvloop` is **not** an application dependency and is not listed in
`requirements.in`; it is resolved from the `standard` extra. `uvicorn==0.54.0` and
its `[standard]` extra are unchanged.

Windows installs therefore skip `uvloop`; Linux installs skip `colorama`. Both
resolutions contain the same 34 shared packages at identical versions.

---

## 4. Installation commands

Runtime only:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --require-hashes -r requirements.txt
```

Development / test superset:

```powershell
.\.venv\Scripts\python.exe -m pip install --require-hashes -r requirements-dev.txt
```

Full environment through the aggregate entry point:

```powershell
.\.venv\Scripts\python.exe -m pip install --require-hashes -r requirements.lock
```

`--require-hashes` is mandatory. Without it pip ignores the embedded hashes and
falls back to version-only resolution.

---

## 5. Hash coverage

| Lock | Packages | SHA-256 hashes | Entries without a hash |
|---|---|---|---|
| `requirements.txt` | 35 | 1,028 | 0 |
| `requirements-dev.txt` | 43 | 1,161 | 0 |

Every pinned package carries hashes for all published artifacts relevant to the
universal resolution, including Linux, Windows, and macOS wheels plus sdists.
Examples: `numpy==2.5.5` has 66 hashes; `uvloop==0.23.0` has 61 (60 wheels +
sdist); `colorama==0.4.6` has 2.

The 40 Task 11 pins are preserved exactly. The only additions are
`uvloop==0.23.0` (platform-conditional transitive), `pytest-cov==7.1.0` and
`coverage==7.18.0` (development toolchain). No version was upgraded, downgraded,
or replaced.

---

## 6. Verification performed (2026-12-04)

| Check | Result |
|---|---|
| `pip install --require-hashes -r requirements.txt`, Windows, Python 3.13.12 | Passed; 34 packages (35 − `uvloop`) |
| `pip install --require-hashes -r requirements-dev.txt`, Windows, Python 3.13.12 | Passed; 42 packages (43 − `uvloop`) |
| `pip install --require-hashes -r requirements-dev.txt`, Windows, Python 3.12.16 | Passed; 42 packages |
| Installed versions vs lock (`pip freeze` comparison) | No mismatches, no unexpected packages |
| Import smoke tests (`fastapi`, `uvicorn`, `xarray`, `netCDF4`, `numpy`, `pandas`, `scipy`, `pydantic`, `rfc8785`, `requests`, `pytest`, `httpx`) | Passed on 3.12 and 3.13 |
| Linux resolution (`uv pip compile --python-platform linux`) | Resolved 34 packages including `uvloop==0.23.0` |
| Linux actual installation | **Not executed** — see §8 |

---

## 7. Regeneration

From the repository root, with `uv` installed:

```powershell
uv pip compile requirements.in     --universal --python-version 3.12 --generate-hashes -o requirements.txt
uv pip compile requirements-dev.in --universal --python-version 3.12 --generate-hashes -o requirements-dev.txt
```

`uv pip compile` reads the existing output file and preserves its pins unless
`--upgrade` is passed. After regenerating:

1. Diff the lock against the previous version; investigate every version change.
2. Confirm each package still has at least one `--hash`.
3. Install both locks with `--require-hashes` in fresh environments.
4. Run the backend test suite and the frontend gates.
5. Update this document and the Task 12 report.

---

## 8. Safe dependency updates

1. Change the version in `requirements.in` or `requirements-dev.in` **and** in
   `pyproject.toml` together.
2. Regenerate the affected lock(s) with the commands in §7.
3. Review the diff: no unrelated package may move.
4. Verify hash coverage and run the clean-environment installs from §4.
5. Record the change and its evidence.

Do not run `pip install --upgrade <pkg>` against the working environment to
"refresh" pins; that changes the verified environment without review.

---

## 9. Known limitations

- **Linux installation not executed here.** WSL is registered but its service is
  unavailable (`Wsl/Service/CreateInstance/... HCS_E_SERVICE_NOT_AVAILABLE`) and
  Docker is not installed. Linux coverage rests on `uv` resolution and the
  universal lock's hashes, not on an executed Linux install. Run
  `pip install --require-hashes -r requirements.txt` in the `python:3.13-slim-bookworm`
  image to close this gap.
- **Docker and CI do not pass `--require-hashes`.** The Dockerfile and the CI
  workflow install the locks without hash enforcement. Adding the flag is a
  recommended follow-up; it changes build behavior and was not applied here.
- **Build-time dependencies are not pinned.** `setuptools`/`wheel` are outside the
  runtime lock. Wheel installs do not need them; source builds do.
- **Python 3.11 is unsupported** by the pinned NumPy/SciPy versions.
- `pip-compile` itself was unavailable in this environment; `uv pip compile` was
  used as the equivalent resolver.
