"""
Key cache and filename utilities.
"""

import json
import re
from pathlib import Path

from backend.config import KEY_CACHE


def clean_filename(s: str) -> str:
    s = re.sub(r'[<>:"/\\|?*]', '', s)
    s = re.sub(r'\s+', '_', s.strip())
    return s[:200]


def clean_dirname(s: str) -> str:
    """Clean a string for use as a directory name (keeps spaces)."""
    s = re.sub(r'[<>:"/\\|?*]', '', s)
    s = re.sub(r'\s+', ' ', s.strip())
    return s[:200]


def load_key_cache() -> dict:
    try:
        return json.loads(KEY_CACHE.read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def save_key_cache(cache: dict):
    KEY_CACHE.parent.mkdir(parents=True, exist_ok=True)
    KEY_CACHE.write_text(json.dumps(cache, indent=2))
