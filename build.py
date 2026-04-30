"""
Build devtally into a standalone Windows exe.

Usage:
    python build.py

Output: dist/devtally.exe
"""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).parent
DIST = ROOT / "dist"
BUILD = ROOT / "build"


def main() -> None:
    # Ensure PyInstaller is available
    try:
        import PyInstaller  # noqa: F401
    except ImportError:
        print("PyInstaller not found — installing...")
        subprocess.run([sys.executable, "-m", "pip", "install", "pyinstaller"], check=True)

    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--onedir",
        "--console",
        "--name", "devtally",
        "--distpath", str(DIST),
        "--workpath", str(BUILD),
        "--specpath", str(BUILD),
        "--add-data", f"{ROOT / 'presets.json'}{';'}.",
        str(ROOT / "main.py"),
    ]

    print("Running PyInstaller...")
    result = subprocess.run(cmd, cwd=ROOT)

    if result.returncode == 0:
        exe = DIST / "devtally" / "devtally.exe"
        print(f"\nBuild succeeded: {exe}")
    else:
        print("\nBuild failed.")
        sys.exit(result.returncode)


if __name__ == "__main__":
    main()
