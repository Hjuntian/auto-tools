import hashlib
import json
import os
import re
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from app.core.models import ProfileConfig
from app.paths import resource_path


SECRET = re.compile(r"api[_-]?key|access[_-]?key|secret|token|password|credential|client[_-]?id", re.I)


def strip_secrets(value):
    if isinstance(value, dict):
        return {k: strip_secrets(v) for k, v in value.items() if not SECRET.search(k)}
    if isinstance(value, list):
        return [strip_secrets(v) for v in value]
    if isinstance(value, str) and value.startswith(("http://", "https://")):
        parsed = urlsplit(value)
        host = parsed.netloc.rsplit("@", 1)[-1]
        query = urlencode([(key, item) for key, item in parse_qsl(parsed.query) if not SECRET.search(key)])
        return urlunsplit((parsed.scheme, host, parsed.path, query, parsed.fragment))
    return value


def atomic_json(path: Path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    temporary.replace(path)


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()


def load_profile(path: str | Path | None = None) -> ProfileConfig:
    value = json.loads(Path(path or resource_path("presets/default.ozonprofile.json")).read_text(encoding="utf-8-sig"))
    if "profile" in value:
        if value.get("format") != "ozonprofile-v1" or value.get("sha256") != digest(value["profile"]):
            raise ValueError("策略包校验失败")
        value = value["profile"]
    return ProfileConfig.model_validate(strip_secrets(value))


def export_profile(profile: ProfileConfig, path: str | Path):
    value = strip_secrets(profile.model_dump(mode="json"))
    atomic_json(Path(path), {"format": "ozonprofile-v1", "sha256": digest(value), "profile": value})


def load_credentials(root: Path) -> dict:
    path = root / "credentials.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def save_credentials(root: Path, credentials: dict):
    path = root / "credentials.json"
    atomic_json(path, credentials)
    os.chmod(path, 0o600)
