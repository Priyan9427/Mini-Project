#!/usr/bin/env python3
"""
Seed empirical multisource datasets (ARGO, RAMA, BOBOA) into production `data/sources/`.
Replicates Phase 4B genuine empirical observations so researcher workspace
can inspect them across all tenant contexts without modifying `data/oceanx_experiments.db`.
"""

import json
from pathlib import Path
import shutil
import sqlite3

REPO_ROOT = Path(__file__).resolve().parent.parent
ARCHIVE_SOURCES = REPO_ROOT / "data" / "empirical_archives" / "phase4b" / "sources"
PROD_SOURCES = REPO_ROOT / "data" / "sources"

TENANTS = ["default_tenant", "tenant_alpha", "empirical_pilot"]


def seed_multisource() -> None:
    PROD_SOURCES.mkdir(parents=True, exist_ok=True)
    (PROD_SOURCES / "records").mkdir(parents=True, exist_ok=True)
    (PROD_SOURCES / "argo").mkdir(parents=True, exist_ok=True)
    (PROD_SOURCES / "rama").mkdir(parents=True, exist_ok=True)

    # 1. Copy NetCDF cache files and manifests
    for src_dir, dst_dir in [
        (ARCHIVE_SOURCES / "argo", PROD_SOURCES / "argo"),
        (ARCHIVE_SOURCES / "rama", PROD_SOURCES / "rama"),
    ]:
        if src_dir.exists():
            for item in src_dir.iterdir():
                if item.is_file():
                    shutil.copy2(item, dst_dir / item.name)
            print(f"Copied cache files from {src_dir.name} to {dst_dir}")

    # 2. Copy observation JSON files to each tenant's records directory
    src_records = ARCHIVE_SOURCES / "records" / "empirical_pilot"
    if src_records.exists():
        for tenant in TENANTS:
            tenant_rec_dir = PROD_SOURCES / "records" / tenant
            tenant_rec_dir.mkdir(parents=True, exist_ok=True)
            for item in src_records.glob("*.observations.json"):
                shutil.copy2(item, tenant_rec_dir / item.name)
            print(f"Copied observation records for tenant: {tenant}")

    # 3. Read source records from archived Phase 4B multisource_catalog.db
    scratch_db = ARCHIVE_SOURCES / "multisource_catalog.db"
    prod_db = PROD_SOURCES / "multisource_catalog.db"

    conn_scratch = sqlite3.connect(scratch_db)
    conn_scratch.row_factory = sqlite3.Row
    src_datasets = conn_scratch.execute("SELECT * FROM source_datasets").fetchall()
    src_compats = conn_scratch.execute("SELECT * FROM compatibility_evaluations").fetchall()
    conn_scratch.close()

    # 4. Connect to prod multisource_catalog.db and ensure schema
    conn_prod = sqlite3.connect(prod_db)
    conn_prod.execute("PRAGMA journal_mode = WAL;")
    conn_prod.execute("""
        CREATE TABLE IF NOT EXISTS source_datasets (
            tenant_id TEXT NOT NULL,
            source_dataset_id TEXT NOT NULL,
            source_system TEXT NOT NULL,
            dataset_label TEXT NOT NULL,
            observation_geometry TEXT NOT NULL,
            depth_scope TEXT NOT NULL,
            combined_sha256 TEXT NOT NULL,
            observation_file TEXT NOT NULL,
            observation_sha256 TEXT NOT NULL,
            record_json TEXT NOT NULL,
            created_at_utc TEXT NOT NULL,
            PRIMARY KEY (tenant_id, source_dataset_id)
        );
    """)
    conn_prod.execute("""
        CREATE TABLE IF NOT EXISTS compatibility_evaluations (
            evaluation_id TEXT PRIMARY KEY,
            tenant_id TEXT NOT NULL,
            baseline_dataset_id TEXT NOT NULL,
            comparison_dataset_id TEXT NOT NULL,
            overall_status TEXT NOT NULL,
            inference_policy_status TEXT NOT NULL,
            report_json TEXT NOT NULL,
            evaluated_at_utc TEXT NOT NULL
        );
    """)
    conn_prod.execute("CREATE INDEX IF NOT EXISTS idx_src_ds_tenant ON source_datasets (tenant_id, created_at_utc DESC);")
    conn_prod.execute("CREATE INDEX IF NOT EXISTS idx_compat_tenant ON compatibility_evaluations (tenant_id, evaluated_at_utc DESC);")

    # 5. Insert records for all tenants
    for tenant in TENANTS:
        tenant_rec_dir = (PROD_SOURCES / "records" / tenant).resolve()
        for row in src_datasets:
            obs_filename = Path(row["observation_file"]).name
            target_obs_path = str(tenant_rec_dir / obs_filename)
            conn_prod.execute(
                """
                INSERT OR REPLACE INTO source_datasets (
                    tenant_id, source_dataset_id, source_system, dataset_label,
                    observation_geometry, depth_scope, combined_sha256,
                    observation_file, observation_sha256, record_json, created_at_utc
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    tenant,
                    row["source_dataset_id"],
                    row["source_system"],
                    row["dataset_label"],
                    row["observation_geometry"],
                    row["depth_scope"],
                    row["combined_sha256"],
                    target_obs_path,
                    row["observation_sha256"],
                    row["record_json"],
                    row["created_at_utc"],
                ),
            )

        for row in src_compats:
            eval_id = f"{row['evaluation_id']}_{tenant}"
            conn_prod.execute(
                """
                INSERT OR REPLACE INTO compatibility_evaluations (
                    evaluation_id, tenant_id, baseline_dataset_id, comparison_dataset_id,
                    overall_status, inference_policy_status, report_json, evaluated_at_utc
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    eval_id,
                    tenant,
                    row["baseline_dataset_id"],
                    row["comparison_dataset_id"],
                    row["overall_status"],
                    row["inference_policy_status"],
                    row["report_json"],
                    row["evaluated_at_utc"],
                ),
            )

    conn_prod.commit()
    conn_prod.close()
    print("Multisource database successfully seeded in data/sources/multisource_catalog.db.")


if __name__ == "__main__":
    seed_multisource()
