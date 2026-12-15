# Inventory Shortage Risk: stockout warnings on real retail data

[Open the interactive case](https://rangane90.github.io/rangane90/inventory/real-data/) · [Open the original fictional BOM case](https://rangane90.github.io/rangane90/inventory/)

**Decision:** Is broader alert coverage worth the extra review load? A three-day rule catches more stockouts but also raises more false alerts. Keep yesterday as the default in a narrow queue; route the extra three-day alerts into a secondary queue and pilot it before committing labor. The study does not estimate savings, reorder quantities, or operational capacity. It neither replaces the original BOM demonstration nor recreates its fictional PO.

## Data and timeline

- **Source:** Dingdong Inc., [FreshRetailNet-50K, v1.0](https://huggingface.co/datasets/Dingdong-Inc/FreshRetailNet-50K), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), [authors' dataset paper](https://arxiv.org/abs/2505.16319). This analysis verifies source labels and derives retrospective warning outcomes.
- **Scope:** Entire bounded public evaluation file, 350,000 rows, 50,000 anonymized city–store–product series times seven daily rows. Source revision `c374e85975c82816c495acfa904cc55ab14a47d3`; `data/eval.parquet`, SHA‑256 `1b118840664280c6b88bffc84c80ee1f54c05d911e354b7599e5da10995e960e`. No raw source data are bundled.
- **Grain and target:** One source date per city–store–product. The publisher's `stock_hour6_22_cnt` counts out-of-stock hours from **06:00 up to 22:00**, as checked on all 350,000 rows by summing binary vector indexes 6 through 21. A positive day has at least one such hour. Dates and hours are source reporting-clock values; no timezone offset is published or inferred. Sales fields are not used; the publisher's normalized sales scale is not a physical quantity.
- **Test design:** June 26–28, 2024 are warm-up only. Evaluate June 29–July 2. At the start of each evaluation date, the baseline asks whether **yesterday** had a labeled stockout; the broader rule asks whether **at least one of the previous three calendar days** did. Both rules are fixed ex ante for this comparison and use no data from the target day or later for the warning. No train-file rows, parameter fitting, or threshold optimization. This is a separate rule backtest, not the publisher's forecasting benchmark.
- **Unknowns and controls:** Both policies score exactly the same observations: three consecutive known prior labels and a known target day. Unknown target and unknown history are reported separately and never considered in-stock; duplicates are rejected. There were **zero** invalid labels and zero excluded test series-days in this snapshot. Stockout days were **88,592/200,000 (44.3%)**; this is a daily share of this four-day test, not the dataset's hourly rate.

| Outcome | Yesterday | Any of the previous 3 days |
|---|---:|---:|
| True alerts (TP) | 49,399 | 70,676 |
| False alerts (FP) | 31,672 | 63,156 |
| Missed stockout days (FN) | 39,193 | 17,916 |
| Correct no-alerts (TN) | 79,736 | 48,252 |
| Recall | 55.8% | 79.8% |
| Precision | 60.9% | 52.8% |
| Alerts per 1,000 scored | 405.4 | 669.2 |

The broader rule caught **21,277** additional positive days and produced **31,484** additional false alerts: **52,761** more alerts to review. It had higher recall and lower precision on each of the four dates, not a guarantee of effects outside this slice. Workload is represented by alert counts, not time or cost. Normalized retail availability is not a BOM-level inventory balance, real supplier-receipt delay, or evidence of foregone sales.

## Reproduce

From the repository root, use Python 3.12:

```sh
python3 -m pip install -r real_data/requirements.txt
python3 -m unittest discover -s real_data -p 'test_analyze.py' -v
python3 real_data/analyze.py --download --source .retail-source/eval.parquet
```

Omit `--download` with a local copy of the exact source file. Do not commit the working source directory or source parquet. The generator verifies the checksum and writes `real_data/index.html` plus [verification.json](verification.json). The source, HTML output, JSON output, and template must be distinct files. Open the HTML directly for an offline explorer (outbound links need internet). These outputs contain only aggregate counts, no series identifiers or raw observations.

## Related decisions, separate data

[Order Backlog](https://rangane90.github.io/rangane90/backlog/real-data/) handles open-item visibility; [Project Controls](https://rangane90.github.io/rangane90/project-controls/real-data/) looks at cost and progress. Those cases use their own sources; no purchase-order, SKU or project identifiers are shared.
