import hashlib
import shutil
import threading
import time
from pathlib import Path


class FolderWatcher:
    """等待文件落盘稳定；主线程消费回调，成功后 acknowledge 并归档。"""
    def __init__(self, folder: Path, callback, stability_seconds=2, on_error=None):
        self.folder = Path(folder).resolve()
        self.callback = callback
        self.stability_seconds = stability_seconds
        self.on_error = on_error or (lambda message: None)
        self.stop_event = threading.Event()
        self.observed, self.inflight, self.processed = {}, {}, set()
        self.thread = None

    def poll_once(self):
        now = time.monotonic()
        for path in self.folder.iterdir():
            if not path.is_file() or path.suffix.lower() not in (".csv", ".xlsx") or path.name.startswith(("~$", ".")): continue
            info = path.stat()
            signature = (info.st_size, info.st_mtime_ns)
            old = self.observed.get(path)
            if old is None or old[0] != signature:
                self.observed[path] = (signature, now); continue
            if now - old[1] < self.stability_seconds or path in self.inflight: continue
            fingerprint = hashlib.sha256(path.read_bytes()).hexdigest()
            if fingerprint in self.processed: continue
            self.inflight[path] = (signature, fingerprint)
            self.callback(path)

    def acknowledge(self, path: Path, success: bool):
        path = Path(path).resolve()
        entry = self.inflight.pop(path, None)
        if not entry: return
        if not success:
            self.processed.add(entry[1])
            return  # 本轮不自动无限重试；重新启用监听可重试。
        # 导出成功后再次校验，采集器若改写了源文件则留待下一轮处理。
        if not path.exists() or hashlib.sha256(path.read_bytes()).hexdigest() != entry[1]: return
        archive = self.folder / "已处理"
        archive.mkdir(exist_ok=True)
        destination = archive / path.name
        if destination.exists(): destination = archive / (path.stem + "-" + entry[1][:12] + path.suffix)
        shutil.move(str(path), str(destination))
        self.processed.add(entry[1])
        self.observed.pop(path, None)

    def start(self):
        if self.thread and self.thread.is_alive(): return
        if not self.folder.is_dir(): raise ValueError("监听目录不存在")
        self.stop_event.clear()
        def loop():
            while not self.stop_event.is_set():
                try: self.poll_once()
                except (OSError, RuntimeError) as exc: self.on_error(f"监听文件失败：{type(exc).__name__}")
                self.stop_event.wait(.5)
        self.thread = threading.Thread(target=loop, daemon=True, name="ozon-folder-watcher")
        self.thread.start()

    def stop(self):
        self.stop_event.set()
        if self.thread: self.thread.join(timeout=2)
