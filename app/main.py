import argparse
import sys
from pathlib import Path

from app.paths import data_dir


def main(argv=None):
    parser = argparse.ArgumentParser(description="OzonHelper 桌面端与离线批处理")
    parser.add_argument("source", nargs="?", help="CSV/XLSX 源表；不传则启动桌面端")
    parser.add_argument("--demo", action="store_true", help="离线演示，无云调用")
    parser.add_argument("--output", type=Path, default=Path("outputs/demo"))
    parser.add_argument("--profile", type=Path)
    parser.add_argument("--data-dir", type=Path)
    args = parser.parse_args(argv)
    root = args.data_dir or data_dir()
    root.mkdir(parents=True, exist_ok=True)
    if args.source:
        from app.core.pipeline import Pipeline
        from app.core.profile_manager import load_credentials, load_profile
        profile_path = args.profile or (root / "current.ozonprofile" if (root / "current.ozonprofile").exists() else None)
        profile = load_profile(profile_path)
        try:
            products = Pipeline(profile, root, load_credentials(root), demo=args.demo,
                on_progress=lambda e: print(f"{e.sku}: {e.stage} {e.message}")).run(args.source, args.output, "fast")
        except (ValueError, OSError) as exc:
            print(f"处理失败：{exc}", file=sys.stderr)
            return 1
        from collections import Counter
        print(dict(Counter(p.status for p in products)))
        print("输出目录：", args.output.resolve())
        return 1 if any(p.status == "error" for p in products) else 0
    try:
        from PySide6.QtGui import QFont
        from PySide6.QtWidgets import QApplication, QMessageBox
        from app.gui.main_window import MainWindow
    except ModuleNotFoundError as exc:
        print(f"缺少桌面依赖 {exc.name}。请运行 python -m pip install -e '.[dev]'", file=sys.stderr)
        return 2
    app = QApplication(sys.argv[:1])
    app.setApplicationName("OzonHelper")
    app.setOrganizationName("OzonHelper")
    font = QFont("Microsoft YaHei" if sys.platform == "win32" else "PingFang SC")
    font.setPointSize(10)
    app.setFont(font)
    def exception_hook(kind, value, trace):
        QMessageBox.critical(None, "OzonHelper 运行异常", f"{kind.__name__}：请检查本机配置或恢复默认策略后重试。")
    sys.excepthook = exception_hook
    try: window = MainWindow(root)
    except Exception as exc:
        QMessageBox.critical(None, "启动失败", str(exc)); return 1
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
