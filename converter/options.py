"""Per-file settings shared by the preview and final encoder."""
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QCheckBox, QComboBox, QHBoxLayout, QSlider, QDoubleSpinBox, QFormLayout, QLineEdit, QSpinBox, QWidget,
)
from . import images, media
from .engine import media_route


class Options(QWidget):
    changed = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.form = QFormLayout(self)
        self.form.setContentsMargins(1, 4, 6, 4)
        self.form.setVerticalSpacing(10)
        self.form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        self.fields = {}
        self.defaults = {}
        self.active = set()
        self.loading = True
        self.number("quality", "Quality", 1, 100, 90, " %")
        self.check("remove_bg", "Remove background")
        self.number("limit", "Max size", 0, 100000, 0, " MB", True)
        self.number("bitrate", "Audio bitrate", 32, 320, 192, " kbps")
        self.number("width", "Width", 0, 16384, 0, " px")
        self.number("height", "Height", 0, 16384, 0, " px")
        self.number("fps", "Frame rate", 0, 120, 0, " fps")
        self.number("start", "Start at", 0, 864000, 0, " s", True)
        self.number("duration", "Duration", 0, 864000, 0, " s", True)
        self.number("speed", "Speed", 0.5, 2, 1, "×", True)
        self.number("volume", "Volume", 0, 300, 100, " %")
        self.choice("channels", "Channels", ["Automatic", "Mono", "Stereo"])
        self.choice("sample_rate", "Sample rate", ["Automatic", "22050", "44100", "48000"])
        self.check("normalize", "Normalize audio")
        self.check("mute", "Remove audio")
        rotation = QComboBox()
        rotation.addItems(["0°", "90°", "180°", "270°"])
        self.add("rotate", "Rotate", rotation, 0, rotation.currentIndexChanged)
        self.check("flip", "Flip horizontally")
        self.check("grayscale", "Grayscale")
        for key, caption, example in [
            ("background", "Background", "#FFFFFF or blank"),
            ("crop", "Crop box", "x1,y1,x2,y2"),
            ("watermark", "Watermark", "Optional text"),
        ]:
            field = QLineEdit()
            field.setPlaceholderText(example)
            self.add(key, caption, field, "", field.textChanged)
        for key in ("brightness", "contrast", "saturation"):
            self.number(key, key.title(), 0, 200, 100, " %")
        self.number("dpi", "Print DPI", 1, 2400, 96)
        self.loading = False

    def add(self, key, caption, field, default, signal):
        self.fields[key] = field
        self.defaults[key] = default
        field.setAccessibleName(caption or field.text())
        signal.connect(self.edited)
        if key == "quality":
            line = QHBoxLayout()
            slider = QSlider(Qt.Orientation.Horizontal)
            slider.setAccessibleName("Quality")
            slider.setRange(1, 100)
            slider.setValue(default)
            slider.valueChanged.connect(field.setValue)
            field.valueChanged.connect(slider.setValue)
            line.addWidget(slider, 1)
            line.addWidget(field)
            self.quality_row = QWidget()
            line.setContentsMargins(0, 0, 0, 0)
            self.quality_row.setLayout(line)
            self.form.addRow(caption, self.quality_row)
        elif caption:
            self.form.addRow(caption, field)
        else:
            self.form.addRow(field)

    def number(self, key, title, low, high, default, suffix="", decimal=False):
        field = QDoubleSpinBox() if decimal else QSpinBox()
        field.setRange(low, high)
        field.setValue(default)
        field.setSuffix(suffix)
        field.setKeyboardTracking(False)
        if decimal:
            field.setSingleStep(0.1)
        if key in {"width", "height", "duration", "limit", "fps"}:
            field.setSpecialValueText("Automatic" if key != "limit" else "No limit")
        self.add(key, title, field, default, field.valueChanged)

    def choice(self, key, title, values):
        field = QComboBox()
        field.addItems(values)
        self.add(key, title, field, 0, field.currentIndexChanged)

    def check(self, key, title):
        field = QCheckBox(title)
        self.add(key, "", field, False, field.toggled)

    def edited(self):
        if not self.loading:
            self.changed.emit()

    def load(self, source_type, target, settings):
        self.loading = True
        active = set()
        if media_route(source_type, target):
            active.update(("start", "duration", "speed"))
            if target != "png":
                active.add("limit")
            if target not in {"png", "gif"}:
                active.update(("volume", "normalize", "channels"))
                if target in {"wav", "mp3", "aiff", "flac", "aac", "m4a"}:
                    active.add("sample_rate")
                if target not in {"wav", "flac", "aiff"}:
                    active.add("bitrate")
            if target in media.VIDEO or target == "png":
                active.update(("rotate", "height"))
                if target != "png":
                    active.update(("quality", "fps"))
                if target not in {"gif", "png"}:
                    active.add("mute")
        elif source_type in images.TARGETS:
            active.update(("width", "height", "rotate", "flip", "grayscale", "remove_bg",
                           "background", "brightness", "contrast", "saturation", "dpi",
                           "crop", "watermark"))
            active.add("limit")
            if target in {"jpg", "avif", "webp", "heic", "heif"}:
                active.add("quality")
        self.active = active
        for key, field in self.fields.items():
            self.form.setRowVisible(self.quality_row if key == "quality" else field, key in active)
            value = settings.get(key, self.defaults[key])
            if isinstance(field, QCheckBox):
                field.setChecked(value)
            elif isinstance(field, QLineEdit):
                field.setText(value)
            elif isinstance(field, QComboBox):
                field.setCurrentIndex(value // 90 if key == "rotate" else value)
            else:
                field.setValue(value)
        self.loading = False

    def values(self):
        values = {}
        for key in self.active:
            field = self.fields[key]
            if isinstance(field, QCheckBox):
                values[key] = field.isChecked()
            elif isinstance(field, QLineEdit):
                values[key] = field.text().strip()
            elif isinstance(field, QComboBox):
                values[key] = field.currentIndex() * (90 if key == "rotate" else 1)
            else:
                values[key] = field.value()
        return values


def prepare(values):
    settings = values.copy()
    settings["target_bytes"] = int(settings.pop("limit", 0) * 1_000_000)
    if "sample_rate" in settings:
        settings["sample_rate"] = (0, 22050, 44100, 48000)[settings["sample_rate"]]
    if settings.get("crop"):
        parts = settings["crop"].split(",")
        if len(parts) != 4 or not all(part.strip().isdigit() for part in parts):
            raise ValueError("Enter four crop coordinates in pixels, e.g. 0,0,800,600.")
        settings["crop"] = tuple(int(part) for part in parts)
    else:
        settings.pop("crop", None)
    return settings
