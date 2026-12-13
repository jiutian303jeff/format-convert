"""Local image comparison and media playback for already generated previews."""
from pathlib import Path

from PyQt6 import sip
from PyQt6.QtCore import QPointF, QRectF, Qt, QUrl
from PyQt6.QtGui import QBrush, QColor, QImage, QMovie, QPainter, QPixmap
from PyQt6.QtWidgets import (
    QComboBox, QDialog, QHBoxLayout, QLabel, QPushButton, QSizePolicy,
    QSlider, QStackedWidget, QVBoxLayout, QWidget,
)


def _size(n):
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024:
            return f"{n} B" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} TB"


def _clock(ms):
    minutes, seconds = divmod(ms // 1000, 60)
    return f"{minutes}:{seconds:02}"


def _label():
    label = QLabel()
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setAlignment(Qt.AlignmentFlag.AlignCenter)
    label.setWordWrap(True)
    label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
    return label


def _read(path):
    from .images import open_image

    with open_image(path) as image:
        dimensions = f"{image.width} × {image.height}"
        image.thumbnail((4096, 4096))
        frame = QImage(image.tobytes(), image.width, image.height,
                       QImage.Format.Format_RGBA8888).copy()
    return frame, dimensions


class Comparison(QWidget):
    MODES = ("Side by side", "Slider", "Original", "Converted")

    def __init__(self):
        super().__init__()
        self.frames = []
        self.mode = 0
        self.drag = None
        self.reset()
        tile = QPixmap(20, 20)
        tile.fill(QColor("#ffffff"))
        with QPainter(tile) as p:
            for k in (0, 10):
                p.fillRect(k, k, 10, 10, QColor("#e3e8f1"))
        self.pattern = QBrush(tile)
        self.setToolTip("Scroll to zoom · Drag to pan · Double-click to fit")
        self.setMouseTracking(True)

    def reset(self):
        self.zoom = 1
        self.offset = QPointF()
        self.split = 0.5
        self.drag = None
        self.update()

    def select(self, index):
        self.mode = index
        self.reset()

    def paintEvent(self, event):
        if not self.frames:
            return
        w, h = self.width(), self.height()
        with QPainter(self) as p:
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            p.fillRect(self.rect(), QColor("#f5f7fb"))
            divider = round(w * self.split) if self.mode == 1 else w // 2
            for i, frame in enumerate(self.frames):
                if self.mode >= 2 and i != self.mode - 2:
                    continue
                p.save()
                left, right = (0, divider) if i == 0 else (divider, w)
                if self.mode < 2:
                    p.setClipRect(left, 0, right - left, h)
                area = QRectF(left, 0, right - left, h) if self.mode == 0 else QRectF(self.rect())
                scale = min(area.width() / frame.width(), h / frame.height()) * self.zoom
                rect = QRectF(0, 0, frame.width() * scale, frame.height() * scale)
                rect.moveCenter(area.center() + self.offset)
                p.fillRect(rect, self.pattern)
                p.drawImage(rect, frame)
                p.restore()
            if self.mode == 0:
                p.fillRect(divider - 2, 0, 4, h, QColor("white"))
            elif self.mode == 1:
                p.setRenderHint(QPainter.RenderHint.Antialiasing)
                blue = QColor("#315de5")
                p.fillRect(divider - 1, 0, 2, h, blue)
                p.setPen(QColor("white"))
                p.setBrush(blue)
                p.drawEllipse(QPointF(divider, h / 2), 13, 13)
                p.drawText(divider - 13, h // 2 - 13, 26, 26, Qt.AlignmentFlag.AlignCenter, "↔")

    def magnify(self, factor, point=None):
        old = self.zoom
        self.zoom = max(1, min(32, old * factor))
        if self.zoom == 1:
            self.offset = QPointF()
        elif point is not None:
            center = QRectF(self.rect()).center()
            if self.mode == 0:
                center.setX(self.width() * (0.25 if point.x() < center.x() else 0.75))
            self.offset += (point - center - self.offset) * (1 - self.zoom / old)
        else:
            self.offset *= self.zoom / old
        self.update()

    def wheelEvent(self, event):
        self.magnify(1.25 ** (event.angleDelta().y() / 120), event.position())

    def mouseDoubleClickEvent(self, event):
        self.reset()

    def _on_divider(self, point):
        return self.mode == 1 and abs(point.x() - self.width() * self.split) <= 15

    def mousePressEvent(self, event):
        self.drag = event.position()
        self.sliding = self._on_divider(self.drag)

    def mouseMoveEvent(self, event):
        point = event.position()
        if self.drag is None:
            self.setCursor(Qt.CursorShape.SplitHCursor if self._on_divider(point)
                           else Qt.CursorShape.OpenHandCursor)
            return
        if self.sliding:
            self.split = min(1, max(0, point.x() / max(1, self.width())))
        elif self.zoom > 1:
            self.offset += point - self.drag
        self.drag = point
        self.update()

    def mouseReleaseEvent(self, event):
        self.drag = None


class Preview(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.player = self.video = self.dialog = None
        self.movies = []
        self.box = QVBoxLayout(self)
        self.box.setContentsMargins(0, 0, 0, 0)
        self.panel = QWidget()
        self.panel.setObjectName("previewPanel")
        self.box.addWidget(self.panel)
        self.panel.setStyleSheet("""
            QWidget#previewPanel { background: white; font-family: 'Segoe UI'; }
            QLabel { color: #47566e; font-size: 12px; }
            QLabel#emptyPreview { background: #f5f7fb; border-radius: 8px; padding: 8px; }
            QPushButton, QComboBox { padding: 4px 8px; min-height: 18px; }
            QSlider::groove:horizontal { height: 4px; background: #dce3f4; }
            QSlider::sub-page:horizontal { background: #315de5; }
            QSlider::handle:horizontal { width: 12px; margin: -4px 0;
                                         background: #315de5; border-radius: 6px; }
        """)
        layout = QVBoxLayout(self.panel)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        self.tools = QWidget()
        row = QHBoxLayout(self.tools)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(5)
        self.mode = QComboBox()
        self.mode.setAccessibleName("Preview mode")
        row.addWidget(self.mode)
        row.addStretch()
        self.motion = QPushButton("Pause")
        self.motion.clicked.connect(self._pause_animation)
        row.addWidget(self.motion)
        self.canvas = Comparison()
        self.zoom_buttons = []
        for name, action in (("−", lambda: self.canvas.magnify(0.8)),
                             ("Fit", self.canvas.reset),
                             ("+", lambda: self.canvas.magnify(1.25))):
            button = QPushButton(name)
            button.setToolTip({"−": "Zoom out", "Fit": "Fit to panel", "+": "Zoom in"}[name])
            button.setAccessibleName(button.toolTip())
            button.clicked.connect(action)
            self.zoom_buttons.append(button)
            row.addWidget(button)
        self.expand = QPushButton("Expand")
        self.expand.clicked.connect(self._expand)
        row.addWidget(self.expand)
        layout.addWidget(self.tools)
        self.stack = QStackedWidget()
        self.stack.setMinimumHeight(64)
        self.stack.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        self.message = _label()
        self.message.setObjectName("emptyPreview")
        self.stack.addWidget(self.message)
        self.stack.addWidget(self.canvas)
        layout.addWidget(self.stack, 1)
        self.transport = QWidget()
        row = QHBoxLayout(self.transport)
        row.setContentsMargins(0, 0, 0, 0)
        self.play = QPushButton("Play")
        self.play.clicked.connect(self._toggle)
        self.seek = QSlider(Qt.Orientation.Horizontal)
        self.seek.setAccessibleName("Playback position")
        self.seek.actionTriggered.connect(lambda _: self.player.setPosition(self.seek.sliderPosition()))
        self.time = QLabel()
        row.addWidget(self.play)
        row.addWidget(self.seek, 1)
        row.addWidget(self.time)
        layout.addWidget(self.transport)
        self.summary = _label()
        layout.addWidget(self.summary)
        self.mode.currentIndexChanged.connect(self._switch)
        self.clear()

    def _expand(self):
        if self.dialog:
            self.dialog.close()
            return
        self.dialog = QDialog(self)
        self.dialog.setWindowTitle("Compare files")
        self.dialog.resize(960, 640)
        QVBoxLayout(self.dialog).addWidget(self.panel)
        self.expand.setText("Restore")
        self.dialog.finished.connect(self._restore)
        self.dialog.open()

    def _restore(self):
        self.box.addWidget(self.panel)
        self.panel.show()
        self.expand.setText("Expand")
        self.dialog.deleteLater()
        self.dialog = None

    def release(self):
        if self.dialog:
            self.dialog.close()
        for movie in self.movies:
            movie.stop()
            sip.delete(movie)
        self.movies.clear()
        self.motion.hide()
        if self.player is not None:
            self.player.stop()
            self.player.setSource(QUrl())
            self.player.setVideoOutput(None)
            # Destroy the backend now so Windows can remove the temporary file.
            sip.delete(self.player)
            self.player = None
        self.canvas.frames = []
        self.stack.setCurrentWidget(self.message)
        self.tools.hide()
        self.transport.hide()
        self.summary.hide()
        self.message.clear()

    def clear(self, message="Select a file to preview"):
        self.release()
        self.message.setText(message)

    def show_pair(self, source: Path, output: Path, sample: bool = False, start=0, waves=None):
        from .engine import kind, media_route
        from .images import TARGETS

        self.release()
        self.paths = (Path(source), Path(output))
        self.waves = waves or {}
        self.sample = sample
        self.start_ms = round(start * 1000)
        kinds = [kind(path) for path in self.paths]
        media = media_route(*kinds)
        try:
            before, after = [path.stat().st_size for path in self.paths]
            notes = [f"{name}  {path.suffix[1:].upper()} · {_size(n)}" for name, path, n in
                     zip(("Original", "Converted"), self.paths, (before, after))]
            if sample:
                notes.append("Short sample · up to 5 s" if media else "Sample")
            elif before:
                delta = (1 - after / before) * 100
                notes.append(f"{abs(delta):.1f}% {'smaller' if delta > 0 else 'larger'}"
                             if delta else "Same size")
            if media:
                self._make_player()
                if kinds[1] == "png":
                    frame, dimensions = _read(self.paths[1])
                    self.canvas.frames = [frame]
                    notes[1] += " · " + dimensions
                modes = ("Original", "Converted")
            elif all(k in TARGETS for k in kinds):
                pairs = [_read(path) for path in self.paths]
                self.canvas.frames = [frame for frame, _ in pairs]
                for i, (_, dimensions) in enumerate(pairs):
                    notes[i] += " · " + dimensions
                    if kinds[i] in {"gif", "webp"}:
                        self._animate(i)
                self.stack.setCurrentWidget(self.canvas)
                modes = Comparison.MODES
            else:
                self.message.setText("Preview is unavailable for this file type.")
                modes = ()
            self.summary.setText("   |   ".join(notes))
            self.summary.show()
            if modes:
                for button in self.zoom_buttons:
                    button.setVisible(not media)
                self.mode.blockSignals(True)
                self.mode.clear()
                self.mode.addItems(modes)
                self.mode.setCurrentIndex(int(media))
                self.mode.blockSignals(False)
                self.tools.show()
                self._switch(self.mode.currentIndex())
        except Exception:
            self.clear("Couldn’t display this preview. Check that both files are available.")

    def _animate(self, index):
        movie = QMovie(str(self.paths[index]), parent=self)
        if not movie.isValid() or movie.frameCount() == 1:
            sip.delete(movie)
            return

        def refresh():
            frame = movie.currentImage()
            if not frame.isNull():
                self.canvas.frames[index] = frame
                self.canvas.update()

        self.movies.append(movie)
        movie.frameChanged.connect(refresh)
        self.motion.setText("Pause")
        self.motion.show()
        movie.start()

    def _pause_animation(self):
        paused = self.motion.text() == "Pause"
        self.motion.setText("Play" if paused else "Pause")
        for movie in self.movies:
            if not paused and movie.state() == QMovie.MovieState.NotRunning:
                movie.start()
            else:
                movie.setPaused(paused)

    def _make_player(self):
        from PyQt6.QtMultimedia import QAudioOutput, QMediaPlayer
        from PyQt6.QtMultimediaWidgets import QVideoWidget

        if self.video is None:
            self.video = QVideoWidget()
            self.stack.addWidget(self.video)
        self.player = QMediaPlayer(self)
        self.audio = QAudioOutput(self.player)
        self.player.setAudioOutput(self.audio)
        self.player.setVideoOutput(self.video)
        self.player.durationChanged.connect(self._duration)
        self.player.positionChanged.connect(self._position)
        self.player.playbackStateChanged.connect(self._state)
        self.player.errorOccurred.connect(self._error)
        self.transport.show()

    def _switch(self, index):
        if self.player is None:
            self.canvas.select(index)
            return
        from .media import AUDIO

        self.player.stop()
        self.offset = self.start_ms if index == 0 else 0
        self._duration(0)
        self.play.setEnabled(True)
        path = self.paths[index]
        self.transport.setVisible(path.suffix.lower() != ".png")
        if path.suffix.lower() == ".png":
            self.player.setSource(QUrl())
            self.canvas.select(2)
            self.stack.setCurrentWidget(self.canvas)
            return
        if path.suffix.lower()[1:] in AUDIO:
            self.stack.setCurrentWidget(self.message)
            if index in self.waves:
                pixmap = QPixmap(str(self.waves[index]))
                self.message.setPixmap(pixmap.scaled(
                    self.stack.size(), Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation))
            else:
                self.message.setText(f"{self.mode.currentText()} audio · {path.suffix[1:].upper()}")
        else:
            self.stack.setCurrentWidget(self.video)
        self.player.setSource(QUrl.fromLocalFile(str(path.absolute())))

    def _duration(self, duration):
        duration = max(0, duration - self.offset)
        self.seek.setRange(0, min(duration, 5000) if self.sample else duration)
        self.seek.setSingleStep(250)
        self.seek.setPageStep(1000)
        self._position(0)

    def _position(self, position):
        position = max(0, position - self.offset)
        if self.sample and position >= 5000 and self.player.isPlaying():
            self.player.stop()
            return
        if not self.seek.isSliderDown():
            self.seek.setValue(position)
        self.time.setText(f"{_clock(position)} / {_clock(self.seek.maximum())}")

    def _state(self, state):
        self.play.setText("Pause" if self.player.isPlaying() else "Play")

    def _toggle(self):
        if self.player.isPlaying():
            self.player.pause()
        else:
            if self.player.position() < self.offset:
                self.player.setPosition(self.offset)
            self.player.play()

    def _error(self, *args):
        self.play.setEnabled(False)
        self.stack.setCurrentWidget(self.message)
        self.message.setText("This format can’t be played by the local preview player.")
