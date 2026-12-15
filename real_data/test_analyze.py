import json
import unittest
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from analyze import check_paths, measure, recorded_stockout, render, validate_bytes


def record(day, out=False, key=1):
    hours = [0] * 24
    hours[9] = int(out)
    return dict(city_id=0, store_id=key, product_id=1, dt=f"2024-06-{day}",
                hours_stock_status=hours, stock_hour6_22_cnt=int(out))


class StockoutTests(unittest.TestCase):
    def score(self, records, target=29):
        d = date(2024, 6, target)
        return measure(records, d, d)["total"]

    def test_candidate_catches_intermittent_stockout(self):
        x = self.score([record(26, True), record(27),record(28),record(29,True)])
        self.assertEqual(x["recent"]["tp"], 1)
        self.assertEqual(x["yesterday"]["fn"], 1)

    def test_same_day_outcome_and_future_do_not_change_alert(self):
        old = [record(26),record(27),record(28)]
        for target in (False, True):
            x = self.score(old + [record(29,target),record(30,True)])
            for policy in ("recent", "yesterday"):
                self.assertEqual(x[policy]["tp"] + x[policy]["fp"], 0)

    def test_warning_requires_all_three_previous_calendar_days_in_both_rules(self):
        x = self.score([record(25),record(26),record(28,True),record(29)])
        self.assertEqual(x["scored"],0)
        self.assertEqual(x["unknownHistory"],1)
        self.assertEqual(x["yesterday"]["fp"],0)

    def test_excludes_missing_target_separately(self):
        x = self.score([record(26),record(27),record(28,True)])
        self.assertEqual(x["scored"],0)
        self.assertEqual(x["unknownTarget"],1)
        self.assertEqual(x["unknownHistory"],0)

    def test_nonbusiness_hour_does_not_count_and_inconsistency_is_unknown(self):
        r = record(26)
        r["hours_stock_status"][22] = 1
        self.assertIs(recorded_stockout(r), False)
        r["hours_stock_status"][21] = 1
        self.assertIsNone(recorded_stockout(r))
        r["stock_hour6_22_cnt"] = 1
        self.assertIs(recorded_stockout(r), True)

    def test_rejects_duplicate_and_bad_hash(self):
        with self.assertRaisesRegex(ValueError,"Duplicate"):
            self.score([record(28),record(28)])
        with TemporaryDirectory() as folder:
            p = Path(folder)/"eval.parquet"
            p.write_text("not the source")
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                validate_bytes(p)

    def test_output_collision_is_rejected(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / "input.parquet"
            with self.assertRaisesRegex(ValueError, "distinct files"):
                check_paths(source, root / "report.html", root / "." / "report.html")
            check_paths(source, root / "report.html", root / "report.json")

    def test_frozen_verification_json_rebuilds_committed_explorer(self):
        folder = Path(__file__).parent
        report = json.loads((folder / "verification.json").read_text(encoding="utf-8"))
        self.assertEqual(render(report, (folder / "template.html").read_text(encoding="utf-8")),
                         (folder / "index.html").read_text(encoding="utf-8"))
        self.assertEqual(report["total"]["scored"], 200_000)
        for rule in ("yesterday", "recent"):
            self.assertEqual(sum(report["total"][rule].values()), 200_000)

    def test_safe_report_render(self):
        data = {"value":"</script>"}
        text = render(data, "<script>__REPORT__</script>")
        self.assertEqual(text.count("</script>"),1)
        self.assertEqual(json.loads(text.removeprefix("<script>").removesuffix("</script>")),data)


if __name__=="__main__":
    unittest.main()
