import unittest

from growth.measure import aggregate_geo, intent_score


class MeasureTests(unittest.TestCase):
    def test_incomplete_intent_does_not_guess(self):
        weights = {"fit":70, "readiness":30}
        self.assertEqual(intent_score(weights,{"fit":100}), {"coverage":70,"score":None})
        self.assertEqual(intent_score(weights,{"fit":100,"readiness":50}), {"coverage":100,"score":85.0})
        with self.assertRaises(ValueError):
            intent_score(weights,{"fit":101})

    def test_failed_sample_keeps_its_own_count(self):
        cell = dict(engine="example",market="US",locale="en",mode="manual")
        rows = [dict(cell,status="success",brand_mentioned=True,citations=["https://example.org"]),
                dict(cell,status="failed"),dict(cell,mode="fixture",status="failed")]
        failed, manual = aggregate_geo(rows)
        self.assertIsNone(failed["mention_rate"])
        self.assertEqual(manual["mention_rate"],1.0)
        self.assertEqual(manual["failed"],1)
