"""Generate the reproducible Rheinwerk Industrial demo. All records are fictional."""
import argparse
import csv
from pathlib import Path
import random

from src.inventory import FIELDS, ROOT


def generate(folder, seed=1701):
    g = random.Random(seed)
    folder.mkdir(parents=True, exist_ok=True)
    records = {
        "sites": [["SITE-A", "North Works"], ["SITE-B", "South Works"]],
        "parts": [["PART-017", "Drive coupling", "pcs"], ["PART-021", "Mounting bracket", "pcs"],
                  ["PART-035", "Housing", "pcs"], ["PART-052", "Sensor module", "pcs"]],
        "assemblies": [["ASSY-DRIVE", "Drive skid"], ["ASSY-SENSOR", "Sensor panel"],
                       ["ASSY-FRAME", "Support frame"]],
        "bom": [[a, "v1", p, q, "2027-01-01", ""] for a, p, q in
                [("ASSY-DRIVE", "PART-017", 2), ("ASSY-DRIVE", "PART-021", 1),
                 ("ASSY-SENSOR", "PART-052", 1), ("ASSY-SENSOR", "PART-021", 1),
                 ("ASSY-FRAME", "PART-035", 3), ("ASSY-FRAME", "PART-021", 1)]],
        "work_orders": [
            ["WO-100", "1", "SITE-A", "ASSY-DRIVE", "v1", 6, "2027-01-08", 1, "MATERIAL-AVAILABLE"],
            ["WO-101", "1", "SITE-A", "ASSY-SENSOR", "v1", 6, "2027-01-11", 1, ""],
            ["WO-102", "1", "SITE-A", "ASSY-FRAME", "v1", 3, "2027-01-14", 1, ""],
            ["WO-103", "1", "SITE-A", "ASSY-SENSOR", "v1", 4, "2027-01-11", 2, ""],
            ["WO-104", "1", "SITE-B", "ASSY-DRIVE", "v1", 3, "2027-01-12", 1, ""],
            ["WO-105", "1", "SITE-B", "ASSY-FRAME", "v1", 2, "2027-01-15", 1, ""],
            ["WO-106", "1", "SITE-B", "ASSY-SENSOR", "v1", 2, "2027-01-20", 2, ""],
        ],
        "stock": [["2027-01-04", site, part, on, blocked, safety]
                  for site, part, on, blocked, safety in [
                      ("SITE-A", "PART-017", 10, 0, 3), ("SITE-A", "PART-021", 21, 1, 5),
                      ("SITE-A", "PART-035", 10, 2, 3), ("SITE-A", "PART-052", 7, 0, 2),
                      ("SITE-B", "PART-017", g.randint(7, 9), 0, 2),
                      ("SITE-B", "PART-021", g.randint(9, 12), 0, 3),
                      ("SITE-B", "PART-035", 8, 0, 3), ("SITE-B", "PART-052", 4, 0, 1),
                  ]],
        "reservations": [["RES-A", "SITE-A", "PART-021", 2, "WO-100", "1", "ACTIVE"],
                         ["RES-B", "SITE-A", "PART-021", 1, "", "", "ACTIVE"]],
        "po_schedule": [
            ["PO-017", "1", "1", "SITE-A", "PART-017", 5, 2, "2027-01-22", "PART_RECEIVED", "1", "SUP-010"],
            ["PO-021", "1", "1", "SITE-A", "PART-021", 5, 0, "2027-01-10", "OPEN", "1", "SUP-011"],
            ["PO-035", "1", "1", "SITE-A", "PART-035", 5, 0, "2027-01-13", "CANCELLED", "1", "SUP-011"],
            ["PO-052", "1", "1", "SITE-A", "PART-052", 3, 0, "2027-01-11", "OPEN", "1", "SUP-012"],
            ["PO-053", "1", "1", "SITE-B", "PART-052", 6, 0, "", "OPEN", "0", "SUP-012"],
        ],
    }
    for name, rows in records.items():
        with (folder / f"{name}.csv").open("w", newline="", encoding="utf-8") as file:
            writer = csv.writer(file, lineterminator="\n")
            writer.writerow(FIELDS[name])
            writer.writerows(rows)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=ROOT / "data/fixtures")
    cli.add_argument("--seed", type=int, default=1701)
    args = cli.parse_args()
    generate(args.out, args.seed)
