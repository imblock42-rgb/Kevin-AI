import json
import logging
import os
from datetime import datetime, timezone

from config import get_resource_path, get_user_data_dir


POLICY_VERSION = "1.4"
CONSENT_FILE = "privacy_consent.json"
POLICY_FILE = "PRIVACY_POLICY.md"


def load_privacy_policy():
    return get_resource_path(POLICY_FILE).read_text(encoding="utf-8")


def _consent_path():
    return get_user_data_dir() / CONSENT_FILE


def has_current_consent():
    path = _consent_path()
    if not path.exists():
        return False
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        logging.warning("Файл согласия повреждён; требуется повторное подтверждение.")
        return False
    if not isinstance(data, dict):
        logging.warning("Файл согласия имеет неверный формат; требуется повторное подтверждение.")
        return False
    return (
        data.get("accepted") is True
        and data.get("policy_version") == POLICY_VERSION
    )


def save_consent():
    path = _consent_path()
    temporary_path = path.with_suffix(".json.tmp")
    data = {
        "accepted": True,
        "policy_version": POLICY_VERSION,
        "accepted_at": datetime.now(timezone.utc).isoformat(),
    }
    temporary_path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    os.replace(temporary_path, path)
