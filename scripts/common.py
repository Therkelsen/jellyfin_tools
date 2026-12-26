from __future__ import annotations

import os
import sys

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = REPO_ROOT / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)


def load_dotenv(env_path: Path | None = None) -> None:
    if env_path is None:
        env_path = REPO_ROOT / ".env"
    if not env_path.is_file():
        return
    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def get_jellyfin_config() -> tuple[str, str, dict[str, str]]:
    load_dotenv()
    url = os.environ.get("JELLYFIN_URL", "http://localhost:8096").rstrip("/")
    api_key = os.environ.get("JELLYFIN_API_KEY", "").strip()
    if not api_key:
        print(
            "Error: JELLYFIN_API_KEY is not set.\n"
            "Add it to your .env file or run:\n"
            '  export JELLYFIN_API_KEY="your_key_here"',
            file=sys.stderr,
        )
        sys.exit(1)
    headers = {
        "Authorization": f'MediaBrowser Token="{api_key}"',
        "Accept": "application/json",
    }
    return url, api_key, headers


def fmt_size(num_bytes: float) -> str:
    if num_bytes <= 0:
        return "0.0 B"
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if num_bytes < 1024:
            return f"{num_bytes:.1f} {unit}"
        num_bytes /= 1024
    return f"{num_bytes:.1f} PB"
