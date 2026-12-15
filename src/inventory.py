"""Time-phased component allocation. A need-date miss is immutable."""
import argparse
from collections import defaultdict, deque
import csv
from dataclasses import dataclass, field
from datetime import date
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIELDS = {
    "sites": ["site_id", "name"],
    "parts": ["part_id", "name", "unit"],
    "assemblies": ["assembly_id", "name"],
    "bom": ["assembly_id", "bom_version", "part_id", "qty_per_assembly", "valid_from", "valid_to"],
    "work_orders": ["work_order_id", "line_id", "site_id", "assembly_id", "bom_version", "quantity", "need_date", "priority", "project_activity"],
    "stock": ["as_of_date", "site_id", "part_id", "on_hand_qty", "blocked_qty", "safety_stock_qty"],
    "reservations": ["reservation_id", "site_id", "part_id", "quantity", "work_order_id", "line_id", "status"],
    "po_schedule": ["po_id", "line_id", "schedule_id", "site_id", "part_id", "ordered_qty", "received_qty", "eta", "status", "confirmed", "supplier"],
}
KEYS = {
    "sites": ("site_id",), "parts": ("part_id",), "assemblies": ("assembly_id",),
    "bom": ("assembly_id", "bom_version", "part_id"), "work_orders": ("work_order_id", "line_id"),
    "stock": ("as_of_date", "site_id", "part_id"), "reservations": ("reservation_id",),
    "po_schedule": ("po_id", "line_id", "schedule_id"),
}
OUTPUTS = {
    "component_allocation": "demand_key work_order_id line_id assembly_id site_id part_id need_date priority required_qty reserved_qty on_time_qty on_time_po_qty on_time_short_qty late_qty recovery_date unresolved_qty po_sources recommendation".split(),
    "site_part_daily_balance": "date site_id part_id opening_free_qty receipt_qty allocated_shared_qty closing_free_qty overdue_qty safety_stock_qty below_safety_stock".split(),
    "assembly_risk": "demand_key work_order_id line_id assembly_id site_id need_date component_count short_component_count unresolved_component_count complete_recovery_date recommendation".split(),
    "exceptions": "source record_id reason".split(),
}


def number(row, field, minimum=0):
    value = int(row[field])
    if value < minimum:
        raise ValueError(f"{field} must be >= {minimum}")
    return value


def iso_day(value):
    day = date.fromisoformat(value)
    if value != day.isoformat():
        raise ValueError(f"{value!r} must use YYYY-MM-DD")
    return day


def compound_id(*parts):
    """Preserve conventional display IDs while escaping separators unambiguously."""
    return "/".join(part.replace("%", "%25").replace("/", "%2F") for part in parts)


def read_tables(folder):
    tables = {}
    for table, fields in FIELDS.items():
        with (folder / f"{table}.csv").open(newline="", encoding="utf-8-sig") as file:
            reader = csv.DictReader(file)
            if len(reader.fieldnames or []) != len(fields) or set(reader.fieldnames or []) != set(fields):
                raise ValueError(f"{table}: schema mismatch")
            rows = list(reader)
        keys = set()
        for row in rows:
            key = tuple(row[k] for k in KEYS[table])
            if not all(v and v.strip() == v for v in key) or key in keys:
                raise ValueError(f"{table}: missing or duplicate key {key}")
            keys.add(key)
            if None in row or None in row.values():
                raise ValueError(f"{table}: malformed row {key}")
        tables[table] = rows
    return tables


@dataclass
class Demand:
    order: str
    line: str
    assembly: str
    site: str
    part: str
    due: date
    priority: int
    qty: int
    reserved: int = 0
    on_time: int = 0
    po_ontime: int = 0
    late: int = 0
    recovered: date | None = None
    sources: dict = field(default_factory=dict)

    @property
    def remaining(self):
        return self.qty - self.on_time - self.late

    def fill(self, amount, today, source):
        if today <= self.due:
            self.on_time += amount
            self.po_ontime += amount if source else 0
        else:
            self.late += amount
            if not self.remaining:
                self.recovered = today
        if source:
            self.sources[source] = self.sources.get(source, 0) + amount

    def report(self):
        missed = self.qty - self.on_time
        return dict(zip(OUTPUTS["component_allocation"], (
            compound_id(self.order, self.line), self.order, self.line, self.assembly, self.site, self.part,
            self.due.isoformat(), self.priority, self.qty, self.reserved, self.on_time, self.po_ontime,
            missed, self.late, self.recovered.isoformat() if self.recovered else "", self.remaining,
            "; ".join(f"{key} × {qty}" for key, qty in sorted(self.sources.items())),
            "Replan" if self.remaining else "Expedite" if missed else "Monitor",
        )))


def calculate(t, as_of):
    dimensions = {name: {r[key[0]] for r in t[name]} for name, key in KEYS.items()
                  if name in {"sites", "assemblies", "parts"}}
    exceptions = []
    def flag(source, record_id, reason):
        exceptions.append(dict(source=source, record_id=record_id, reason=reason))

    def checked_pair(row):
        pair = row["site_id"], row["part_id"]
        if pair[0] not in dimensions["sites"] or pair[1] not in dimensions["parts"]:
            raise ValueError(f"Unknown site or part: {pair}")
        return pair

    versions = defaultdict(list)
    for row in t["bom"]:
        if row["assembly_id"] not in dimensions["assemblies"] or row["part_id"] not in dimensions["parts"]:
            raise ValueError("BOM references unknown assembly or part")
        start = iso_day(row["valid_from"])
        end = iso_day(row["valid_to"]) if row["valid_to"] else None
        if end is not None and end < start:
            raise ValueError("BOM validity end precedes start")
        quantity = number(row, "qty_per_assembly", 1)
        if start <= as_of and (end is None or as_of <= end):
            versions[row["assembly_id"], row["bom_version"]].append((row, quantity))

    needs = defaultdict(list)
    demand_lookup = {}
    for row in t["work_orders"]:
        due = iso_day(row["need_date"])
        qty = number(row, "quantity", 1)
        if due < as_of:
            raise ValueError("Work-order needs must be on or after the selected snapshot date")
        if row["site_id"] not in dimensions["sites"]:
            raise ValueError(f"Unknown work order site {row['site_id']}")
        bom = versions.get((row["assembly_id"], row["bom_version"]), [])
        if not bom:
            raise ValueError(f"No effective BOM for {row['work_order_id']}")
        priority = number(row, "priority", 1)
        for b, quantity in bom:
            d = Demand(row["work_order_id"], row["line_id"], row["assembly_id"], row["site_id"],
                       b["part_id"], due, priority, qty * quantity)
            needs[d.site, d.part].append(d)
            demand_lookup[d.site, d.part, d.order, d.line] = d

    stocks = {}
    for row in t["stock"]:
        pair = checked_pair(row)
        if iso_day(row["as_of_date"]) != as_of:
            continue
        usable = number(row, "on_hand_qty") - number(row, "blocked_qty")
        if usable < 0:
            raise ValueError(f"Blocked quantity exceeds on-hand for {pair}")
        stocks[pair] = [usable, number(row, "safety_stock_qty")]

    receipts = defaultdict(lambda: defaultdict(list))
    for row in t["po_schedule"]:
        pair = checked_pair(row)
        source = compound_id(*(row[k] for k in KEYS["po_schedule"]))
        pending = number(row, "ordered_qty") - number(row, "received_qty")
        if pending < 0:
            flag("po_schedule", source, "Received quantity exceeds ordered quantity")
        elif row["status"] not in {"OPEN", "PART_RECEIVED"}:
            flag("po_schedule", source, "PO status is not eligible")
        elif not pending:
            flag("po_schedule", source, "No open quantity")
        elif row["confirmed"] != "1" or not row["eta"]:
            flag("po_schedule", source, "Missing confirmed ETA")
        elif (eta := iso_day(row["eta"])) < as_of:
            flag("po_schedule", source, "Overdue inbound ETA has not been reconfirmed")
        else:
            receipts[pair][eta].append((source, pending))

    hard = defaultdict(list)
    for row in t["reservations"]:
        if row["status"] != "ACTIVE":
            continue
        pair = checked_pair(row)
        target = None
        if row["work_order_id"] or row["line_id"]:
            target = demand_lookup.get((*pair, row["work_order_id"], row["line_id"]))
            if not target:
                flag("reservations", row["reservation_id"], "Missing linked demand; hold treated as external")
        hard[pair].append((row["reservation_id"], target, number(row, "quantity", 1)))

    components, daily = [], []
    for pair in sorted(set(needs) | set(stocks) | set(receipts) | set(hard)):
        demand = sorted(needs.get(pair, ()), key=lambda d: (d.due, d.priority, d.order, d.line))
        free, safety = stocks.get(pair, [0, 0])
        if pair in needs and pair not in stocks:
            flag("stock", compound_id(*pair), "No row at cutoff; assumed zero opening stock")
        # External holds precede earmarks. Linked claims above demand do not hide stock.
        for rid, target, qty in sorted(hard[pair], key=lambda h: (h[1] is not None, h[0])):
            claim = qty if target is None else min(qty, target.qty - target.reserved)
            alloc = min(free, claim)
            if alloc < qty:
                flag("reservations", rid, "Reservation exceeds usable stock or residual linked demand")
            free -= alloc
            if target:
                target.reserved += alloc
                target.on_time += alloc
        by_day = defaultdict(list)
        for d in demand:
            by_day[d.due].append(d)
        pool = deque([(None, free)] if free else [])
        queue = deque()
        for today in sorted({as_of} | set(by_day) | set(receipts[pair])):
            opening = free
            add = sorted(receipts[pair][today])
            total = sum(qty for _, qty in add)
            pool.extend(add)
            free += total
            queue.extend(d for d in by_day[today] if d.remaining)
            used = 0
            while queue and pool:
                d = queue[0]
                source, qty = pool.popleft()
                amount = min(qty, d.remaining)
                d.fill(amount, today, source)
                if amount < qty:
                    pool.appendleft((source, qty - amount))
                if not d.remaining:
                    queue.popleft()
                used += amount
                free -= amount
            daily.append(dict(zip(OUTPUTS["site_part_daily_balance"], (
                today.isoformat(), *pair, opening, total, used, free, sum(d.remaining for d in queue),
                safety, int(free < safety),
            ))))
        components.extend(d.report() for d in demand)

    groups = defaultdict(list)
    for c in components:
        groups[c["demand_key"]].append(c)
    assembly = []
    for key, rows in sorted(groups.items()):
        r = rows[0]
        short = [c for c in rows if c["on_time_short_qty"]]
        unresolved = sum(bool(c["unresolved_qty"]) for c in rows)
        recovery = max(c["recovery_date"] for c in short) if short and not unresolved else ""
        assembly.append(dict(zip(OUTPUTS["assembly_risk"], (
            key, r["work_order_id"], r["line_id"], r["assembly_id"], r["site_id"], r["need_date"],
            len(rows), len(short), unresolved, recovery,
            "Replan" if unresolved else "Expedite" if short else "Monitor",
        ))))
    return dict(component_allocation=components, site_part_daily_balance=daily,
                assembly_risk=assembly, exceptions=exceptions)


def run(data_dir, output_dir, as_of):
    tables = read_tables(data_dir)
    result = calculate(tables, as_of)
    output_dir.mkdir(parents=True, exist_ok=True)
    for name, rows in result.items():
        with (output_dir / f"{name}.csv").open("w", newline="", encoding="utf-8") as file:
            writer = csv.DictWriter(file, OUTPUTS[name], lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
    for dimension in ("parts", "sites", "assemblies"):
        with (output_dir / f"{dimension}.csv").open("w", newline="", encoding="utf-8") as file:
            writer = csv.DictWriter(file, FIELDS[dimension], lineterminator="\n")
            writer.writeheader()
            writer.writerows(tables[dimension])
    template = (ROOT / "src/dashboard.html").read_text(encoding="utf-8")
    payload = json.dumps({"cutoff": as_of.isoformat(), **result}, separators=(",", ":"), ensure_ascii=False)
    (output_dir / "dashboard.html").write_text(
        template.replace("__DATA__", payload.replace("<", "\\u003c")), encoding="utf-8")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=ROOT / "data/fixtures")
    parser.add_argument("--out", type=Path, default=ROOT / "reports")
    parser.add_argument("--as-of", type=iso_day, default=date(2027, 1, 4))
    args = parser.parse_args()
    result = run(args.data, args.out, args.as_of)
    print(f"Wrote {len(result['component_allocation'])} allocations and offline dashboard to {args.out}")


if __name__ == "__main__":
    main()
