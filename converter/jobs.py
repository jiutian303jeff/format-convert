"""Background jobs own their input snapshots. Qt signals marshal results to the UI."""
from pathlib import Path
from tempfile import TemporaryDirectory

from PyQt6.QtCore import QThread, pyqtSignal

from . import images, media
from .engine import _publish, convert, kind, media_route
from .options import prepare


def describe(error):
    if isinstance(error, PermissionError):
        return "Access denied. Check the output folder and close any files in use."
    if isinstance(error, FileNotFoundError):
        return "The file or folder is unavailable."
    if isinstance(error, UnicodeError):
        return "Save the text as UTF-8 or UTF-16 and try again."
    if isinstance(error, ValueError):
        detail = str(error)
        if detail.startswith(("Image conversion failed", "Cannot open image", "unknown color specifier")):
            return "Check the image format and settings."
        return detail
    return "Check the file format, password protection and available disk space."


class PreviewJob(QThread):
    def __init__(self, source, target, settings):
        super().__init__()
        self.source, self.target, self.settings = source, target, settings
        self.folder = None
        self.error = ""
        self.obsolete = False
        self.waves = {}
        self.sample = media_route(kind(source), target)

    def run(self):
        try:
            self.folder = TemporaryDirectory(prefix="format-preview-", ignore_cleanup_errors=True)
            settings = prepare(self.settings)
            settings.update(preview=True, cancelled=self.isInterruptionRequested)
            self.output, = convert(self.source, self.target, self.folder.name, settings)
            for index, path in enumerate((self.source, self.output)):
                if kind(path) in media.AUDIO:
                    wave = Path(self.folder.name) / f"wave-{index}.png"
                    start = settings.get("start", 0) if index == 0 else 0
                    try:
                        media.waveform(path, wave, start, self.isInterruptionRequested)
                    except (ValueError, OSError):
                        continue  # Playback can still work without a waveform.
                    self.waves[index] = wave
        except Exception as error:
            self.error = describe(error)


class Batch(QThread):
    started_file = pyqtSignal(str)
    result = pyqtSignal(int, bool, str)

    def __init__(self, jobs, destination, mode=""):
        super().__init__()
        self.jobs = jobs
        self.mode = mode
        self.cancelled = False
        self.destination = Path(destination)
        self.outputs = {}
        self.failed = []

    def combine(self):
        paths = [path for path, _, _ in self.jobs]
        suffix = "png" if self.mode in {"horizontal", "vertical"} else self.mode
        self.started_file.emit(f"Combining {len(paths)} files…")
        self.destination.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=self.destination) as folder:
            output = Path(folder) / f"{paths[0].stem}-combined.{suffix}"
            if self.mode in {"mp3", "mp4"}:
                media.merge(paths, output, self.isInterruptionRequested)
            else:
                images.combine(paths, output, self.mode, self.isInterruptionRequested)
            if self.isInterruptionRequested():
                return
            result = _publish(output, self.destination)
            self.outputs[paths[0]] = [result]
            self.result.emit(1, True, f"Success · Combined {len(paths)} files → {result.name}")

    def run(self):
        try:
            if self.mode:
                self.combine()
            else:
                self.individual()
        except Exception as error:
            if not self.isInterruptionRequested():
                self.failed.append(self.jobs[0][0])
                self.result.emit(1, False, f"Failed · {describe(error)}")
        finally:
            self.cancelled = self.isInterruptionRequested()

    def individual(self):
        for index, (path, target, values) in enumerate(self.jobs, 1):
            if self.isInterruptionRequested():
                break
            self.started_file.emit(f"Converting {index} of {len(self.jobs)} · {path.name}")
            try:
                options = prepare(values)
                options["cancelled"] = self.isInterruptionRequested
                outputs = convert(path, target, self.destination, options)
                self.outputs[path] = outputs
                detail = outputs[0].name
                if len(outputs) > 1:
                    detail += f" through {outputs[-1].name} ({len(outputs)} pages)"
                self.result.emit(index, True, f"Success · {path.name} → {detail}")
            except Exception as error:
                if self.isInterruptionRequested():
                    break
                self.failed.append(path)
                self.result.emit(index, False, f"Failed · {path.name} — {describe(error)}")
