import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from publish_release import publish_release, release_is_complete


class ReleasePublisherTests(unittest.TestCase):
    def test_release_check_requires_all_assets_and_publication(self):
        complete_release = {
            "draft": False,
            "assets": [
                {"name": "Kevin-Downloader.exe"},
                {"name": "Kevin-Portable.zip"},
                {"name": "SHA256SUMS.txt"},
            ],
        }
        with patch(
            "publish_release._github_api_request",
            return_value=complete_release,
        ):
            self.assertTrue(release_is_complete("v1.0.0", "test-token"))

        incomplete_release = dict(complete_release, draft=True)
        with patch(
            "publish_release._github_api_request",
            return_value=incomplete_release,
        ):
            self.assertFalse(release_is_complete("v1.0.0", "test-token"))

    def test_publish_creates_draft_uploads_assets_then_publishes(self):
        with tempfile.TemporaryDirectory() as directory:
            asset_paths = []
            for name in (
                "Kevin-Downloader.exe",
                "Kevin-Portable.zip",
                "SHA256SUMS.txt",
            ):
                path = Path(directory) / name
                path.write_bytes(name.encode("ascii"))
                asset_paths.append(path)

            calls = []

            def api_request(method, path, token, body=None):
                calls.append((method, path, body))
                if method == "GET":
                    return None
                if method == "POST":
                    self.assertEqual(body["tag_name"], "v1.0.0")
                    self.assertTrue(body["draft"])
                    return {
                        "id": 17,
                        "draft": True,
                        "assets": [],
                        "upload_url": (
                            "https://uploads.github.com/repos/imblock42-rgb/"
                            "Kevin-AI/releases/17/assets{?name,label}"
                        ),
                    }
                if method == "PATCH":
                    self.assertEqual(body, {"draft": False})
                    return {"id": 17, "draft": False}
                self.fail("Unexpected GitHub API request.")

            uploaded = []
            with patch(
                "publish_release._github_api_request",
                side_effect=api_request,
            ):
                with patch(
                    "publish_release._upload_asset",
                    side_effect=lambda _url, path, _token: uploaded.append(
                        Path(path).name
                    ),
                ):
                    result = publish_release(
                        "v1.0.0",
                        asset_paths,
                        "test-token",
                    )

        self.assertEqual(result, "v1.0.0")
        self.assertCountEqual(
            uploaded,
            [
                "Kevin-Downloader.exe",
                "Kevin-Portable.zip",
                "SHA256SUMS.txt",
            ],
        )
        self.assertEqual(
            [method for method, _path, _body in calls],
            ["GET", "POST", "PATCH"],
        )

    def test_publish_rejects_wrong_tag_or_asset_set(self):
        with tempfile.TemporaryDirectory() as directory:
            asset = Path(directory) / "unexpected.bin"
            asset.write_bytes(b"test")
            with self.assertRaises(ValueError):
                publish_release("main", [asset], "test-token")
            with self.assertRaises(ValueError):
                publish_release("v1.0.0", [asset], "test-token")


if __name__ == "__main__":
    unittest.main()
