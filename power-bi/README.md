# Power BI Desktop authoring kit

For a ready-to-open source project, see [Shortage Desk PBIP](native/README.md). The [offline HTML dashboard](../reports/dashboard.html) is the browser-tested report. This document is a separate manual recipe for building a Power BI report against generated CSVs. The project structure was validated with Microsoft's authoring CLI; Power BI Desktop opening and rendering were not tested. No Power BI tenant or hosted report is required.

## Import, then model (Windows)

1. Run `python -m src.inventory --as-of 2027-01-04`. In Power BI Desktop, select **Transform data → Manage Parameters**, create a text parameter `ReportsFolder`, and enter the absolute path to this checkout's `reports` directory with a trailing backslash, e.g. `C:\portfolio\inventory-shortage-risk\reports\`.
2. Create one **Blank Query**, open **Advanced Editor** and paste the block from [queries.m](queries.m) labeled `CsvFromReport`. Name it `CsvFromReport` and disable load. Repeat with the named blocks for `Component Allocation`, `Daily Balance`, `Assemblies`, `Parts`, `Sites`, `Supply Exceptions`, and `Date`.
3. Close & Apply. Turn off automatic relationship detection if it created unneeded or ambiguous relationships. In the model window create these one-to-many, single-direction relationships from dimension into facts. Keep exceptions disconnected, since they summarize the entire snapshot.
   
   | Dimension key | Fact key(s) |
   |---|---|
   | Sites[site_id] | Component Allocation[site_id]; Daily Balance[site_id] |
   | Parts[part_id] | Component Allocation[part_id]; Daily Balance[part_id] |
   | Assemblies[assembly_id] | Component Allocation[assembly_id] |
   | Date[Date] | Component Allocation[need_date]; Daily Balance[date] |
   
   Do not directly join fact tables. Mark `Date[Date]` as the date table. The `reports/assembly_risk.csv` is an independent aggregated cross-check, not necessary to calculate the interactive view. Its precomputed risk respects all components; the DAX risk below respects the current slicers.
4. Add the measures from [measures.dax](measures.dax) using **New measure**. Set `On-time PO coverage` to percent with one decimal place.

## One-page layout

- Header: **Shortage Desk**, source date and synthetic-data notice.
- Slicers: Sites[site_id], Parts[part_id], Date[Date] (need-date range). For the event-date balance visual, remove date-slicer interaction to retain the recovery ledger after the selected need date.
- Four cards: At-risk demand lines, Short units at need date, On-time PO coverage, Snapshot supply exceptions. Label the coverage denominator as the currently selected required component units.
- Bar chart: Component Allocation[part_id] × `Short units at need date`, split by site. Filter to >0, descending.
- Matrix: site → assembly → demand_key → part, with required quantity, on-time PO quantity, short units, `Planner action`. When putting the dynamic action beside component rows, use the measure instead of grouping by the raw calculated recommendation.
- Drill-through page: add Component Allocation[demand_key] and Component Allocation[site_id] as drill-through fields. Put Component Allocation[part_id], need date, quantities, recovery date and PO sources in a table. Add a separate stock ledger by site/part (choose shared dimension slicers on this page). The need-date filter is not the allocation calculation.
- Export a local screenshot, then save an optional PBIX privately. Repoint the folder parameter when moving machines. Review the report's source metadata and remove sensitive paths before sharing it.

## Reconcile after authoring

| Selection | Expected |
|---|---|
| All | 7 demand lines, 2 at risk, 3 short pieces, 2 flagged source records |
| SITE-A + PART-017 | 12 required, 10 on time, 2 short, 2 later filled, zero on-time PO coverage |
| SITE-A + PART-017 drill | WO-100/1; PO-017/1/1 × 2; 2027-01-22 recovery |
| SITE-B | Zero at-risk lines in checked-in fixture |
