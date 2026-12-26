import unittest

from services.analyzer import analyze_paragraph


class PipelineTests(unittest.TestCase):
    def test_keeps_vietnamese_compounds_as_one_internal_token(self):
        result = analyze_paragraph("Tôi dùng điện thoại ở Hà Nội.")
        tokens = [item["token"] for item in result["sentences"][0]["tokens"]]
        self.assertIn("điện_thoại", tokens)
        self.assertIn("hà_nội", tokens)

    def test_splits_paragraph_and_marks_question(self):
        result = analyze_paragraph("Ngày mai tôi đến trường. Bạn có đi không?")
        self.assertEqual(len(result["sentences"]), 2)
        self.assertEqual(result["sentences"][0]["sentence_type"], "statement")
        self.assertEqual(result["sentences"][1]["sentence_type"], "question")

    def test_returns_pos_for_each_token(self):
        result = analyze_paragraph("Tôi đến trường.")
        tokens = result["sentences"][0]["tokens"]
        self.assertTrue(all(item["pos"] for item in tokens))


if __name__ == "__main__":
    unittest.main()
