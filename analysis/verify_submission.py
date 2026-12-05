"""Audit the submitted data, independent KPI and dashboard copies."""
import csv
import json
from pathlib import Path
from math import isclose

import duckdb

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "analysis/results"
DASH = ROOT / "dashboard/data"
METRICS = ("hidden_rate", "user_reach", "hidden_q_share")


def read_csv(path):
    with path.open(newline="") as stream:
        return list(csv.DictReader(stream))


def main():
    con = duckdb.connect()
    con.execute("SET threads=2")
    con.execute("SET memory_limit='2GB'")
    con.execute("ATTACH ? AS source (READ_ONLY)", [str(ROOT / "data/yambda.duckdb")])
    quality = json.loads((ROOT / "reports/data_quality.json").read_text())
    prov = json.loads((OUT / "provenance.json").read_text())
    source_run, revision, digest, rows = con.execute(
        "SELECT run_id,dataset_revision,source_sha256,source_rows FROM source.run_manifest"
    ).fetchone()
    assert (source_run, revision, digest, rows) == (
        prov["source_run_id"], prov["revision"], prov["sha256"], prov["source_rows"]
    )
    assert quality["run_id"] == source_run
    counts = quality["counts"]
    for table, field in (("events_raw", "raw"), ("events_clean", "clean"),
                         ("events_quarantine", "quarantine"), ("users", "users"), ("items", "items")):
        assert con.execute(f"SELECT count(*) FROM source.{table}").fetchone()[0] == counts[field]
    for path in DASH.glob("*.csv"):
        assert path.read_bytes() == (OUT / path.name).read_bytes(), path
    for target, source in ((DASH / "provenance.json", OUT / "provenance.json"),
                           (DASH / "data_quality.json", ROOT / "reports/data_quality.json")):
        assert target.read_bytes() == source.read_bytes(), target
    kpis = read_csv(OUT / "kpi.csv")
    reconciled = {}
    for cutoff in (prov["primary_cutoff_day"], prov["replication_cutoff_day"]):
        con.execute("SET VARIABLE cutoff_day=?", [cutoff])
        independent = con.execute((ROOT / "analysis/reconcile.sql").read_text()).fetchone()
        published = {r["metric"]: r for r in kpis if int(r["cutoff_day"]) == cutoff}
        expected = tuple(int(published[key][field]) for key in METRICS for field in ("n", "d"))
        assert independent == expected, (cutoff, independent, expected)
        for key, n, d in zip(METRICS, independent[::2], independent[1::2]):
            assert isclose(float(published[key]["rate"]), n / d, abs_tol=1e-9, rel_tol=0)
        reconciled[cutoff] = {key: {"n": n, "d": d}
                              for key, n, d in zip(METRICS, independent[::2], independent[1::2])}
    for control in ("liked", "liked_history", "repeat"):
        path = str(OUT / f"matches_{control}.parquet")
        assert con.execute("SELECT count(*)=count(DISTINCT (uid,control_item)) FROM read_parquet(?)", [path]).fetchone()[0]
        assert con.execute("SELECT max(k)<=3 FROM (SELECT count(*) k FROM read_parquet(?) GROUP BY uid,item_id)", [path]).fetchone()[0]
    print(json.dumps({"source_run_id": source_run, "data_counts": counts,
                      "independent_kpi_by_cutoff": reconciled,
                      "dashboard_csv_exact_match": True, "unique_controls_up_to_three": True}, indent=2))


if __name__ == "__main__":
    main()
