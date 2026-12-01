import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from copilot import store, web  # noqa: E402


class CheckAFlat(unittest.TestCase):
    def test_societies_listed(self):
        code, body = web.societies()
        names = {s["society"] for s in body["societies"]}
        self.assertEqual(code, 200)
        self.assertGreaterEqual(len(names), 8)
        self.assertIn("Nilgiri CHS", names)

    def test_benchmark_matches_sample_case(self):
        code, r = web.check({"society": "Nilgiri CHS", "flat": "B-702", "carpet_sqft": 540, "asking_inr": 13_800_000}, ip="c1")
        self.assertEqual(code, 200)
        self.assertEqual(r["state"], "Supported")
        self.assertIn("25,556", r["answer"])
        self.assertEqual(r["summary"]["count"], 4)

    def test_other_society_and_below_wording(self):
        code, r = web.check({"society": "Gulmohar CHS", "carpet_sqft": 590, "asking_inr": 17_500_000}, ip="c2")
        self.assertEqual(code, 200)
        self.assertNotIn("-", r["answer"].split("so the ask is")[1].split("(")[0])  # never "-x% above"

    def test_thin_data_is_unable_to_verify(self):
        code, r = web.check({"society": "Ashoka Towers CHS", "carpet_sqft": 640, "asking_inr": 16_000_000}, ip="c3")
        self.assertEqual(r["state"], "Unable to verify")

    def test_outlier_excluded(self):
        code, r = web.check({"society": "Palm Grove CHS", "carpet_sqft": 640, "asking_inr": 9_000_000}, ip="c4")
        self.assertTrue(any("outlier" in e["text"] for e in r["evidence"]))

    def test_every_citation_resolves(self):
        for soc in [s["society"] for s in store.societies()]:
            code, r = web.check({"society": soc, "carpet_sqft": 560, "asking_inr": 15_000_000}, ip="c5-" + soc)
            for e in r["evidence"]:
                if e["cite"]:
                    self.assertIn(e["cite"], r["sources"])

    def test_bad_input(self):
        self.assertEqual(web.check({"society": "Nope", "carpet_sqft": 500, "asking_inr": 1e7}, ip="c6")[0], 400)
        self.assertEqual(web.check({"society": "Nilgiri CHS", "carpet_sqft": "", "asking_inr": 1e7}, ip="c6")[0], 400)
        self.assertEqual(web.check({"society": "Nilgiri CHS", "carpet_sqft": 500, "asking_inr": 50}, ip="c6")[0], 400)
        self.assertEqual(web.check({}, ip="c6")[0], 400)


if __name__ == "__main__":
    unittest.main()
