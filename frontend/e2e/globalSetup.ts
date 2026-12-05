import { execFileSync } from 'node:child_process';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const repoRoot = path.resolve(__dirname, '../..');
const pythonExe =
  process.platform === 'win32'
    ? path.join(repoRoot, '.venv', 'Scripts', 'python.exe')
    : path.join(repoRoot, '.venv', 'bin', 'python');
const scratchDb = path.join(repoRoot, 'scratch', 'e2e_pw.db');
const scratchSourcesDir = path.join(repoRoot, 'scratch', 'e2e_pw_sources');

export default async function globalSetup() {
  // Seed isolated copies of the 5-year historical DB and multisource catalog inside scratch/
  // using immutable read-only SQLite URI access (never mutating production DBs).
  const pyCode = [
    'import contextlib, shutil, sqlite3, pathlib',
    'from oceanx.oceanx_engine.orchestration.persistence import ExperimentDatabase',
    `scratch_db = pathlib.Path(${JSON.stringify(scratchDb)})`,
    'for ext in ("", "-wal", "-shm"):',
    '    p = pathlib.Path(str(scratch_db) + ext)',
    '    if p.exists(): p.unlink()',
    'art_dir = scratch_db.parent / "e2e_pw_artifacts"',
    `sources_dir = pathlib.Path(${JSON.stringify(scratchSourcesDir)})`,
    'sources_dir.mkdir(parents=True, exist_ok=True)',
    'src_sources_db = pathlib.Path("data/sources/multisource_catalog.db")',
    'if src_sources_db.exists():',
    '    dst_sources_db = sources_dir / "multisource_catalog.db"',
    '    for ext in ("", "-wal", "-shm"):',
    '        p = pathlib.Path(str(dst_sources_db) + ext)',
    '        if p.exists(): p.unlink()',
    '    s_uri = src_sources_db.resolve().as_uri() + "?mode=ro&immutable=1"',
    '    with contextlib.closing(sqlite3.connect(s_uri, uri=True)) as s_conn, contextlib.closing(sqlite3.connect(str(dst_sources_db))) as d_conn:',
    '        s_conn.backup(d_conn)',
    'src_records = pathlib.Path("data/sources/records")',
    'if src_records.exists() and (sources_dir / "multisource_catalog.db").exists():',
    '    dst_records = sources_dir / "records"',
    '    shutil.copytree(src_records, dst_records, dirs_exist_ok=True)',
    '    with contextlib.closing(sqlite3.connect(str(sources_dir / "multisource_catalog.db"))) as d_conn:',
    '        rows = d_conn.execute("SELECT tenant_id, source_dataset_id, observation_file FROM source_datasets").fetchall()',
    '        for t_id, ds_id, obs_file in rows:',
    '            new_obs_path = (dst_records / t_id / pathlib.Path(obs_file).name).resolve()',
    '            if new_obs_path.exists():',
    '                d_conn.execute(',
    '                    "UPDATE source_datasets SET observation_file = ? WHERE tenant_id = ? AND source_dataset_id = ?",',
    '                    (str(new_obs_path), t_id, ds_id),',
    '                )',
    '        d_conn.commit()',
    'ExperimentDatabase(db_path=scratch_db, artifact_dir=art_dir)',
    'src_uri = pathlib.Path("data/oceanx_experiments.db").resolve().as_uri() + "?mode=ro&immutable=1"',
    'if pathlib.Path("data/oceanx_experiments.db").exists():',
    '    src = sqlite3.connect(src_uri, uri=True)',
    '    dst = sqlite3.connect(str(scratch_db))',
    '    exp_id = "exp_noaa_oisst_20210101_20251231"',
    '    for tbl in ["experiments", "representations", "comparisons", "provenance_records", "lifecycle_events", "result_artifacts", "validation_diagnostics", "replay_verifications"]:',
    '        cols = [r[1] for r in dst.execute(f"PRAGMA table_info({tbl})").fetchall()]',
    '        src_cols = [r[1] for r in src.execute(f"PRAGMA table_info({tbl})").fetchall()]',
    '        common = [c for c in cols if c in src_cols]',
    '        if not common: continue',
    '        q = ",".join(common)',
    '        ph = ",".join(["?"] * len(common))',
    '        rows = src.execute(f"SELECT {q} FROM {tbl} WHERE experiment_id = ?", (exp_id,)).fetchall()',
    '        if rows:',
    '            dst.executemany(f"INSERT OR REPLACE INTO {tbl} ({q}) VALUES ({ph})", rows)',
    '    dst.commit()',
    '    src.close()',
    '    dst.close()',
    'src_art = pathlib.Path("data/artifacts/tenant_alpha/exp_noaa_oisst_20210101_20251231")',
    'dst_art = art_dir / "tenant_alpha" / "exp_noaa_oisst_20210101_20251231"',
    'if src_art.exists():',
    '    shutil.copytree(src_art, dst_art, dirs_exist_ok=True)',
  ].join('\n');

  execFileSync(pythonExe, ['-c', pyCode], { cwd: repoRoot, stdio: 'inherit' });
}
