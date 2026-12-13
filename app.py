"""Windows entry point, shared by the source and frozen builds."""
import argparse
import sys
from pathlib import Path

from PyQt6.QtCore import QLocale, Qt
from PyQt6.QtGui import QFont, QIcon
from PyQt6.QtWidgets import QApplication

from converter.engine import convert
from converter.ui import Window


def run_batch(arguments):
    """Allow PowerShell and other desktop tools to automate the same encoders."""
    parser = argparse.ArgumentParser(description="Convert local files without opening the window.")
    parser.add_argument("--convert-to", required=True)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--remove-background", action="store_true")
    parser.add_argument("files", type=Path, nargs="+")
    args = parser.parse_args(arguments)
    folder = args.output or args.files[0].parent / "Converted_Files"
    failed = False
    for source in args.files:
        try:
            results = convert(source, args.convert_to.lower(), folder,
                              {"remove_bg": args.remove_background})
            if sys.stdout:
                for path in results:
                    print(path)
        except Exception as error:
            failed = True
            if sys.stderr:
                print(f"Failed · {source.name} — {error}", file=sys.stderr)
    return int(failed)


def main():
    QLocale.setDefault(QLocale(QLocale.Language.English, QLocale.Country.UnitedStates))
    app = QApplication(sys.argv)
    app.setApplicationName("Format Convert")
    app.setStyle("Fusion")
    app.styleHints().setColorScheme(Qt.ColorScheme.Light)
    app.setFont(QFont("Segoe UI", 10))
    app.setWindowIcon(QIcon(str(Path(__file__).resolve().parent / "assets" / "app.ico")))
    if "--convert-to" in sys.argv:
        return run_batch(sys.argv[1:])
    window = Window()
    window.show()
    window.add_files([Path(arg) for arg in sys.argv[1:] if Path(arg).is_file()])
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())

