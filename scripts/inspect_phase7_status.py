#!/usr/bin/env python3
import sqlite3
import json
from pathlib import Path

def inspect_db():
    db_path = Path("data/oceanx_experiments.db")
    if not db_path.exists():
        print("Database not found:", db_path)
        return
    
    con = sqlite3.connect(db_path)
    cur = con.cursor()
    
    cur.execute("SELECT experiment_id, name, status, tenant_id, created_at_utc, duration_seconds FROM experiments ORDER BY created_at_utc DESC LIMIT 10")
    print("Latest 10 experiments:")
    for row in cur.fetchall():
        print(" ", row)
        
    cur.execute("SELECT experiment_id, name, status, duration_seconds FROM experiments WHERE experiment_id LIKE '%20210101%' OR name LIKE '%Five%'")
    rows = cur.fetchall()
    print("\nMatching 5-year experiments:")
    for row in rows:
        print(" ", row)
        exp_id = row[0]
        cur.execute("SELECT rep_id, status, regional_trend, hac_se FROM representations WHERE experiment_id = ?", (exp_id,))
        reps = cur.fetchall()
        print("   Representations:")
        for r in reps:
            print("    ", r)
        cur.execute("SELECT comparison_id, delta_trend, paired_se, tost_p_value, stability_status, is_directional_reversal FROM comparisons WHERE experiment_id = ?", (exp_id,))
        comps = cur.fetchall()
        print("   Comparisons:")
        for c in comps:
            print("    ", c)

if __name__ == "__main__":
    inspect_db()
