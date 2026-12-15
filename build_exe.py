"""
Separate Standalone .EXE Builder for Stellar Arena Pro.
Run AFTER testing with `python main.py`:
    pip install pyinstaller
    python build_exe.py
Output executable will be in: dist/StellarArenaPro.exe
"""

import os
import subprocess
import sys


def main():
    root = os.path.dirname(os.path.abspath(__file__))
    os.chdir(root)

    try:
        import PyInstaller  # noqa: F401
    except ImportError:
        print("[ERROR] PyInstaller not installed. Run: pip install pyinstaller")
        sys.exit(1)

    assets_dir = os.path.join(root, "assets")
    if not os.path.exists(assets_dir):
        print("[WARN] 'assets/' folder not found. Make sure images/gifs are inside 'assets/' before building!")

    sep = ";" if os.name == "nt" else ":"
    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onefile",
        "--windowed",
        "--name",
        "StellarArenaPro",
    ]

    icon_ico = os.path.join(assets_dir, "icon.ico")
    if os.path.exists(icon_ico):
        cmd.extend(["--icon", icon_ico])
        print(f"[INFO] Using icon: {icon_ico}")
    else:
        print("[WARN] assets/icon.ico not found -> building with default Windows icon.")

    if os.path.exists(assets_dir):
        cmd.extend(["--add-data", f"assets{sep}assets"])
    else:
        for fname in os.listdir(root):
            if fname.lower().endswith((".png", ".gif", ".ico")):
                cmd.extend(["--add-data", f"{fname}{sep}."])

    cmd.append("main.py")

    print("[BUILD] Running PyInstaller...")
    print(" ".join(cmd))
    result = subprocess.run(cmd)

    if result.returncode == 0:
        exe_path = os.path.join(root, "dist", "StellarArenaPro.exe" if os.name == "nt" else "StellarArenaPro")
        print("\n[SUCCESS] Build completed!")
        print(f"Executable ready at: {exe_path}")
        print("Note: Save files will be stored automatically in a 'data/' folder next to the .exe.")
    else:
        print("\n[FAILED] PyInstaller exited with errors.")
        sys.exit(result.returncode)


if __name__ == "__main__":
    main()
