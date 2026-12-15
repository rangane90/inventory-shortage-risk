# Data contract v1

All data is made from scratch for fictional Rheinwerk Industrial. Nothing is an employer export. Date format: ISO YYYY-MM-DD. Quantities are integer pieces; sites do not share supply. Primary/composite keys must be nonempty, without leading/trailing whitespace, and unique. Composite output IDs escape literal percent signs and slashes in identifier segments (for example, order ID A/B and line ID C become A%2FB/C). CSV encoding is UTF-8. Default seed: 1701; stock snapshot cutoff: 2027-01-04. PO and requirement inputs are assumed to be the state *known at that cutoff*; this version does not reconstruct transaction history.

| Table | Grain/key | Other fields |
|---|---|---|
| sites | site_id | name |
| parts | part_id | name, unit |
| assemblies | assembly_id | name |
| bom | assembly_id, bom_version, part_id | qty_per_assembly >0, effective range inclusive; blank end = unbounded; one-level |
| work_orders | work_order_id, line_id | site and assembly, BOM version, order quantity, need date, priority (1 first), optional project activity |
| stock | as_of_date, site_id, part_id | on-hand includes blocked stock and previously received quantities; blocked and safety thresholds listed separately |
| reservations | reservation_id | site and part, quantity, optional demand key; only ACTIVE is a hard hold, blank reference means external |
| po_schedule | po_id, line_id, schedule_id | site and part, ordered and received quantity, confirmed ETA/status, supplier; confirmed=1; OPEN and PART_RECEIVED only |

Demand uses the explicitly named BOM version effective at the snapshot cutoff. Selected stock is filtered to the exact cutoff; absent stock is zero and flagged for a demand pair. Impossible stock, invalid references, invalid keys, invalid schema and invalid dates/required integers fail the build. Closed/cancelled, unconfirmed, already fully received, over-received and past-ETA lines are excluded and surfaced. A dangling linked reservation conservatively becomes an external hold and is flagged. If competing holds exceed usable stock, external claims take precedence; within class, stable reservation ID is the tie-break. Inactive holds are omitted. No transfers, partial BOM completion promise, substitutions, rush-capacity guarantees or multi-level explosion are assumed.

## Outputs

| File | Grain | What to use |
|---|---|---|
| component_allocation.csv | demand line × component | immutable on-time miss, late allocated and unresolved balance, actual PO allocation references, recovery date if fully closed late |
| site_part_daily_balance.csv | event day × site × part | inventory/receipt/allocation reconciliation, overdue amount, separate safety threshold. No row is emitted for dates without events after the cutoff. |
| assembly_risk.csv | demand line | aggregation of component risks; no full recovery if any component remains unresolved |
| exceptions.csv | source record/reason | explicitly flagged inclusion/exclusion issues for this snapshot |
| sites.csv, parts.csv, assemblies.csv | as inputs | optional Power BI shared dimensions only |
| dashboard.html | entire exported snapshot | single-file report; no browser network requests |

`required_qty = on_time_qty + late_qty + unresolved_qty`; on-time PO quantities and reserved quantities are *included* in on-time, not additive. `on_time_short_qty = required_qty − on_time_qty` is not overwritten by later receipts. Available free stock is after subtracting blocked quantity, external holds and allocated linked holds. Ledger balances exclude held stock even before the due date. Safety thresholds don't participate in allocation.

**Review before operational adoption:** the model doesn't guarantee actual supplier delivery, predict consumption after the last open requirement, simulate stock transfers, or optimize inventory policies. Exception owners must confirm questionable source records. Date and priority are planning policies; timestamp ordering inside each day is not modeled.

## Provenance and reuse

The CSV fixtures contain synthetic records only, generated locally by `src/make_fixture.py`. No permission to use proprietary materials is implied. The external references describe modeling patterns; no Oracle or Microsoft data was redistributed.
