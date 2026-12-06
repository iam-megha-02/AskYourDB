import unittest
from tests.eval_set import results_match, EVAL_CASES
from tests.check_ground_truth import get_ground_truth


class ResultScoringTests(unittest.TestCase):
    def test_row_associations_matter(self):
        self.assertFalse(results_match([(1, 'A'), (2, 'B')], [(1, 'B'), (2, 'A')]))

    def test_duplicates_matter(self):
        self.assertFalse(results_match([(1,), (1,), (2,)], [(1,), (2,), (2,)]))

    def test_order_policy(self):
        self.assertTrue(results_match([(2,), (1,)], [(1,), (2,)]))
        self.assertFalse(results_match([(2,), (1,)], [(1,), (2,)], ordered=True))

    def test_numeric_tolerance(self):
        self.assertTrue(results_match([(10.004,)], [(10,)]))
        self.assertFalse(results_match([(10.01,)], [(10,)]))
        self.assertFalse(results_match([('10',)], [(10,)]))

    def test_null_and_shape(self):
        self.assertTrue(results_match([(None,)], [(None,)]))
        self.assertFalse(results_match([(None,)], [(0,)]))
        self.assertFalse(results_match([(1, 2)], [(1,)]))
        self.assertTrue(results_match([], []))
        self.assertFalse(results_match(None, []))

    def test_tolerance_matching_is_not_greedy(self):
        self.assertTrue(results_match([(0.004,), (0,)], [(0,), (0.008,)]))

    def test_all_cases_have_executable_references(self):
        expected = get_ground_truth()
        self.assertEqual(len(EVAL_CASES), 18)
        for case in EVAL_CASES:
            self.assertIn(case['key'], expected)

    def test_monthly_reference_matches_absolute_change_contract(self):
        rows = get_ground_truth()['monthly_change']
        self.assertIsNone(rows[0][2])
        for previous, current in zip(rows, rows[1:]):
            self.assertEqual(current[2], abs(current[1] - previous[1]))


if __name__ == '__main__':
    unittest.main()
