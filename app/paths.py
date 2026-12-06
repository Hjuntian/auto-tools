import os
import sys
from pathlib import Path


def resource_path(relative: str) -> Path:
    source = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1])) / relative
    return source if source.exists() else Path(sys.prefix) / "share/ozon-helper" / relative


def data_dir() -> Path:
    override = os.environ.get("OZON_HELPER_DATA")
    if override:
        root = Path(override)
    elif sys.platform == "win32":
        root = Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData/Local"))) / "OzonHelper"
    elif sys.platform == "darwin":
        root = Path.home() / "Library/Application Support/OzonHelper"
    else:
        root = Path(os.environ.get("XDG_DATA_HOME", str(Path.home() / ".local/share"))) / "OzonHelper"
    root.mkdir(parents=True, exist_ok=True)
    return root
