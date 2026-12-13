"""Windows entry point, shared by the source and frozen builds."""
import sys
from pathlib import Path

from PyQt6.QtCore import QLocale, Qt
from PyQt6.QtGui import QFont, QIcon
from PyQt6.QtWidgets import QApplication

from converter.ui import Window


def main():
    QLocale.setDefault(QLocale(QLocale.Language.English, QLocale.Country.UnitedStates))
    app = QApplication(sys.argv)
    app.setApplicationName("Format Convert")
    app.setStyle("Fusion")
    app.styleHints().setColorScheme(Qt.ColorScheme.Light)
    app.setFont(QFont("Segoe UI", 10))
    app.setWindowIcon(QIcon(str(Path(__file__).resolve().parent / "assets" / "app.ico")))
    window = Window()
    window.show()
    window.add_files([Path(arg) for arg in sys.argv[1:] if Path(arg).is_file()])
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())

