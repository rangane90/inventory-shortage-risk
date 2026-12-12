"""Generate Power BI TMDL and visuals in Microsoft's scaffold from allocation CSVs."""
from argparse import ArgumentParser
import csv
from datetime import date, timedelta
from hashlib import sha256
import json
from pathlib import Path
import uuid

STAGING = Path(__file__).resolve().parent
HEAD = "https://developer.microsoft.com/json-schemas/fabric"
VISUAL_SCHEMA = HEAD + "/item/report/definition/visualContainer/2.0.0/schema.json"
MEASURES = {
    "Demand lines": ("COALESCE(DISTINCTCOUNT(Allocation[demand_key]), 0)", "#,##0"),
    "At-risk demand lines": (
        "COALESCE(CALCULATE(DISTINCTCOUNT(Allocation[demand_key]), KEEPFILTERS(Allocation[on_time_short_qty] > 0)), 0)", "#,##0"),
    "Short pieces at need date": ("COALESCE(SUM(Allocation[on_time_short_qty]), 0)", "#,##0"),
    "On-time PO coverage": ("DIVIDE(SUM(Allocation[on_time_po_qty]), SUM(Allocation[required_qty]))", "0.0%"),
    "Snapshot exceptions": ("COALESCE(COUNTROWS(ALL('Supply Exceptions')), 0)", "#,##0"),
    "Selected recovery": ("MAX(Allocation[recovery_date])", "yyyy-MM-dd"),
}
ALLOC_DATE = {"need_date", "recovery_date"}
ALLOC_INT = {
    "priority", "required_qty", "reserved_qty", "on_time_qty", "on_time_po_qty",
    "on_time_short_qty", "late_qty", "unresolved_qty",
}
LEDGER_INT = {
    "opening_free_qty", "receipt_qty", "allocated_shared_qty", "closing_free_qty",
    "overdue_qty", "safety_stock_qty", "below_safety_stock",
}
ASSETS = {
    "Allocation": ("component_allocation", ALLOC_DATE, ALLOC_INT, ""),
    "Site Part Ledger": ("site_part_daily_balance", {"date"}, LEDGER_INT, ""),
    "Sites": ("sites", set(), set(), "site_id"),
    "Parts": ("parts", set(), set(), "part_id"),
    "Assemblies": ("assemblies", set(), set(), "assembly_id"),
    "Supply Exceptions": ("exceptions", set(), set(), ""),
}
RELATIONS = [
    ("Allocation", "site_id", "Sites", "site_id"),
    ("Allocation", "part_id", "Parts", "part_id"),
    ("Allocation", "assembly_id", "Assemblies", "assembly_id"),
    ("Allocation", "need_date", "Date", "date"),
    ("Site Part Ledger", "site_id", "Sites", "site_id"),
    ("Site Part Ledger", "part_id", "Parts", "part_id"),
]


def load_reports(path):
    out = {}
    seen_dates = []
    for tab, (sourcename, ds, ints, key) in ASSETS.items():
        with (path / f"{sourcename}.csv").open(encoding="utf-8-sig", newline="") as file:
            csvrows = csv.DictReader(file)
            cols = {k: "date" if k in ds else "int64" if k in ints else "string" for k in csvrows.fieldnames}
            rows = []
            for row in csvrows:
                item = {}
                for col, val in row.items():
                    if val != "" and col in ds:
                        val = date.fromisoformat(val)
                        seen_dates.append(val)
                    item[col] = None if val == "" else int(val) if col in ints else val
                rows.append(item)
        if key and (None in {r[key] for r in rows} or len({r[key] for r in rows}) != len(rows)):
            raise ValueError(f"{tab}: expected a unique key")
        out[tab] = cols, rows, key
    first, last = min(seen_dates), max(seen_dates)
    out["Date"] = ({"date": "date"}, [{"date": first + timedelta(days=i)}
                                   for i in range((last-first).days + 1)], "date")
    return out


def jsondump(path, body):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(body, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def q(name):
    return "'" + name.replace("'", "''") + "'" if not name.replace("_", "").isalnum() else name


def lineage(path):
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"urn:rheinwerk:inventory:{path}"))


def m_literal(v):
    if v is None:
        return "null"
    if isinstance(v, date):
        return f"#date({v.year}, {v.month}, {v.day})"
    if isinstance(v, int):
        return str(v)
    escaped = v.replace("#(", "#(#)(").replace('"', '""').replace("\n", "#(lf)").replace("\r", "#(cr)")
    return '"' + escaped + '"'


def build_model(root, data):
    jsondump(root / "definition.pbism", {
        "$schema": HEAD + "/item/semanticModel/definitionProperties/1.0.0/schema.json",
        "version": "4.0", "settings": {"qnaEnabled": False},
    })
    jsondump(root / ".platform", {
        "$schema": HEAD + "/gitIntegration/platformProperties/2.0.0/schema.json",
        "metadata": {"type": "SemanticModel", "displayName": "Shortage Desk"},
        "config": {"version": "2.0", "logicalId": lineage("semantic-model")},
    })
    defs = root / "definition"
    (defs / "tables").mkdir(parents=True, exist_ok=True)
    (defs / "database.tmdl").write_text("database Unknown\n\tcompatibilityLevel: 1601\n\tcompatibilityMode: powerBI\n")
    for ft,fc,tt,tc in RELATIONS:
        assert data[ft][0][fc] == data[tt][0][tc]
        target = {r[tc] for r in data[tt][1]}
        assert all(r[fc] in target for r in data[ft][1]), (ft, fc, tt, tc)
    model = ("model Model\n\tculture: en-US\n\tdefaultPowerBIDataSourceVersion: powerBI_V3"
             "\n\tdiscourageImplicitMeasures\n\tsourceQueryCulture: en-US\n"
             "\nannotation __PBI_TimeIntelligenceEnabled = 0\n"
             "\nannotation PBI_QueryOrder = " + json.dumps(list(data), separators=(",", ":")) + "\n")
    (defs / "model.tmdl").write_text(model, encoding="utf-8")
    (defs / "relationships.tmdl").write_text("\n".join(
        f"relationship {lineage(f'{ft}.{fc}:{tt}.{tc}')}\n\tfromColumn: {q(ft)}.{q(fc)}\n\ttoColumn: {q(tt)}.{q(tc)}\n"
        for ft,fc,tt,tc in RELATIONS), encoding="utf-8")
    for t, (cols, rows, key) in data.items():
        body = f"table {q(t)}\n\tlineageTag: {lineage(t)}\n"
        for col, kind in cols.items():
            body += f"\n\tcolumn {q(col)}\n\t\tdataType: {'dateTime' if kind == 'date' else kind}\n"
            if col == key:
                body += "\t\tisKey\n"
            if kind == "date":
                body += "\t\tformatString: yyyy-MM-dd\n"
            body += f"\t\tlineageTag: {lineage(f'{t}.{col}')}\n\t\tsummarizeBy: none\n\t\tsourceColumn: {col}\n"
        if t == "Allocation":
            for name,(formula,fmt) in MEASURES.items():
                body += f"\n\tmeasure {q(name)} = {formula}\n\t\tformatString: {fmt}\n"
                body += f"\t\tlineageTag: {lineage(f'{t}:{name}')}\n"
        types = {"date":"nullable date","int64":"Int64.Type","string":"nullable text"}
        mtype = ", ".join(f"{col} = {types[kind]}" for col, kind in cols.items())
        mrows = ",\n".join("\t\t\t\t\t\t{" + ", ".join(m_literal(row[k]) for k in cols) + "}" for row in rows)
        body += (f"\n\tpartition {q(t)} = m\n\t\tmode: import\n\t\tsource =\n"
                 f"\t\t\t\t#table(type table [{mtype}], {{\n{mrows}\n\t\t\t\t}})\n"
                 "\n\tannotation PBI_ResultType = Table\n")
        (defs / "tables" / f"{t}.tmdl").write_text(body, encoding="utf-8")


def literal(value):
    return {"expr": {"Literal": {"Value": value}}}


def color(code):
    return {"solid": {"color": literal("'" + code + "'")}}


def proj(t, name, kind="Column", label=None):
    result = {"field": {kind: {"Expression": {"SourceRef": {"Entity": t}}, "Property": name}},
              "queryRef": f"{t}.{name}", "nativeQueryRef": label or name}
    if label:
        result["displayName"] = label
    return result


def roles(**kw):
    return {"queryState": {k: {"projections": p} for k,p in kw.items()}}


def title(name):
    return {"title": [{"properties": {"show": literal("true"), "text": literal(f"'{name}'"),
                                      "fontColor": color("#103B33")}}]}


def build_report(root, data):
    reportdir = root / "definition"
    pages_file = reportdir / "pages" / "pages.json"
    page_metadata = json.loads(pages_file.read_text(encoding="utf-8"))
    main_id = page_metadata["activePageName"]
    page0 = reportdir / "pages" / main_id / "page.json"
    standard = json.loads(page0.read_text(encoding="utf-8"))
    detail_id = "ReportSection" + sha256(b"inventory-ledger").hexdigest()[:20]
    page_metadata["pageOrder"] = [main_id, detail_id]
    jsondump(pages_file, page_metadata)

    def page(page_id, name):
        path = reportdir / "pages" / page_id
        body = {**standard, "name": page_id, "displayName": name, "width": 1280, "height": 720}
        body["objects"] = {"background": [{"properties": {"color": color("#F3F4EF"),
                                                           "transparency": literal("0D")}}]}
        jsondump(path / "page.json", body)
        return path

    ORDERS = {}

    def add(path, key, kind, xywh, *, query=None, objects=None, title_text=None, extra=None):
        x,y,w,h = xywh
        vid = sha256(f"{path.name}:{key}".encode()).hexdigest()[:20]
        seq = ORDERS.get(path, 0) + 1
        ORDERS[path] = seq
        vis = {"visualType":kind}
        if query:
            for role in query["queryState"].values():
                for projection in role["projections"]:
                    kind, field = next(iter(projection["field"].items()))
                    table_name = field["Expression"]["SourceRef"]["Entity"]
                    prop = field["Property"]
                    if kind == "Measure":
                        assert table_name == "Allocation" and prop in MEASURES
                    else:
                        assert prop in data[table_name][0], (table_name, prop)
            vis["query"] = query
        if objects:
            vis["objects"] = objects
        containers = title(title_text) if title_text else {}
        if extra:
            containers.update(extra)
        if containers:
            vis["visualContainerObjects"] = containers
        assert x + w <= 1280 and y + h <= 720
        body = {"$schema":VISUAL_SCHEMA, "name":vid, "position":{"x":x, "y":y, "width":w, "height":h,
                                                                "z":seq*100, "tabOrder":seq*100},
                "visual":vis}
        jsondump(path / "visuals" / vid / "visual.json", body)

    def banner(path, header, sub):
        def paragraph(value, font, tint):
            return {"textRuns":[{"value":value, "textStyle":{
                    "fontFamily":"Segoe UI", "fontSize":f"{font}px", "color":tint}}],
                    "horizontalTextAlignment":"left"}
        add(path, "banner", "textbox", (24,16,1232,88),
            objects={"general":[{"properties":{"paragraphs": [
                paragraph(header,32,"#FFFFFF"), paragraph(sub,15,"#D4EDD5"),
            ]}}]}, extra={"background":[{"properties":{"show":literal("true"),
                                                         "transparency":literal("0D"),
                                                         "color":color("#103B33")}}],
                           "padding":[{"properties":{k:literal("10D") for k in ("left","right","top","bottom")}}]})

    def slicer(path, table, column, label, xywh):
        add(path, f"slicer-{column}", "slicer", xywh, query=roles(Values=[proj(table,column)]),
            objects={"data":[{"properties":{"mode":literal("'Dropdown'")}}],
                     "header":[{"properties":{"show":literal("true"), "text":literal(f"'{label}'")}}]})

    def table(path, identity, label, xywh, fields):
        add(path, identity, "tableEx", xywh, query=roles(Values=[proj(*f) for f in fields]),
            title_text=label)

    main = page(main_id, "Shortage Desk")
    banner(main,"Shortage Desk  /  Rheinwerk Industrial",
           "Fictional snapshot  ·  04 Jan 2027  ·  Review need-date misses before committing installation.")
    for x,table_name,column,label in (
        (24,"Sites","site_id","Site"), (342,"Parts","part_id","Part"),
        (660,"Date","date","Need date"), (978,"Assemblies","assembly_id","Assembly"),
    ):
        slicer(main,table_name,column,label,(x,112,278,76))
    for i,ms in enumerate(("At-risk demand lines", "Short pieces at need date",
                           "On-time PO coverage", "Snapshot exceptions")):
        add(main, f"kpi{i}", "card", (24+318*i,194,278,92),
            query=roles(Values=[proj("Allocation",ms,"Measure")]))
    chart_y = proj("Allocation", "Short pieces at need date","Measure")
    query=roles(Category=[proj("Parts","part_id")], Y=[chart_y])
    query["sortDefinition"] = {"sort":[{"field":chart_y["field"],"direction":"Descending"}]}
    add(main, "parts-chart","barChart",(24,298,398,394),query=query,title_text="Short pieces on their need date")
    cols = [
        ("demand_key","Work order"), ("site_id","Site"), ("part_id","Part"), ("need_date","Need date"),
        ("on_time_short_qty","Short"), ("unresolved_qty","Unresolved"), ("recovery_date","Recovered"),
        ("recommendation","Action"), ("po_sources","PO applied"),
    ]
    table(main,"allocation","Component allocation by work order", (438,298,818,394),
          [("Allocation",c,"Column",l) for c,l in cols])

    ledger = page(detail_id,"Stock ledger")
    banner(ledger,"Stock ledger  /  Supply review",
           "Free stock excludes hard reservations; below safety stock does not imply a demand shortage.")
    slicer(ledger,"Sites","site_id","Site",(24,112,278,76))
    slicer(ledger,"Parts","part_id","Part",(342,112,278,76))
    ledger_columns = [
        ("date","Event date"), ("site_id","Site"), ("part_id","Part"), ("opening_free_qty","Opening"),
        ("receipt_qty","Receipts"), ("allocated_shared_qty","Allocated"), ("closing_free_qty","Closing"),
        ("overdue_qty","Overdue"), ("safety_stock_qty","Safety threshold"),
    ]
    table(ledger,"event-ledger","Stock and overdue quantities on event dates", (24,198,1232,312),
          [("Site Part Ledger",c,"Column",l) for c,l in ledger_columns])
    table(ledger,"exceptions","Excluded receipts and other data exceptions (whole snapshot)", (24,522,1232,170),
          [("Supply Exceptions",c,"Column",l) for c,l in [("source","Source"), ("record_id","Record"),("reason","Reason")]])


def run(reports, root):
    name = "Shortage Desk"
    data = load_reports(reports)
    build_model(root / f"{name}.SemanticModel", data)
    build_report(root / f"{name}.Report", data)


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--reports", type=Path, required=True)
    cli.add_argument("--project", type=Path, default=STAGING)
    args = cli.parse_args()
    run(args.reports,args.project)
