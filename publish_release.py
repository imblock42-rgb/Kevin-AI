import argparse
import hashlib
import http.client
import json
import os
import re
import ssl
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path


OWNER = "imblock42-rgb"
REPOSITORY = "Kevin-AI"
API_ROOT = "https://api.github.com/repos/{}/{}".format(OWNER, REPOSITORY)
REQUIRED_ASSETS = {
    "Kevin-Downloader.exe",
    "Kevin-Portable.zip",
    "SHA256SUMS.txt",
}


def _validate_tag(tag):
    if not isinstance(tag, str) or not re.fullmatch(r"v\d+\.\d+\.\d+", tag):
        raise ValueError("Release tag must use vMAJOR.MINOR.PATCH format.")
    return tag


def _github_api_request(method, path, token, body=None):
    request_body = (
        json.dumps(body).encode("utf-8") if body is not None else None
    )
    request = urllib.request.Request(
        API_ROOT + path,
        data=request_body,
        method=method,
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": "Bearer " + token,
            "User-Agent": "Kevin-AI-release-workflow",
            "X-GitHub-Api-Version": "2022-11-28",
            **({"Content-Type": "application/json"} if body is not None else {}),
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=45) as response:
            content = response.read(2 * 1024 * 1024)
    except urllib.error.HTTPError as error:
        if error.code == 404 and method == "GET":
            return None
        raise RuntimeError(
            "GitHub API request failed with HTTP {}.".format(error.code)
        ) from error
    try:
        return json.loads(content.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise RuntimeError("GitHub API returned invalid JSON.") from error


def _release_for_tag(tag, token):
    return _github_api_request(
        "GET",
        "/releases/tags/{}".format(urllib.parse.quote(_validate_tag(tag), safe="")),
        token,
    )


def _asset_names(release):
    assets = release.get("assets")
    if not isinstance(assets, list):
        raise RuntimeError("GitHub release metadata contains no asset list.")
    return {
        asset.get("name")
        for asset in assets
        if isinstance(asset, dict) and isinstance(asset.get("name"), str)
    }


def release_is_complete(tag, token):
    release = _release_for_tag(tag, token)
    return bool(
        release
        and not release.get("draft")
        and REQUIRED_ASSETS.issubset(_asset_names(release))
    )


def _sha256_file(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _upload_asset(upload_url, path, token):
    path = Path(path)
    parsed = urllib.parse.urlsplit(upload_url.split("{", 1)[0])
    if (
        parsed.scheme != "https"
        or parsed.hostname != "uploads.github.com"
        or parsed.username
        or parsed.password
        or parsed.port not in (None, 443)
    ):
        raise ValueError("GitHub returned an unsafe release upload URL.")
    request_path = parsed.path + "?" + urllib.parse.urlencode({"name": path.name})
    connection = http.client.HTTPSConnection(
        parsed.hostname,
        port=parsed.port or 443,
        timeout=300,
        context=ssl.create_default_context(),
    )
    try:
        connection.putrequest("POST", request_path)
        connection.putheader("Authorization", "Bearer " + token)
        connection.putheader("Accept", "application/vnd.github+json")
        connection.putheader("Content-Type", "application/octet-stream")
        connection.putheader("Content-Length", str(path.stat().st_size))
        connection.putheader("User-Agent", "Kevin-AI-release-workflow")
        connection.putheader("X-GitHub-Api-Version", "2022-11-28")
        connection.endheaders()
        with path.open("rb") as source:
            for chunk in iter(lambda: source.read(1024 * 1024), b""):
                connection.send(chunk)
        response = connection.getresponse()
        content = response.read(1024 * 1024)
        if response.status != 201:
            raise RuntimeError(
                "GitHub asset upload failed with HTTP {}.".format(response.status)
            )
    finally:
        connection.close()

    try:
        uploaded = json.loads(content.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise RuntimeError("GitHub returned invalid asset metadata.") from error
    expected_hash = _sha256_file(path)
    if (
        uploaded.get("name") != path.name
        or uploaded.get("size") != path.stat().st_size
        or uploaded.get("digest") not in (None, "sha256:" + expected_hash)
    ):
        raise RuntimeError("Uploaded release asset failed metadata verification.")
    return uploaded


def _find_existing_asset(release, path):
    for asset in release.get("assets", []):
        if isinstance(asset, dict) and asset.get("name") == path.name:
            return asset
    return None


def publish_release(tag, asset_paths, token):
    tag = _validate_tag(tag)
    asset_paths = [Path(path) for path in asset_paths]
    names = [path.name for path in asset_paths]
    if set(names) != REQUIRED_ASSETS or len(names) != len(REQUIRED_ASSETS):
        raise ValueError("The release must contain exactly the three required assets.")
    for path in asset_paths:
        if not path.is_file():
            raise FileNotFoundError("Release asset not found: {}".format(path))

    release = _release_for_tag(tag, token)
    if release is None:
        release = _github_api_request(
            "POST",
            "/releases",
            token,
            {
                "tag_name": tag,
                "name": "Kevin " + tag,
                "generate_release_notes": True,
                "draft": True,
                "prerelease": False,
            },
        )
    if not isinstance(release, dict):
        raise RuntimeError("GitHub did not return release metadata.")

    upload_url = release.get("upload_url")
    if not isinstance(upload_url, str):
        raise RuntimeError("GitHub release metadata has no upload URL.")

    for path in asset_paths:
        existing = _find_existing_asset(release, path)
        if existing is not None:
            expected_hash = _sha256_file(path)
            if (
                existing.get("size") != path.stat().st_size
                or existing.get("digest") != "sha256:" + expected_hash
            ):
                raise RuntimeError(
                    "Existing draft asset {} does not match this build.".format(
                        path.name
                    )
                )
            continue
        _upload_asset(upload_url, path, token)

    if release.get("draft"):
        release_id = release.get("id")
        if not isinstance(release_id, int):
            raise RuntimeError("GitHub release metadata has no valid release ID.")
        _github_api_request(
            "PATCH",
            "/releases/{}".format(release_id),
            token,
            {"draft": False},
        )
    return tag


def _get_token():
    token = os.environ.get("GH_TOKEN")
    if not token:
        raise RuntimeError("The GH_TOKEN environment variable is required.")
    return token


def _write_github_output(name, value):
    output_path = os.environ.get("GITHUB_OUTPUT")
    if output_path:
        with Path(output_path).open("a", encoding="utf-8", newline="\n") as output:
            output.write("{}={}\n".format(name, str(value).lower()))
    else:
        print("{}={}".format(name, str(value).lower()))


def main():
    parser = argparse.ArgumentParser()
    subparsers = parser.add_subparsers(dest="command", required=True)
    check_parser = subparsers.add_parser("check")
    check_parser.add_argument("--tag", required=True)
    publish_parser = subparsers.add_parser("publish")
    publish_parser.add_argument("--tag", required=True)
    publish_parser.add_argument("--assets", nargs="+", required=True)
    arguments = parser.parse_args()
    token = _get_token()

    if arguments.command == "check":
        _write_github_output(
            "exists",
            release_is_complete(arguments.tag, token),
        )
    else:
        print(
            "Published release {}".format(
                publish_release(arguments.tag, arguments.assets, token)
            )
        )


if __name__ == "__main__":
    main()
