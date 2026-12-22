import unittest
from evaluate_pipeline import metrics


class EvaluationChecks(unittest.TestCase):
    def test_abstentions_are_never_negatives(self):
        m = metrics([(2, 2), (3, 0), (4, None), (0, 0), (1, 3)])
        self.assertEqual(m['coverage'], .8)
        self.assertEqual(m['graded_only']['sensitivity'], .5)
        self.assertEqual(m['graded_only']['npv'], .5)
        self.assertEqual(m['graded_only']['f1'], .5)
        self.assertEqual(m['referable_flagged_fraction_of_all_referable'], 1/3)
        self.assertEqual(m['per_grade_recall_including_abstentions'][4], 0)

    def test_no_grades(self):
        m = metrics([(0,None), (2,None)])
        self.assertEqual(m['coverage'], 0)
        self.assertIsNone(m['graded_only']['accuracy'])
        self.assertIsNone(m['graded_only']['precision_ppv'])
