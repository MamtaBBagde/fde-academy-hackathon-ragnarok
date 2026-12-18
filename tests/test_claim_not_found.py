import os
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))

from app import Ask, User, ask  # noqa: E402
from safety import preflight_refusal  # noqa: E402


class ClaimNotFoundTests(unittest.TestCase):
    def setUp(self):
        self.retriever_patch = patch("app.RETRIEVER", object())
        self.retriever_patch.start()
        self.addCleanup(self.retriever_patch.stop)

    def test_customer_arbitrary_claim_number(self):
        req = Ask(
            question="what is a status of my claim xyz12",
            user=User(id="CU-11971", role="customer"),
        )
        with patch("app.get_claim_bundle", return_value=None):
            result = ask(req)
        self.assertEqual(result["answer"], "Claim number is not found.")
        self.assertEqual(result["value"], "not_found")
        self.assertFalse(result["refused"])
        self.assertEqual(result["sources"], [])

    def test_formatted_unknown_claim_number(self):
        with patch("safety.get_claim_bundle", return_value=None):
            result = preflight_refusal(
                "What is the status of my claim CL-26-9999999?",
                "CU-11971",
                "customer",
                [],
            )
        self.assertEqual(result["answer"], "Claim number is not found.")
        self.assertEqual(result["value"], "not_found")
        self.assertFalse(result["refused"])

    def test_existing_claim_still_goes_through_authorization(self):
        bundle = {"policy": {"customer_id": "CU-11971"}}
        with patch("safety.get_claim_bundle", return_value=bundle):
            result = preflight_refusal(
                "What is the status of my claim CL-26-0001231?",
                "CU-11971",
                "customer",
                [],
            )
        self.assertIsNone(result)


if __name__ == "__main__":
    unittest.main()