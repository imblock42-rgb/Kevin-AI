import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from core.privacy import has_current_consent, save_consent


class PrivacyConsentTests(unittest.TestCase):
    def test_existing_saved_consent_with_policy_hash_remains_valid(self):
        with tempfile.TemporaryDirectory() as directory:
            consent_path = Path(directory) / "privacy_consent.json"
            consent_path.write_text(
                json.dumps(
                    {
                        "accepted": True,
                        "policy_version": "1.4",
                        "policy_hash": "hash-from-previous-build",
                        "accepted_at": "2026-12-08T11:41:13+00:00",
                    }
                ),
                encoding="utf-8",
            )
            with patch("core.privacy._consent_path", return_value=consent_path):
                self.assertTrue(has_current_consent())

    def test_accepted_consent_is_not_repeated_for_same_policy_version(self):
        with tempfile.TemporaryDirectory() as directory:
            consent_path = Path(directory) / "privacy_consent.json"
            with patch("core.privacy._consent_path", return_value=consent_path):
                with patch(
                    "core.privacy.load_privacy_policy",
                    return_value="policy version one",
                ):
                    save_consent()
                    self.assertTrue(has_current_consent())

                with patch(
                    "core.privacy.load_privacy_policy",
                    return_value="policy version two",
                ):
                    self.assertTrue(has_current_consent())

    def test_new_policy_version_requires_new_consent(self):
        with tempfile.TemporaryDirectory() as directory:
            consent_path = Path(directory) / "privacy_consent.json"
            with patch("core.privacy._consent_path", return_value=consent_path):
                with patch("core.privacy.POLICY_VERSION", "1.3"):
                    save_consent()
                with patch("core.privacy.POLICY_VERSION", "1.4"):
                    self.assertFalse(has_current_consent())


if __name__ == "__main__":
    unittest.main()
