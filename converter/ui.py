"""Desktop interface. Only the worker thread performs conversions."""
from pathlib import Path

from PyQt6.QtCore import Qt, QThread, QUrl, pyqtSignal
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtWidgets import (
    QAbstractItemView, QApplication, QComboBox, QFileDialog, QFrame,
    QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QPlainTextEdit,
    QProgressBar, QPushButton, QVBoxLayout, QWidget,
)
from .engine import ConversionError, EXTENSIONS, TARGETS, common_targets, convert, kind

STYLE = """
QWidget { color: #172e2a; }
QWidget#window { background: #f3f6f3; }
QFrame#card { background: white; border: 1px solid #cfdbd4; border-radius: 14px; }
QLabel { background: transparent; }
QLabel#title { font-size: 26px; font-weight: 700; }
QLabel#section { font-size: 18px; font-weight: 650; }
QLabel#muted { color: #50675d; }
QFrame#drop { background: #eff8f1; border: 2px dashed #87b898; border-radius: 12px; }
QFrame#drop[hover="true"] { background: #d4f3df; border-color: #18744e; }
QPushButton, QComboBox { background: white; border: 1px solid #b9c9be; border-radius: 7px; padding: 7px 12px; }
QPushButton:hover, QComboBox:hover { background: #edf5ef; border-color: #508769; }
QPushButton#primary { background: #176643; color: white; font-weight: 650; padding: 11px; }
QPushButton#primary:hover { background: #105537; }
QPushButton:disabled, QPushButton#primary:disabled, QComboBox:disabled { color: #64746b; background: #e5ebe6; border-color: #d6e0d9; }
QPushButton:focus, QComboBox:focus, QListWidget:focus { border: 2px solid #216c51; }
QListWidget, QPlainTextEdit { background: #fbfcfa; border: 1px solid #d7e1d9; border-radius: 7px; padding: 5px; }
QListWidget::item { padding: 4px; }
QListWidget::item:selected { background: #d7eee0; color: #143e2b; }
QProgressBar { background: #dce6de; border: 0; border-radius: 3px; max-height: 6px; }
QProgressBar::chunk { background: #2f9361; border-radius: 3px; }
"""


def label(text, style=""):
    item = QLabel(text)
    item.setTextFormat(Qt.TextFormat.PlainText)
    item.setObjectName(style)
    return item


def button(text, callback):
    item = QPushButton(text)
    item.clicked.connect(callback)
    return item


def card():
    frame = QFrame()
    frame.setObjectName("card")
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(18, 16, 18, 16)
    layout.setSpacing(8)
    return frame, layout


class DropZone(QFrame):
    dropped = pyqtSignal(list)

    def __init__(self, browse):
        super().__init__()
        self.setObjectName("drop")
        self.setAcceptDrops(True)
        box = QVBoxLayout(self)
        box.setAlignment(Qt.AlignmentFlag.AlignCenter)
        box.addWidget(label("Drop files here", "section"), alignment=Qt.AlignmentFlag.AlignCenter)
        box.addWidget(button("Browse Files", browse), alignment=Qt.AlignmentFlag.AlignCenter)
        self.setMinimumHeight(102)

    def highlight(self, active):
        self.setProperty("hover", active)
        self.style().unpolish(self)
        self.style().polish(self)

    def dragEnterEvent(self, event):
        if any(url.isLocalFile() for url in event.mimeData().urls()):
            event.acceptProposedAction()
            self.highlight(True)

    def dragLeaveEvent(self, event):
        self.highlight(False)

    def dropEvent(self, event):
        self.highlight(False)
        files = [Path(u.toLocalFile()) for u in event.mimeData().urls() if u.isLocalFile()]
        self.dropped.emit(files)
        event.acceptProposedAction()


class Batch(QThread):
    started_file = pyqtSignal(str)
    result = pyqtSignal(int, bool, str)

    def __init__(self, paths, target, destination):
        super().__init__()
        self.paths, self.target, self.destination = paths, target, destination

    def run(self):
        for index, path in enumerate(self.paths, 1):
            self.started_file.emit(path.name)
            try:
                outputs = convert(path, self.target, self.destination)
                detail = outputs[0].name
                if len(outputs) > 1:
                    detail += f" through {outputs[-1].name} ({len(outputs)} pages)"
                self.result.emit(index, True, f"Success · {path.name} → {detail}")
            except Exception as error:
                # Translate library and system errors here so OS language never leaks into the UI.
                if isinstance(error, ConversionError):
                    detail = str(error)
                elif isinstance(error, PermissionError):
                    detail = "Access denied. Check folder permissions and close files in use."
                elif isinstance(error, FileNotFoundError):
                    detail = "The file or folder is unavailable."
                elif isinstance(error, UnicodeError):
                    detail = "Save the text as UTF-8 or UTF-16 and try again."
                else:
                    detail = "The file could not be converted. Check its format, password protection, and available disk space."
                self.result.emit(index, False, f"Failed · {path.name} — {detail}")


class Window(QWidget):
    def __init__(self):
        super().__init__()
        self.paths = []
        self.custom_folder = self.last_folder = self.worker = None
        self.successes = 0
        self.setObjectName("window")
        self.setWindowTitle("Format Convert — File Format Converter")
        self.resize(920, 680)
        self.setStyleSheet(STYLE)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(22, 18, 22, 18)
        outer.setSpacing(12)
        header = QHBoxLayout()
        mark = QLabel()
        mark.setPixmap(QApplication.windowIcon().pixmap(42, 42))
        header.addWidget(mark)
        header.addSpacing(4)
        header.addWidget(label("Format Convert", "title"))
        header.addStretch()
        outer.addLayout(header)
        columns = QHBoxLayout()
        columns.setSpacing(12)
        outer.addLayout(columns, 3)

        self.input_card, left = card()
        columns.addWidget(self.input_card, 3)
        left.addWidget(label("Input files", "section"))
        self.drop = DropZone(self.browse)
        self.drop.dropped.connect(self.add_files)
        left.addWidget(self.drop)
        row = QHBoxLayout()
        self.count = label("0 files in queue", "muted")
        row.addWidget(self.count)
        row.addStretch()
        self.remove_btn = button("Remove", self.remove_selected)
        row.addWidget(self.remove_btn)
        left.addLayout(row)
        self.queue = QListWidget()
        self.queue.setAccessibleName("Input file queue")
        self.queue.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.queue.itemSelectionChanged.connect(self.selection_changed)
        left.addWidget(self.queue, 1)

        self.output_card, right = card()
        columns.addWidget(self.output_card, 2)
        right.addWidget(label("Conversion settings", "section"))
        right.addSpacing(3)
        right.addWidget(label("Convert To"))
        self.target = QComboBox()
        self.target.setAccessibleName("Convert To")
        self.target.setPlaceholderText("Add files to see formats")
        right.addWidget(self.target)
        right.addSpacing(5)
        right.addWidget(label("Output folder"))
        self.folder_label = label("", "muted")
        self.folder_label.setWordWrap(True)
        right.addWidget(self.folder_label)
        folders = QHBoxLayout()
        folders.addWidget(button("Choose Folder", self.choose_folder))
        self.reset_btn = button("Use Default", self.reset_folder)
        folders.addWidget(self.reset_btn)
        folders.addStretch()
        right.addLayout(folders)
        right.addStretch()
        self.start_btn = button("Convert Files", self.start)
        self.start_btn.setObjectName("primary")
        right.addWidget(self.start_btn)

        panel, activity = card()
        outer.addWidget(panel, 2)
        row = QHBoxLayout()
        row.addWidget(label("Activity", "section"))
        row.addStretch()
        self.open_btn = button("Open Output Folder", self.open_folder)
        self.open_btn.setEnabled(False)
        row.addWidget(self.open_btn)
        activity.addLayout(row)
        self.log = QPlainTextEdit()
        self.log.setAccessibleName("Conversion activity log")
        self.log.setReadOnly(True)
        self.log.setPlaceholderText("Conversion results appear here.")
        activity.addWidget(self.log, 1)
        self.status = label("Ready", "muted")
        self.status.setWordWrap(True)
        activity.addWidget(self.status)
        self.progress = QProgressBar()
        self.progress.setAccessibleName("Batch progress")
        self.progress.setTextVisible(False)
        self.progress.setValue(0)
        activity.addWidget(self.progress)
        self.refresh()

    def browse(self):
        # Qt's English widget dialogs avoid localized Windows dialog controls.
        formats = " ".join("*." + ext for ext in EXTENSIONS)
        files, _ = QFileDialog.getOpenFileNames(
            self, "Browse Files", "", f"Supported files ({formats});;All files (*)",
            options=QFileDialog.Option.DontUseNativeDialog,
        )
        self.add_files([Path(p) for p in files])

    def add_files(self, files):
        for path in files:
            if not path.is_file() or kind(path) not in TARGETS:
                self.log.appendPlainText(f"Skipped · {path.name} — Choose a supported file.")
            elif path not in self.paths:
                self.paths.append(path)
                item = QListWidgetItem(f"{path.name}   ·   {kind(path).upper()}")
                item.setToolTip(str(path))
                self.queue.addItem(item)
        self.refresh()

    def selection_changed(self):
        self.remove_btn.setEnabled(bool(self.queue.selectedItems()))

    def remove_selected(self):
        for i in sorted((self.queue.row(x) for x in self.queue.selectedItems()), reverse=True):
            self.queue.takeItem(i)
            self.paths.pop(i)
        self.refresh()

    def choose_folder(self):
        path = QFileDialog.getExistingDirectory(
            self, "Choose Output Folder", str(self.custom_folder or ""),
            QFileDialog.Option.DontUseNativeDialog | QFileDialog.Option.ShowDirsOnly,
        )
        if path:
            self.custom_folder = Path(path)
            self.refresh()

    def reset_folder(self):
        self.custom_folder = None
        self.refresh()

    def destination(self):
        if self.custom_folder:
            return self.custom_folder
        if self.paths:
            return self.paths[0].parent / "Converted_Files"
        return None

    def refresh(self):
        previous = self.target.currentText().lower()
        choices = common_targets(self.paths)
        self.target.clear()
        self.target.addItems([s.upper() for s in choices])
        if choices:
            self.target.setCurrentIndex(choices.index(previous) if previous in choices else 0)
        self.target.setEnabled(bool(choices))
        self.start_btn.setEnabled(bool(choices))
        self.count.setText(f"{len(self.paths)} {'file' if len(self.paths) == 1 else 'files'} in queue")
        self.selection_changed()
        self.reset_btn.setEnabled(self.custom_folder is not None)
        self.folder_label.setText(str(self.destination() or "Converted_Files beside the first input file"))
        empty = bool(self.paths) and not choices
        self.target.setPlaceholderText("No common format" if empty else "Add files to see formats")
        self.status.setText("These files have no common output format. Remove files to split the batch." if empty else "Ready")

    def start(self):
        if self.worker or not self.target.currentText():
            return
        self.last_folder = self.destination()
        self.successes = 0
        self.open_btn.setEnabled(False)
        self.progress.setRange(0, len(self.paths))
        self.progress.setValue(0)
        self.input_card.setEnabled(False)
        self.output_card.setEnabled(False)
        target = self.target.currentText().lower()
        self.log.appendPlainText(f"Converting to {target.upper()} in {self.last_folder}")
        self.worker = Batch(tuple(self.paths), target, self.last_folder)
        self.worker.started_file.connect(lambda name: self.status.setText(f"Converting {name}"))
        self.worker.result.connect(self.record)
        self.worker.finished.connect(self.finished)
        self.worker.start()

    def record(self, index, success, message):
        self.successes += int(success)
        self.progress.setValue(index)
        self.log.appendPlainText(message)

    def finished(self):
        self.worker.deleteLater()
        self.worker = None
        self.input_card.setEnabled(True)
        self.output_card.setEnabled(True)
        self.open_btn.setEnabled(self.last_folder.is_dir())
        self.status.setText(f"Completed · {self.successes} succeeded, {len(self.paths) - self.successes} failed")

    def open_folder(self):
        if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.last_folder))):
            self.log.appendPlainText("Failed · The output folder could not be opened.")

    def closeEvent(self, event):
        if self.worker is not None:
            self.status.setText("Please wait for the current batch to finish before closing.")
            event.ignore()
        else:
            event.accept()

