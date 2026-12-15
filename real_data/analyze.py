"""Reproduce the FreshRetailNet-50K stockout warning case (no model fitting)."""
from argparse import ArgumentParser
from collections import defaultdict
from datetime import date, timedelta
from hashlib import file_digest
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.request import urlopen
import json

REV = "c374e85975c82816c495acfa904cc55ab14a47d3"
SHA = "1b118840664280c6b88bffc84c80ee1f54c05d911e354b7599e5da10995e960e"
SOURCE = "https://huggingface.co/datasets/Dingdong-Inc/FreshRetailNet-50K"
URL = f"{SOURCE}/resolve/{REV}/data/eval.parquet?download=true"
FIELDS = ["city_id", "store_id", "product_id", "dt", "hours_stock_status", "stock_hour6_22_cnt"]
START = date(2024, 6, 26)
EVAL_START = date(2024, 6, 29)
END = date(2024, 7, 2)
HERE = Path(__file__).parent
KEYS = ("tp", "fp", "fn", "tn")


def validate_bytes(path):
    with path.open("rb") as source:
        if file_digest(source, "sha256").hexdigest() != SHA:
            raise ValueError(f"{path}: does not match the pinned eval.parquet SHA-256")


def fetch(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = None
    try:
        with urlopen(URL, timeout=30) as response, NamedTemporaryFile(dir=path.parent, delete=False) as out:
            tmp = Path(out.name)
            data = response.read(12_000_001)
            if len(data) > 12_000_000:
                raise ValueError("Source exceeded 12 MB")
            out.write(data)
        validate_bytes(tmp)
        tmp.replace(path)
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)


def parquet_rows(path):
    from pyarrow.parquet import ParquetFile
    source = ParquetFile(path)
    for batch in source.iter_batches(batch_size=20_000, columns=FIELDS):
        yield from batch.to_pylist()


def recorded_stockout(r):
    """If the daytime count cannot be verified, return unknown, not False."""
    status = r.get("hours_stock_status")
    count = r.get("stock_hour6_22_cnt")
    if not isinstance(status, list) or len(status) != 24 or any(type(x) is not int or x not in (0, 1) for x in status):
        return None
    if type(count) is not int or count != sum(status[6:22]):
        return None
    return count > 0


def measure(rows, evaluation_start=EVAL_START, end=END):
    obs = defaultdict(dict)
    row_count = 0
    bad_label_count = 0
    for r in rows:
        key = tuple(r[k] for k in FIELDS[:3])
        if any(type(x) is not int or x < 0 for x in key):
            raise ValueError("Invalid series key")
        t = date.fromisoformat(r["dt"])
        slot = obs[key]
        if t in slot:
            raise ValueError(f"Duplicate series-date record: {key} {t}")
        lab = slot[t] = recorded_stockout(r)
        row_count += 1
        bad_label_count += (lab is None)

    def fresh():
        return {"unknownTarget": 0, "unknownHistory": 0, "scored": 0,
                **{name: dict.fromkeys(KEYS, 0) for name in ("yesterday", "recent")}}
    by_day, totals = {}, fresh()
    for delta in range((end - evaluation_start).days + 1):
        today = evaluation_start + timedelta(days=delta)
        exclusions = [today - timedelta(days=k) for k in (1, 2, 3)]
        day = by_day[today.isoformat()] = fresh()
        for series in obs.values():
            target = series.get(today)
            trail = [series.get(t) for t in exclusions]
            if target is None:
                day["unknownTarget"] += 1
                continue
            if any(x is None for x in trail):
                day["unknownHistory"] += 1
                continue
            day["scored"] += 1
            for name, warning in (("yesterday", trail[0]), ("recent", any(trail))):
                outcome = ("tp" if target else "fp") if warning else ("fn" if target else "tn")
                day[name][outcome] += 1
        for k in ("scored", "unknownTarget", "unknownHistory"):
            totals[k] += day[k]
        for name in ("yesterday", "recent"):
            for k in KEYS:
                totals[name][k] += day[name][k]

    for counts in [totals, *by_day.values()]:
        if not (sum(counts["recent"].values()) == sum(counts["yesterday"].values()) == counts["scored"]):
            raise ValueError("Outcome counts do not reconcile")
        if (counts["recent"]["tp"] + counts["recent"]["fn"]) != (counts["yesterday"]["tp"] + counts["yesterday"]["fn"]):
            raise ValueError("Outcome prevalence differs across rules")
    return {"series": len(obs), "rows": row_count, "invalidLabels": bad_label_count,
            "evaluationStart": evaluation_start.isoformat(), "evaluationEnd": end.isoformat(),
            "total": totals, "days": by_day}


def render(report, template):
    result = json.dumps(report, ensure_ascii=True, separators=(",", ":"), allow_nan=False).replace("<", "\\u003c")
    if template.count("__REPORT__") != 1:
        raise ValueError("Expected one embedded data slot")
    return template.replace("__REPORT__", result)


def check_paths(*paths):
    """Never allow generated outputs to replace each other, the input, or template."""
    for i, first in enumerate(paths):
        for second in paths[i + 1:]:
            if first.resolve() == second.resolve() or (
                first.exists() and second.exists() and first.samefile(second)
            ):
                raise ValueError(f"Paths must refer to distinct files: {first} and {second}")


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=Path(".retail-source/eval.parquet"))
    parser.add_argument("--download", action="store_true")
    parser.add_argument("--output", type=Path, default=HERE / "index.html")
    parser.add_argument("--report", type=Path, default=HERE / "verification.json")
    args = parser.parse_args()
    template = HERE / "template.html"
    try:
        check_paths(args.source, args.output, args.report, template)
    except ValueError as exc:
        parser.error(str(exc))
    if args.download and not args.source.exists():
        fetch(args.source)
    validate_bytes(args.source)
    report = measure(parquet_rows(args.source))
    if (report["rows"], report["series"]) != (350_000, 50_000):
        raise ValueError("Unexpected pinned release cardinality")
    report.update({"sourceRevision": REV, "sourceSha256": SHA, "warmupStart": START.isoformat()})
    args.output.write_text(render(report, template.read_text(encoding="utf-8")), encoding="utf-8", newline="\n")
    args.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(report["total"], indent=2))


if __name__ == "__main__":
    main()
