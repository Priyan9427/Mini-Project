# NetCDF Regression Report (Agent 4)

- **Date:** 2026-12-17. Audit of `reconcile/local-improvements` at `a7328db` plus the uncommitted work, followed by fixes for defects 1, 2 and 3 (section 5). Not committed.
- **Regression:** the one in the handover is not present. Native NetCDF calls in the engine, API and ingestion script are serialised.
- **New today:** `scripts/run_source_composition_experiment.py:206`, an untracked file saved at 23:19 by other sprint work, opened NetCDF without the lock and broke the guard test (section 4, item 0). Its owner has since added the lock, and the guard passes.
- **Confirmed defects in existing code:** three, all in file and manifest handling around the lock, not in the lock itself. Defects 1 and 2 are fixed. Defect 3 is fixed within one process; across processes a save can still fail, safely.
- **Existing data:** not affected. All 1,826 cached OISST files match their manifest digests, carry the right date and lie within the ingestor's 15-38 C limits.

## 1. Does the regression exist?

No. The handover's account, that a lock was removed, does not match git history.

| Commit | What it did |
|---|---|
| `3f73ead`, `506cca3` (2026-12-05) | The first versions containing NetCDF code already had `NETCDF_IO_LOCK`, used in `cache.py`, `dataset_assembly.py`, `masks.py` and `dataset_service.py`. The multi-year script, ARGO, RAMA, the multisource service and experiment loader, and the runner's writes were unlocked |
| `0c4c82f` (2026-12-07) | Added a private `_NETCDF_IO_LOCK` to the multi-year script after a CI segfault (exit 139) |
| `ff82311` (2026-12-09) | Replaced the private lock with the shared one, locked the remaining call sites, made `cache.open_dataset` load data before releasing the lock, and added the AST guard |
| `ff82311` to HEAD | No change to `ingestion/` or to the multi-year script. Uncommitted edits to `argo.py` and `rama.py` appeared during this audit; their locked open is intact |

Root cause of the original crash: some call sites were never locked. No commit removed a lock that had covered them.

## 2. Is every native operation inside the lock?

Yes, for every call site in the engine, the API and the ingestion script. The one exception was the new script in section 4, item 0, since corrected. Each site was read, including what happens after the `with` block; the new ARGO and RAMA parser edits were only checked at the open call.

| Call site | Result |
|---|---|
| `cache.py:389, 481, 540, 585, 656` | Open, read and close are all inside the lock. `test_ds` is closed there |
| `dataset_assembly.py:355, 393` | Helper `_verify_and_open` is called only under the lock. Arrays are copied out and the handle is closed in `finally` |
| `ingest_oisst_multiyear.py:285, 414` | The write at line 434 is inside the block that starts at 414, and the data is already loaded |
| `argo.py:420`, `rama.py:305` (current lines), `experiment.py:102`, `multisource_service.py:445`, `dataset_service.py:576, 901`, `masks.py:47` | Values are copied to NumPy, or loaded, before the lock is released |
| `runner.py:117` | Artifact writes are locked |

A runtime check (`s10_audit.py`) covered cache miss, cache hit, both assembly paths, the multisource loader, a runner write and a multi-year batch:

```text
native ops: {'open locked': 31, 'lazy read locked': 161, 'close locked': 31}
lock edges: {'download, NETCDF lock free': 6, 'NETCDF_IO_LOCK -> cache lock': 1}
violations: 0
```

It did not cover ARGO, RAMA or the API services, which were checked by reading only.

**Lock order.** Only `NETCDF_IO_LOCK -> cache lock` occurs. No reverse order was found by reading or at run time, so no deadlock was found between these two. No download ran with the lock held. DB lock ordering was only skimmed.

## 3. Stress results before the fixes

Scripts are in `C:/Users/admin/AppData/Local/Temp/claude/s/846680100305/scratchpad/agent4/`. They use copies of 19 real daily files and a mocked remote. Run from that folder with the worktree's `.venv/Scripts/python.exe`. The machine was shared with other agents.

| Workload (8 threads) | With lock | Lock replaced by a no-op |
|---|---|---|
| `s1_mixed.py`: cache reads and writes, assembly, artifacts | 2 runs, 110 s, 0 errors, no wrong data | 9 runs: 1 access violation (exit 139), 1 `RuntimeError: NetCDF: Not a valid ID` |
| `s1c_mix.py`: xarray readers against netCDF4 readers | 3 runs, 36 s, 0 errors | 6 runs: 2 access violations (exit 139) |
| `s1b_dense.py`: netCDF4 assembly plus artifact writes | 1 run, 40 s, 0 errors | 5 runs, 0 errors |

The crash is real without the lock and intermittent. The locked runs are fewer and shorter in total, so they support the lock working but do not prove a zero failure rate.

| Other scenario | Result |
|---|---|
| Two processes, `NetCDFCache` on both sides, 12 keys each (`s4_procs.py cache 12`) | 24 of 24 saved, none lost |
| Two processes, cache writer plus multi-year importer (`s4_procs.py import 15`) | **5 of 15 successful saves lost from the manifest** (defect 2) |
| Same uncached date requested by 4 threads, 3 rounds (`s2_samekey.py 3 4`) | **3 of 12 requests failed** with WinError 5; final file and digest correct (defect 3) |
| One writer, 4 readers, same key (`s3_rw.py same 60`) | **6 of 6 writes failed** with WinError 5 (defect 3) |
| Exception or Ctrl+C between write and rename in `NetCDFCache` | Temp file removed, lock released, retry works |
| Truncated stream, 50% and 200 bytes short | Rejected, nothing left behind |
| Server closes early in the multi-year script | Rejected (`IncompleteRead`), nothing left behind |
| Process killed between data rename and manifest write | Digest mismatch; next `has_valid` deletes the file, so it must be downloaded again |

Existing guard and serialization tests: 11 passed at about 22:52. At 23:21 the guard file gave 1 failed, 8 passed, because of the new script.

```text
python -m pytest tests/orchestration/test_netcdf_lock_coverage.py tests/orchestration/test_ingest_netcdf_serialization.py --basetemp=<scratch>/pt -p no:cacheprovider -q
```

## 4. Confirmed defects, as found

Line numbers and behaviour in this section describe the code before the fixes.

### Item 0 (resolved by its owner): new script broke the lock guard

```text
AssertionError: Native NetCDF I/O outside `with NETCDF_IO_LOCK` (not thread-safe):
    scripts/run_source_composition_experiment.py:206 in load_oisst()
```

The script starts no threads of its own, so no crash is expected from it today. It does fail the test suite.

- **Fix:** import `NETCDF_IO_LOCK` and write `with NETCDF_IO_LOCK, xr.open_dataset(path) as ds:`. The file's owner should make the change.
- **Test:** `test_every_native_netcdf_call_holds_the_shared_lock` already covers it.

### Defect 1 (high): data that fails validation is promoted as verified

`scripts/ingest_oisst_multiyear.py:437` renames the subset into `staging/verified/` before line 444 validates it. On failure the `except` block leaves it there. `import_staged_to_production_cache` (line 560) then imports every file in that folder and marks it verified (lines 598-600).

Reproduction (`s9_m1.py`, every SST cell set to 42 C):

```text
success 0 failure 1 already_valid 0 | state FAILED Physical SST out of bounds ...
production manifest: {'verified': True, 'netcdf_readable': True, 'checksum_verified': True}
success 0 failure 0 already_valid 1 | state VALIDATED
assemble_multi_year_dataset SST max 42.0 finite cells 1517
```

The batch reports a failure, yet the bad day is used in analysis and the next run calls it valid.

- **Fix:** validate `subset_tmp_path` first and rename only on success. `validate_netcdf_file` was checked and accepts the `.nc.tmp` name. Also skip files in the import whose recorded state is `FAILED`.
- **Test:** ingest one out-of-range day; assert it is absent from `staging/verified`, the cache and the manifest, and that a second run does not count it as valid.

### Defect 2 (high): the multi-year importer bypasses the cache's safety

`scripts/ingest_oisst_multiyear.py:563-607` reads, edits and replaces `cache_manifest.json` without the cache lock, and copies files straight to their final name (line 576).

- **Lost updates:** 5 of 15 entries written by another process vanished. The files remain but `has_valid` returns False and `open_dataset` raises `CacheCorruptionError`.
- **Interrupted copy:** a half-copied file (30,000 of 60,570 bytes) is never recopied. The re-run records it as verified with a digest that does not match.
- **Unreadable manifest:** a damaged 19-entry manifest was replaced by one entry, with no quarantine copy.

This matters when an ingest runs beside the API, or after an interrupted ingest.

- **Fix:** copy to a temporary name and `os.replace` it; recopy when the destination digest differs from the source; take the digest from the destination; update the manifest through `NetCDFCache._mutate_manifest`, which already locks, reloads and quarantines. No new lock is needed.
- **Tests:** (a) a manifest entry added after the engine starts survives the import; (b) a truncated destination is repaired; (c) a damaged manifest is quarantined and rebuilt with all files on disk.

### Defect 3 (medium, Windows): replacing a cache file fails while it is being read, and a reader can delete it

`cache.py:617` and `cache.py:680` call `os.replace` once, outside `NETCDF_IO_LOCK`. Windows refuses to replace an open file. The same collision can make a reader's open fail, and `open_dataset` (line 564) then removes the valid entry; this happened once in `s3_rw.py diff 60`. `has_valid` (line 393) has the same pattern but was not seen to trigger.

In normal use this needs two requests for the same uncached date with downloads enabled. Already cached dates are not rewritten.

- **Fix:** in the two save methods, take `NETCDF_IO_LOCK` around the `_mutate_manifest` call and retry `os.replace` a bounded number of times on `PermissionError`. Keep that order. Taking `NETCDF_IO_LOCK` inside the cache lock would reverse the existing order and could deadlock.
- **Prototype result:** patched in scratch only (`s8_fixproto.py`), `s3_rw.py` ran with 0 failed writes, 0 failed reads and 0 deletions over 3 writes in each mode. The same-date case (`s8_fixproto.py s2_samekey 2 4`) then gave 8 of 8 successes. These are small samples.
- **Test:** hold a reader open in one thread while another saves the same key; assert the save succeeds and the entry survives.

## 5. Fixes applied

Files changed: `oceanx/oceanx_engine/ingestion/cache.py`, `scripts/ingest_oisst_multiyear.py`, and two new test files. Validation thresholds, the manifest format and dependencies are unchanged.

| Defect | Change |
|---|---|
| 1 | The extracted subset is validated under its temporary name and renamed into `verified/` only if it passes. The import takes a staged file only if the ledger holds the digest of the exact bytes that passed (`validated_sha256`, a new ledger field). Anything else is revalidated; a file that fails is marked `FAILED`, renamed `*.rejected` and not imported. A `FAILED` day no longer uses the manifest shortcut, so a bad cached copy is downloaded again and replaced |
| 2 | The import goes through a new `NetCDFCache.import_files`: copy to a temporary file, check the digest, swap and record under the cache's locks, with the digest read from the destination. Damaged manifests use the cache's existing quarantine and rebuild. A valid cached day that differs from the staged one is kept |
| 3 | Saves, imports and `remove` hold `NETCDF_IO_LOCK` outside the cache lock. The swap retries for about 0.8 s, on WinError 5 and 32 only. Before a reader deletes an entry that looks bad, it checks it again with writers excluded |

Every use of both locks in `cache.py` was checked. None takes `NETCDF_IO_LOCK` while holding only the cache lock, and a test enforces this for saves, reads, removal and import.

### Before and after

| Reproduction | Before | After |
|---|---|---|
| Same uncached date, 4 threads, 3 rounds (`s2_samekey.py 3 4`) | 3 of 12 requests failed | 0 of 12 |
| Same, 8 threads, 1 round (`s2_samekey.py 1 8`) | not run | 0 of 8 |
| One writer, 4 readers, same content (`s3_rw.py same 60`) | 6 of 6 writes failed | 0 of 3 |
| One writer, 4 readers, changing content (`s3_rw.py diff 60`) | 5 of 6 writes failed, 1 valid entry deleted | 0 of 3 failed, 0 deleted |
| Cache writer beside the importer, two processes (`s4_procs.py import 15`) | 5 of 15 saves lost | 0 of 15 |
| Writer and reader in two processes (`s12_xproc.py 50`) | not run | **8 of 13 writes failed** with WinError 5; 0 of 8 reads failed; final file and digest match |
| Mixed workload with the lock (`s1_mixed.py lock 45`) | 0 errors | 0 errors |

Writes now wait for readers, so fewer are attempted in the same time. These are small samples on a busy machine.

### Tests

New: `tests/ingestion/test_multiyear_import_integrity.py` (10) and `tests/ingestion/test_cache_replace_races.py` (12). On the old code 19 failed and 3 passed; those 3 pin behaviour that must not change. All 22 pass now.

```text
pytest tests/orchestration/test_netcdf_lock_coverage.py tests/orchestration/test_ingest_netcdf_serialization.py
       tests/orchestration/test_def042_ingest_isolation.py tests/test_tenant_cache_remediation.py
       tests/security/test_adversarial_quality_gate.py tests/api/test_coverage_cache.py tests/ingestion
209 passed, 1 skipped (symlink creation not permitted), 2 deselected in 875.65s

pytest tests/orchestration/test_netcdf_lock_coverage.py <the two new files>
31 passed in 136.69s
```

### What remains

- **Saves across processes.** If another process holds the file open for longer than the retry, the save still fails. Reads here take about 3 s because of the slow xarray opens below. The failure is safe: the old entry stays valid. It needs two processes fetching the same uncached date.
- **Same-date downloads are still duplicated.** Each request downloads its own copy. `oisst.py` also deletes the raw file after use, which could in principle remove it before another request opens it. This was not seen in 20 requests and that file was not in scope.
- **Process killed between swap and manifest write.** Unchanged: the file is discarded on the next check and downloaded again.
- **`NetCDFCache.clear`** still deletes files outside the lock. It was left alone.
- **Older ledgers.** The first import after this change revalidates every file already in `verified/`, at about 3 s each on this machine. A bad day that an older run recorded as valid, with no staged copy left, cannot be detected from the ledger. The current archive was checked in full and has none.

## 6. Not defects now

- **AST guard blind spots.** Fed unlocked snippets, the guard missed `from xarray import open_dataset`, aliased imports, `from netCDF4 import Dataset`, `h5py.File`, function references, `with xr.open_dataset(p) as d, NETCDF_IO_LOCK`, use or close after the `with` block, and a private lock of the same name. A text search found no import alias, direct import or h5py use in `oceanx/` or `scripts/`. Tightening the guard is optional.
- **Leftover files.** A failed or interrupted multi-year day leaves the raw global file in `staging/raw`; Ctrl+C also leaves the `.nc.tmp`. This costs disk space only.
- **Slow xarray opens.** One small file took about 3 s through xarray and 10-70 ms through netCDF4 on this machine. Nearly all of it is `Variable.filters()` at about 280 ms per variable, spent while holding the lock. The cause was not investigated.

No extra locking beyond the fix for defect 3 is recommended.

## 7. NOT_ASSESSED

- Several uvicorn workers, and the API's spawned experiment processes, running live.
- Linux or CI behaviour, including the new tests; every run was on Windows.
- The full backend suite after these changes; only the suites listed in section 5 were run.
- A wider test run under the lock instrumentation: it hit its 7-minute limit with no output.
- Real NOAA downloads: the remote was mocked.

## 8. Status

`PARTIALLY_COMPLETE`: defects 1 and 2 are fixed and tested. Defect 3 is fixed within one process; saves across processes can still fail safely. Section 7 is open.
