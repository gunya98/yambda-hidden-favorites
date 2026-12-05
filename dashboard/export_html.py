"""Write a self-contained dashboard from the same CSVs as Streamlit."""
import argparse
import csv
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("output", type=Path)
args = parser.parse_args()
tables = {}
for name in ("kpi", "validation", "raw_effect", "matching", "segments", "sensitivity"):
    with (DATA / f"{name}.csv").open(newline="") as stream:
        tables[name] = list(csv.DictReader(stream))
tables["provenance"] = json.loads((DATA / "provenance.json").read_text())
tables["counts"] = json.loads((DATA / "data_quality.json").read_text())["counts"]
payload = json.dumps(tables, ensure_ascii=False).replace("<", "\\u003c")
template = (HERE / "offline_template.html").read_text()
args.output.write_text(template.replace("<!--TABLES-->", payload), encoding="utf-8")
