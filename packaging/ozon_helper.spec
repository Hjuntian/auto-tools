from pathlib import Path

root = Path(SPECPATH).parent
a = Analysis(
    [str(root / 'app/main.py')],
    pathex=[str(root)],
    binaries=[],
    datas=[(str(root / 'presets'), 'presets'), (str(root / 'assets'), 'assets')],
    hiddenimports=['PIL.JpegImagePlugin', 'openpyxl', 'boto3', 'botocore'],
    hookspath=[],
    runtime_hooks=[],
    excludes=['pytest', 'tkinter', 'pandas', 'matplotlib'],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name='OzonHelper', debug=False,
          bootloader_ignore_signals=False, strip=False, upx=False, console=False,
          icon=str(root / 'assets/app_icon.ico'))
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name='OzonHelper')
