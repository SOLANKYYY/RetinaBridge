import unittest
from unittest.mock import Mock, patch

import numpy as np

import inference
from screening_policy import MANIFEST, abstain, verify_contract


class PolicyChecks(unittest.TestCase):
    def test_contract(self):
        verify_contract()
        with patch.dict(MANIFEST, gate_sha256='wrong'):
            with self.assertRaises(RuntimeError):
                verify_contract()

    def test_decisions(self):
        self.assertTrue(abstain([.49, .21, .2, .05, .05]))
        self.assertTrue(abstain([.51, .49, 0, 0, 0]))
        self.assertTrue(abstain([np.nan, .9, 0, 0, 0]))
        self.assertFalse(abstain([.1, .7, .1, .05, .05]))

    def test_inconclusive_no_grade_or_overlay(self):
        rgb = np.zeros((224, 224, 3), np.uint8)
        model = Mock()
        model.attention.return_value = ([.51, .49, 0, 0, 0], rgb, True)
        with patch.object(inference, 'decode', return_value=rgb), patch.object(
                inference, 'inspect_fundus', return_value={'accepted': True}):
            result = inference.analyze(b'fixture', model)
        self.assertEqual(result['abstention_reason'], 'uncertain_prediction')
        for key in ('grade', 'score', 'heatmap'):
            self.assertIsNone(result[key])
