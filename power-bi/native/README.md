# Shortage Desk · Power BI Project

**Native Power BI project, not a PBIX.** [Download the complete Power BI ZIP](Shortage_Desk_Power_BI_Test.zip?raw=1), select **Extract All**, then open `Shortage Desk.pbip` in the extracted folder with **Power BI Desktop for Windows**. Do not download or move the `.pbip` by itself: it needs the `Shortage Desk.Report` and `Shortage Desk.SemanticModel` folders next to it. If your Desktop release requires it, enable Power BI project/PBIR/TMDL under **File → Options and settings → Options → Preview features**, restart, then open the project. Refresh to load the embedded fictional snapshot if Desktop does not load it initially. No website, external data connector, tenant account, project file absolute path or credentials are needed by the model.

- **Shortage Desk**: site, part, need date and assembly slicers; four cards; shortage by part; component allocation by work order, including recovery date and PO trace.
- **Stock ledger**: site/part slicers and stock/receipt/overdue balances on event dates; separate supply exception table. The exception total and table stay at snapshot scope.

**Smoke checks after opening:** the all-data cards should show 2 at-risk lines, 3 short pieces, 4.2% on-time PO coverage and 2 exceptions. Select SITE-A and PART-017, then find WO-100/1: 2 short pieces, restored by PO-017/1/1 on January 22. In Stock ledger, filter the same site and part to inspect the receipt. SITE-B has zero at-risk lines. The separately browser-tested [offline report](../../reports/dashboard.html) is the alternative where Power BI Desktop isn't installed.

## Recreate the embedded data / validate files

Run these commands from the inventory repository root after installing Python 3.12:

```bash
python -m src.inventory --as-of 2027-01-04
python power-bi/native/make_native_report.py --reports reports
npx --yes --package=@microsoft/powerbi-report-authoring-cli@0.5.0 powerbi-report-author validate "power-bi/native/Shortage Desk.pbip"
```

The Python step regenerates embedded model tables, relationships, and authored pages/visuals in the checked-in Microsoft scaffold. The Microsoft CLI validates the PBIP/PBIR project format and visual configuration; that does not execute DAX or refresh an Analysis Services model. Model data references and tables were checked against generated CSVs; opening, initial refresh, and rendering were verified in Power BI Desktop for Windows (November 2026). The refreshed report matched all four smoke-check values, and the stock ledger and both exceptions populated.

### Provenance

The report shell and required built-in Fluent base-theme resource were created by Microsoft’s `@microsoft/powerbi-report-authoring-cli` v0.5.0 scaffold. The linked report definition registers the exact bundled base theme, so keep its file with the report. The CLI package ships under the Microsoft MIT license reproduced in [MICROSOFT-SCAFFOLD-LICENSE.txt](MICROSOFT-SCAFFOLD-LICENSE.txt). Report and semantic model `.platform` files carry optional Fabric Git integration metadata, not URLs or data-source bindings; both logical identifiers were generated locally for this example and aren't identifiers of a service workspace or external resource.

Technical references: [Microsoft Power BI Projects](https://learn.microsoft.com/en-us/power-bi/developer/projects/projects-overview), [PBIR report folder](https://learn.microsoft.com/en-us/power-bi/developer/projects/projects-report), and [TMDL semantic model folder](https://learn.microsoft.com/en-us/power-bi/developer/projects/projects-dataset). Data is the same fictional fixture built by the repository's Python allocation engine.
