"""Desktop interface. Only the worker thread performs conversions."""
from pathlib import Path
from tempfile import TemporaryDirectory

from PyQt6.QtCore import Qt, QTimer, QStandardPaths, QUrl, pyqtSignal
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtWidgets import (
    QAbstractItemView, QCheckBox, QScrollArea, QSizePolicy, QApplication, QComboBox, QFileDialog, QFrame,
    QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QPlainTextEdit,
    QProgressBar, QPushButton, QVBoxLayout, QWidget,
)
from . import images, media
from .engine import EXTENSIONS, TARGETS, kind
from .jobs import Batch, PreviewJob
from .options import Options
from .preview import Preview

STYLE = """
QWidget { color: #18233d; }
QWidget#window { background: #f5f7fb; }
QFrame#card { background: white; border: 1px solid #d8e0ed; border-radius: 14px; }
QScrollArea, QScrollArea > QWidget > QWidget, QScrollArea > QWidget { background: white; }
QSpinBox, QDoubleSpinBox, QLineEdit { background: white; border: 1px solid #d8e0ed; border-radius: 5px; padding: 4px; }
QSlider::groove:horizontal { height: 5px; background: #d8e0ed; border-radius: 2px; }
QSlider::sub-page:horizontal { background: #315de5; border-radius: 2px; }
QSlider::handle:horizontal { background: #315de5; width: 14px; margin: -5px 0; border-radius: 7px; }
QLabel { background: transparent; }
QLabel#title { font-size: 22px; font-weight: 700; }
QLabel#section { font-size: 18px; font-weight: 650; }
QLabel#muted { color: #50607b; }
QFrame#drop { background: #f1f5ff; border: 2px dashed #8eaaf4; border-radius: 12px; }
QFrame#drop[hover="true"] { background: #dde8ff; border-color: #315de5; }
QPushButton, QComboBox { background: white; border: 1px solid #d8e0ed; border-radius: 7px; padding: 7px 12px; }
QPushButton:hover, QComboBox:hover { background: #f1f5ff; border-color: #8eaaf4; }
QPushButton#primary { background: #315de5; color: white; font-weight: 650; padding: 11px; }
QPushButton#primary:hover { background: #2549bd; }
QPushButton:disabled, QPushButton#primary:disabled, QComboBox:disabled { color: #64746b; background: #ebeff6; border-color: #d6e0d9; }
QPushButton:focus, QComboBox:focus, QListWidget:focus { border: 2px solid #315de5; }
QListWidget, QPlainTextEdit { background: #fafbfe; border: 1px solid #d8e0ed; border-radius: 7px; padding: 5px; }
QListWidget::item { padding: 4px; }
QListWidget::item:selected { background: #dde8ff; color: #1b3c9c; }
QProgressBar { background: #ebeff6; border: 0; border-radius: 3px; max-height: 6px; }
QProgressBar::chunk { background: #315de5; border-radius: 3px; }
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
    layout.setContentsMargins(14, 12, 14, 12)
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
        box.addWidget(label("Images, audio, video and documents", "muted"), alignment=Qt.AlignmentFlag.AlignCenter)
        self.setMinimumHeight(76)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.browse = browse

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.browse()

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


class Window(QWidget):
    def __init__(self):
        super().__init__()
        self.paths = []
        self.targets = {}
        self.settings = {}
        self.custom_folder = self.last_folder = self.worker = None
        self.preview_job = self.preview_folder = None
        self.clipboard_dir = TemporaryDirectory(prefix="format-paste-", ignore_cleanup_errors=True)
        self.clipboard_count = 0
        self.failed = []
        self.closing = False
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.generate_preview)
        self.setObjectName("window")
        self.setWindowTitle("Format Convert — File Format Converter")
        screen = QApplication.primaryScreen().availableGeometry()
        self.resize(min(1110, screen.width() - 32), min(800, screen.height() - 55))
        self.setStyleSheet(STYLE)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(18, 14, 18, 14)
        outer.setSpacing(12)
        header = QHBoxLayout()
        mark = QLabel()
        mark.setPixmap(QApplication.windowIcon().pixmap(36, 36))
        header.addWidget(mark)
        header.addWidget(label("Format Convert", "title"))
        header.addStretch()
        self.preview_toggle = QCheckBox("Show preview")
        self.preview_toggle.setChecked(True)
        self.preview_toggle.toggled.connect(self.toggle_preview)
        header.addWidget(self.preview_toggle)
        header.addSpacing(12)
        self.paste_btn = button("Paste Clipboard", self.paste)
        self.paste_btn.setShortcut("Ctrl+V")
        self.paste_btn.setToolTip("Paste text, an image or copied files (Ctrl+V)")
        header.addWidget(self.paste_btn)
        self.browse_btn = button("Browse Files", self.browse)
        self.browse_btn.setShortcut("Ctrl+O")
        header.addWidget(self.browse_btn)
        outer.addLayout(header)

        columns = QHBoxLayout()
        columns.setSpacing(12)
        outer.addLayout(columns, 1)
        self.input_card, left = card()
        columns.addWidget(self.input_card, 1)
        self.drop = DropZone(self.browse)
        self.drop.dropped.connect(self.add_files)
        left.addWidget(self.drop)
        row = QHBoxLayout()
        self.count = label("Files", "section")
        row.addWidget(self.count)
        row.addStretch()
        self.remove_btn = button("Remove", self.remove_selected)
        self.clear_btn = button("Clear", self.clear_queue)
        row.addWidget(self.remove_btn)
        row.addWidget(self.clear_btn)
        left.addLayout(row)
        self.queue = QListWidget()
        self.queue.setAccessibleName("Input file queue")
        self.queue.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.queue.currentRowChanged.connect(self.select_row)
        self.queue.itemSelectionChanged.connect(self.selection_changed)
        self.queue.setMinimumHeight(65)
        left.addWidget(self.queue, 1)
        self.preview = Preview()
        left.addWidget(self.preview, 3)

        self.output_card, right = card()
        self.output_card.setMinimumWidth(330)
        self.output_card.setMaximumWidth(380)
        columns.addWidget(self.output_card)
        right.addWidget(label("Conversion settings", "section"))
        self.operation = QComboBox()
        self.operation.setAccessibleName("Batch operation")
        self.operation.currentIndexChanged.connect(self.operation_changed)
        right.addWidget(self.operation)
        self.single = QWidget()
        single = QVBoxLayout(self.single)
        single.setContentsMargins(0, 0, 0, 0)
        single.addWidget(label("Convert To"))
        row = QHBoxLayout()
        self.target = QComboBox()
        self.target.setAccessibleName("Convert To")
        self.target.currentTextChanged.connect(self.change_target)
        row.addWidget(self.target, 1)
        self.apply_btn = button("Apply to All", self.apply_all)
        self.apply_btn.setToolTip("Apply this format and these settings to all compatible files")
        row.addWidget(self.apply_btn)
        single.addLayout(row)
        self.options = Options()
        self.options.changed.connect(self.changed)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setWidget(self.options)
        single.addWidget(self.scroll, 1)
        self.reset_btn = button("Reset Settings", self.reset_options)
        single.addWidget(self.reset_btn)
        right.addWidget(self.single, 1)
        self.join_help = label("Files will be combined in queue order using their original content.", "muted")
        self.join_help.setWordWrap(True)
        right.addWidget(self.join_help, 1)
        right.addWidget(label("Output folder"))
        self.folder_label = label("", "muted")
        self.folder_label.setMinimumHeight(24)
        self.folder_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        right.addWidget(self.folder_label)
        row = QHBoxLayout()
        row.addWidget(button("Choose Folder", self.choose_folder))
        self.default_btn = button("Use Default", self.reset_folder)
        row.addWidget(self.default_btn)
        right.addLayout(row)
        self.start_btn = button("Convert Files", self.start)
        self.start_btn.setObjectName("primary")
        right.addWidget(self.start_btn)

        panel, bottom = card()
        outer.addWidget(panel)
        row = QHBoxLayout()
        self.status = label("Ready", "muted")
        self.status.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        row.addWidget(self.status, 1)
        self.retry_btn = button("Retry Failed", lambda: self.start(retry=True))
        self.retry_btn.hide()
        row.addWidget(self.retry_btn)
        self.cancel_btn = button("Cancel", self.cancel)
        self.cancel_btn.hide()
        row.addWidget(self.cancel_btn)
        self.open_btn = button("Open Output Folder", self.open_folder)
        self.open_btn.setEnabled(False)
        row.addWidget(self.open_btn)
        bottom.addLayout(row)
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setValue(0)
        bottom.addWidget(self.progress)
        self.log = QPlainTextEdit()
        self.log.setAccessibleName("Conversion activity log")
        self.log.setReadOnly(True)
        self.log.setPlaceholderText("Conversion results appear here.")
        self.log.setFixedHeight(55)
        bottom.addWidget(self.log)
        self.refresh()

    def paste(self):
        data = QApplication.clipboard().mimeData()
        if data and data.hasUrls():
            self.add_files([Path(u.toLocalFile()) for u in data.urls() if u.isLocalFile()])
            return
        image = QApplication.clipboard().image()
        self.clipboard_count += 1
        path = Path(self.clipboard_dir.name) / f"Clipboard {self.clipboard_count}.png"
        if image.isNull() and data and data.hasText():
            path = path.with_suffix(".txt")
            path.write_text(data.text(), encoding="utf-8")
            self.add_files([path])
            return
        if image.isNull() or not image.save(str(path)):
            self.status.setText("Copy text, an image or files to the clipboard first.")
            return
        self.add_files([path])

    def browse(self):
        formats = " ".join("*." + ext for ext in EXTENSIONS)
        files, _ = QFileDialog.getOpenFileNames(
            self, "Browse Files", "", f"Supported files ({formats});;All files (*)",
            options=QFileDialog.Option.DontUseNativeDialog,
        )
        self.add_files([Path(p) for p in files])

    def add_files(self, files):
        if self.worker or not files:
            return
        first = len(self.paths)
        for path in files:
            path = Path(path).absolute()
            if path.is_dir():
                try:
                    self.add_files(sorted(p for p in path.iterdir() if p.is_file() and kind(p) in TARGETS))
                except OSError:
                    self.log.appendPlainText("Skipped · Unable to read folder.")
                continue
            fmt = kind(path)
            if not path.is_file() or fmt not in TARGETS:
                self.log.appendPlainText(f"Skipped · {path.name} — Choose a supported file.")
            elif path not in self.targets:
                self.paths.append(path)
                choices = TARGETS[fmt]
                preferred = ["mp3", "mp4", "png", "jpg", "pdf", "txt"]
                if fmt == "gif":
                    preferred.insert(0, "webp")
                self.targets[path] = next((v for v in preferred if v != fmt and v in choices), sorted(choices)[0])
                self.settings[path] = {}
                item = QListWidgetItem()
                item.setToolTip(str(path))
                self.queue.addItem(item)
                self.update_item(path)
        self.refresh()
        if first < len(self.paths):
            self.queue.setCurrentRow(first)

    def update_item(self, path):
        item = self.queue.item(self.paths.index(path))
        item.setText(f"{path.name}     →     {self.targets[path].upper()}")

    def selection_changed(self):
        self.remove_btn.setEnabled(bool(self.queue.selectedItems()))

    def clear_queue(self):
        self.queue.selectAll()
        self.remove_selected()

    def remove_selected(self):
        rows = sorted((self.queue.row(x) for x in self.queue.selectedItems()), reverse=True)
        self.queue.blockSignals(True)
        for index in rows:
            self.queue.takeItem(index)
            path = self.paths.pop(index)
            del self.settings[path], self.targets[path]
        self.queue.blockSignals(False)
        self.queue.setCurrentRow(0 if self.paths else -1)
        self.refresh()

    def choose_folder(self):
        path = QFileDialog.getExistingDirectory(
            self, "Choose Output Folder", str(self.custom_folder or ""),
            QFileDialog.Option.DontUseNativeDialog | QFileDialog.Option.ShowDirsOnly,
        )
        if path:
            self.custom_folder = Path(path)
            self.update_folder()

    def reset_folder(self):
        self.custom_folder = None
        self.update_folder()

    def destination(self):
        if self.custom_folder:
            return self.custom_folder
        if self.paths:
            parent = self.paths[0].parent
            if parent == Path(self.clipboard_dir.name):
                parent = Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.PicturesLocation))
            return parent / "Converted_Files"

    def update_folder(self):
        self.default_btn.setEnabled(self.custom_folder is not None)
        folder = str(self.destination() or "Converted_Files beside the first input file")
        self.folder_label.setText(self.folder_label.fontMetrics().elidedText(
            folder, Qt.TextElideMode.ElideMiddle, 268))
        self.folder_label.setToolTip(folder)

    def current(self):
        index = self.queue.currentRow()
        return self.paths[index] if 0 <= index < len(self.paths) else None

    def refresh(self):
        self.count.setText(f"Files ({len(self.paths)})")
        self.selection_changed()
        self.clear_btn.setEnabled(bool(self.paths))
        self.start_btn.setEnabled(bool(self.paths))
        self.update_folder()
        self.failed.clear()
        self.retry_btn.hide()
        self.operation.blockSignals(True)
        self.operation.clear()
        self.operation.addItem("Convert individually", "")
        if len(self.paths) > 1:
            types = {kind(p) for p in self.paths}
            if types <= images.TARGETS.keys():
                for title, mode in [("Combine into one PDF", "pdf"), ("Create animated GIF", "gif"),
                                    ("Stitch horizontally", "horizontal"), ("Stitch vertically", "vertical")]:
                    self.operation.addItem(title, mode)
            if types <= media.VIDEO:
                self.operation.addItem("Join videos into MP4", "mp4")
            if types <= (media.VIDEO | media.AUDIO):
                self.operation.addItem("Join audio into MP3", "mp3")
        self.operation.blockSignals(False)
        self.operation.setVisible(self.operation.count() > 1)
        self.operation_changed()

    def operation_changed(self):
        combined = bool(self.operation.currentData())
        self.single.setVisible(not combined)
        self.join_help.setVisible(combined)
        self.start_btn.setText("Combine Files" if combined else "Convert Files")
        self.select_row()

    def select_row(self):
        path = self.current()
        self.single.setEnabled(bool(path))
        self.reset_btn.setVisible(bool(path))
        self.target.blockSignals(True)
        self.target.clear()
        self.target.setPlaceholderText("Add files to see formats")
        if path:
            self.target.addItems(sorted(v.upper() for v in TARGETS[kind(path)]))
            self.target.setCurrentText(self.targets[path].upper())
        self.target.blockSignals(False)
        self.options.load(kind(path) if path else "", self.targets.get(path, ""), self.settings.get(path, {}))
        self.scroll.verticalScrollBar().setValue(0)
        self.reset_btn.setVisible(bool(self.options.active))
        self.apply_btn.setEnabled(len(self.paths) > 1)
        self.schedule_preview()

    def change_target(self, text):
        path = self.current()
        if path and text:
            self.targets[path] = text.lower()
            self.update_item(path)
            self.select_row()

    def changed(self):
        path = self.current()
        if path:
            cutout = self.options.values().get("remove_bg") and not self.settings[path].get("remove_bg")
            if cutout and self.targets[path] in {"jpg", "bmp", "pdf"}:
                self.settings[path].update(self.options.values())
                self.target.setCurrentText("PNG")
                return
            self.settings[path].update(self.options.values())
            self.schedule_preview()

    def reset_options(self):
        self.settings[self.current()] = {}
        self.select_row()

    def apply_all(self):
        target = self.target.currentText().lower()
        count = 0
        for path in self.paths:
            if target in TARGETS[kind(path)]:
                self.targets[path] = target
                self.settings[path] = self.options.values()
                self.update_item(path)
                count += 1
        self.status.setText(f"Applied settings to {count} of {len(self.paths)} files.")
        self.select_row()

    def toggle_preview(self, visible):
        self.preview.setVisible(visible)
        self.schedule_preview()

    def discard_preview(self):
        self.timer.stop()
        if self.preview_job:
            self.preview_job.obsolete = True
            self.preview_job.requestInterruption()
        self.preview.release()
        if self.preview_folder:
            self.preview_folder.cleanup()
            self.preview_folder = None

    def schedule_preview(self):
        self.discard_preview()
        path = self.current()
        if self.worker or not self.preview_toggle.isChecked():
            return
        if not path:
            self.preview.clear("Select a file to compare the original and converted versions.")
        elif self.operation.currentData():
            self.preview.clear("Switch to individual conversion to preview a file.")
        elif kind(path) not in images.TARGETS and kind(path) not in media.TARGETS:
            self.preview.clear("Preview is available for images, audio and video.")
        elif self.targets[path] == "pdf":
            self.preview.clear("PDF preview is unavailable.")
        else:
            self.preview.clear("Preparing preview…")
            self.timer.start(380)

    def generate_preview(self):
        if self.preview_job:
            self.timer.start(125)
            return
        path = self.current()
        if not path or self.worker or self.closing:
            return
        self.preview_job = PreviewJob(path, self.targets[path], self.options.values())
        self.preview_job.finished.connect(self.preview_ready)
        self.preview_job.start()

    def preview_ready(self):
        job = self.preview_job
        self.preview_job = None
        if not job.obsolete and not self.closing:
            if job.error:
                self.preview.clear(job.error)
            else:
                self.preview_folder = job.folder
                self.preview.show_pair(job.source, job.output, job.sample, job.settings.get("start", 0), job.waves)
        if job.folder is not self.preview_folder and job.folder:
            job.folder.cleanup()
        job.deleteLater()
        if self.closing:
            self.close()

    def start(self, checked=False, retry=False):
        if self.worker or not self.current():
            return
        self.discard_preview()
        self.preview.clear("Converting files…")
        self.last_folder = self.destination()
        jobs = []
        for path in self.paths:
            if retry and path not in self.failed:
                continue
            target = self.targets[path]
            self.options.load(kind(path), target, self.settings[path])
            jobs.append((path, target, self.options.values()))
        self.options.load(kind(self.current()), self.targets[self.current()], self.settings[self.current()])
        self.open_btn.setEnabled(False)
        self.retry_btn.hide()
        self.cancel_btn.show()
        self.cancel_btn.setEnabled(True)
        mode = self.operation.currentData()
        self.progress.setRange(0, 1 if mode else len(jobs))
        self.progress.setValue(0)
        for widget in (self.input_card, self.output_card, self.browse_btn, self.paste_btn):
            widget.setEnabled(False)
        self.worker = Batch(jobs, self.last_folder, mode)
        self.worker.started_file.connect(self.status.setText)
        self.worker.result.connect(self.record)
        self.worker.finished.connect(self.finished)
        self.worker.start()

    def cancel(self):
        if self.worker:
            self.worker.requestInterruption()
            self.cancel_btn.setEnabled(False)
            self.status.setText("Cancelling…")

    def record(self, index, success, message):
        self.progress.setValue(index)
        self.log.appendPlainText(message)

    def finished(self):
        job = self.worker
        self.worker = None
        self.failed = job.failed
        self.retry_btn.setVisible(bool(self.failed) and not job.mode)
        self.cancel_btn.hide()
        for widget in (self.input_card, self.output_card, self.browse_btn, self.paste_btn):
            widget.setEnabled(True)
        self.open_btn.setEnabled(self.last_folder.is_dir())
        status = "Cancelled" if job.cancelled else "Completed"
        self.status.setText(f"{status} · {len(job.outputs)} succeeded, {len(job.failed)} failed")
        job.deleteLater()
        self.schedule_preview()

    def open_folder(self):
        if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.last_folder))):
            self.log.appendPlainText("Failed · The output folder could not be opened.")

    def closeEvent(self, event):
        if self.worker:
            self.status.setText("Cancel the batch or wait for it to finish before closing.")
            event.ignore()
            return
        self.closing = True
        self.discard_preview()
        if self.preview_job:
            event.ignore()
            return
        self.clipboard_dir.cleanup()
        event.accept()

