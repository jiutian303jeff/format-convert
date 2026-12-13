"""Gather installed wheel license notices for the standalone app."""
import shutil
import sys
from importlib.metadata import distribution
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "build" / "notices"
PACKAGES = ("PyQt6", "PyQt6-Qt6", "PyQt6-sip", "pillow", "python-docx", "lxml",
            "markdown-it-py", "mdurl", "pypdfium2", "typing_extensions", "pyinstaller",
            "imageio-ffmpeg", "pillow-heif", "resvg-py", "vtracer", "numpy",
            "onnxruntime", "flatbuffers", "protobuf", "rawpy")


def main():
    OUTPUT.mkdir(parents=True, exist_ok=True)
    shutil.copy2(ROOT / "LICENSE", OUTPUT / "Format-Convert-GPL-3.0.txt")
    shutil.copy2(Path(sys.base_prefix) / "LICENSE.txt", OUTPUT / "Python-LICENSE.txt")
    for notice in ("U2NET-LICENSE.txt", "CREDITS.txt"):
        shutil.copy2(ROOT / "assets" / notice, OUTPUT / notice)
    for package in PACKAGES:
        dist = distribution(package)
        for entry in dist.files or []:
            parts = [p.lower() for p in entry.parts]
            filename = parts[-1]
            if ("licenses" in parts or filename.startswith(("license", "copying", "notice"))
                    or "third_party" in parts and filename.endswith(".txt")):
                source = Path(dist.locate_file(entry))
                if source.is_file() and ".." not in entry.parts:
                    dest = OUTPUT / package / entry
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(source, dest)


if __name__ == "__main__":
    main()

