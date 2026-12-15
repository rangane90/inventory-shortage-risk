# Inventory Availability & Shortage Risk

[Open the live dashboard](https://rangane90.github.io/rangane90/inventory/) · [See the full portfolio](https://github.com/rangane90)

> **New public-data companion:** [Stockout warning backtest on real retail data](https://rangane90.github.io/rangane90/inventory/real-data/) · [Method and reproduction](real_data/README-case.md). The original PO‑017 demo below remains fictional. The public case uses a separate dataset.

**Which assemblies will miss their need date, what component is blocking them, and should the planner expedite or replan?**

Rheinwerk Industrial's drive skid needs **12 couplings** at SITE-A on January 8. Only **10** are available. The **3 open pieces** on PO-017 now arrive January 22, so **2 pieces miss the need date** even though the receipt later clears the shortage. Ask the supplier to confirm an expedite to January 8; if they can't commit, replan the installation rather than reporting the order as covered. Separately, WO-102 remains short one housing; its cancelled PO does not count as coverage.

![Shortage Desk showing the need-date misses, sample decision and planner actions](reports/shortage-desk.png)

## Explore the report

1. Download [dashboard.html](reports/dashboard.html) (from GitHub use **Download raw file**), then open the saved file in a browser. It works offline and needs no sign-in.
2. Select **SITE-A → PART-017**. Click **WO-100/1** to see the receipt applied and the site/part ledger. Reset for all work orders.
3. To compare baseline, change PO-017's ETA to January 8 in a *copy* of `data/fixtures`, rebuild with `--data path/to/copied-fixture --out scenario-on-time`, and open `scenario-on-time/dashboard.html`. PO-017's need-date miss disappears; WO-102 doesn't change.

## Reproduce from a checkout

Python **3.12** is the baseline. The report generator has no third-party runtime dependencies. The commands below work after cloning or downloading this repository, from its root directory. Use `python3` if that's the executable name on your system.

```bash
python -m venv .venv
# macOS/Linux: source .venv/bin/activate
# Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
python -m pytest -q
python -m src.inventory --as-of 2027-01-04
```

Generate the same sample from scratch with `python -m src.make_fixture --seed 1701`. Build against a different known snapshot using `--data`, `--out`, and `--as-of`. Expected demo results: **7 order lines, 2 at risk, 3 short pieces at their need date, 2 excluded PO records**. [Allocation CSV](reports/component_allocation.csv) · [Assembly risk CSV](reports/assembly_risk.csv) · [Ledger CSV](reports/site_part_daily_balance.csv) · [Exception CSV](reports/exceptions.csv)

## How allocation works

1. Explode the one-level BOM into component needs at each site. Use the exact stock snapshot and remove blocked units and external holds. A reservation linked to an in-scope order lowers both shared stock and that order's residual requirement.
2. Add only eligible open PO quantities to the site/part supply pool on their confirmed dates. Allocate first by due date, then priority, then stable order/line. Older unmet demand remains first in line on later receipt dates.
3. Track **on-time shortage** separately from **late recovery** and **below safety threshold**. Any unresolved component requires replanning; a late but fully covered component calls for ETA review or expediting. Inspect the part ledger to see the actual receipt and balance.

Tests cover same-day and late receipts, competing needs, reservations, blocked and cancelled quantities, stock cutoffs, site boundaries, partial receipts, safety-stock distinction, duplicate input keys, and end-to-end report generation. CI is configured for Linux and Windows; local Python 3.12 tests and Chromium interaction were verified.

## Power BI and scope

The HTML dashboard works offline and was tested in Chromium. A [native Power BI project](power-bi/native/README.md) includes two report pages, a TMDL star model, DAX and an embedded fictional snapshot. It passed project-format validation and was opened and refreshed in Power BI Desktop for Windows. The refreshed report matched all four smoke-check values. No PBIX is provided. The [authoring kit](power-bi/README.md) explains how to rebuild it against regenerated CSVs. [Data dictionary and assumptions](docs/data-dictionary.md). Directional references: [Microsoft star-schema guidance](https://learn.microsoft.com/en-us/power-bi/guidance/star-schema) and [Oracle supply/demand and reservation concepts](https://docs.oracle.com/cd/A60725_05/html/comnls/us/inv/vwsupdmd.htm). This is an independent fictional planning case, not an SAP or Oracle replication.
