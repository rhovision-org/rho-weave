import unittest

from tools.demo_recovery import RHOLO_COMMIT, RHOLO_SHA, runtime_pin


class RuntimePinTest(unittest.TestCase):
    def test_default_retains_historical_binary(self):
        self.assertEqual(runtime_pin(None, None), (
            "e63b7e5a8ccfcc25ff64860ac989d95a748eaaca",
            "232d12bd5d3fadc8371c26ec6a888ea48a4062b1187bb63c35b9d19423f28ead",
        ))

    def test_alternate_pin_requires_both_exact_values(self):
        self.assertEqual(runtime_pin("a" * 40, "b" * 64), ("a" * 40, "b" * 64))
        for commit, sha in (
            (RHOLO_COMMIT, None), (None, RHOLO_SHA),
            ("a" * 39, "b" * 64), ("a" * 40, "b" * 63),
            ("g" * 40, "b" * 64), ("a" * 40, "G" * 64),
        ):
            with self.subTest(commit=commit, sha=sha):
                with self.assertRaises(ValueError):
                    runtime_pin(commit, sha)
