import unittest
from normalize import normalize_clinic, extract_price_krw, process_reviews, SAMPLE_REVIEWS


class TestNormalizer(unittest.TestCase):
    def test_clinic_aliases(self):
        cid1, name1 = normalize_clinic("바노바기성형외과")
        cid2, name2 = normalize_clinic("Banobagi PS")
        self.assertEqual(cid1, cid2)
        self.assertEqual(name1, "Banobagi Plastic Surgery")
        self.assertEqual(name1, name2)

    def test_krw_price_parsing(self):
        self.assertEqual(extract_price_krw("코성형 450만원"), 4_500_000)
        self.assertEqual(extract_price_krw("안면윤곽 ₩8,500,000"), 8_500_000)
        self.assertIsNone(extract_price_krw("Great consultation"))

    def test_dedup_and_trust_scoring(self):
        out = process_reviews(SAMPLE_REVIEWS)
        self.assertEqual(len(out), 4)
        self.assertEqual(out[0].trust_score, 100)
        self.assertIsNone(out[0].duplicate_of)
        self.assertEqual(out[1].duplicate_of, "naver-001")
        self.assertIn("near_duplicate_cross_source", out[1].flags)
        self.assertLess(out[1].trust_score, 45)
        self.assertIn("unmapped_clinic_alias", out[3].flags)


if __name__ == "__main__":
    unittest.main()
