"""Local configuration; do not log credential values."""
import os
from pathlib import Path

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]
OPTIONAL_KEYS = ("KAKAO_REST_API_KEY",)
KEY_NAMES = ("SEOUL_API_KEY", "DATA_GO_KR_API_KEY", *OPTIONAL_KEYS)


def load_keys(root: Path = ROOT) -> dict[str, str]:
    local = dotenv_values(root / ".env")
    return {
        key: os.environ.get(key, local.get(key) or "").strip()
        for key in KEY_NAMES
    }


def key_status(root: Path = ROOT) -> dict[str, bool]:
    return {key: bool(value) for key, value in load_keys(root).items()}
