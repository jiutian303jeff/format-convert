"""Drive a real batch through Qt, including a corrupt file between valid inputs."""
import tempfile
import unittest
from pathlib import Path

from PIL import Image
from PyQt6.QtCore import QEventLoop, QTimer, Qt
from PyQt6.QtWidgets import QApplication
from converter.ui import Window

APP = QApplication.instance() or QApplication([])


class InterfaceTests(unittest.TestCase):
    def test_batch_progress_recovery_and_folder(self):
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work)
            a, b, c = [folder / name for name in ("a.png", "b.png", "c.png")]
            for source in (a, c):
                Image.new("RGB", (8, 8), "red").save(source)
            b.write_bytes(b"invalid")
            ui = Window()
            ui.drop.dropped.emit([a, b, a, c])
            self.assertEqual(ui.queue.count(), 3)
            ui.target.setCurrentText("WEBP")
            ui.start_btn.click()
            loop = QEventLoop()
            ui.worker.finished.connect(loop.quit, type=Qt.ConnectionType.QueuedConnection)
            QTimer.singleShot(12000, loop.quit)
            loop.exec()
            APP.processEvents()
            self.assertIsNone(ui.worker)
            self.assertEqual(ui.progress.value(), 3)
            self.assertIn("2 succeeded, 1 failed", ui.status.text())
            self.assertTrue(ui.open_btn.isEnabled())
            self.assertTrue((folder / "Converted_Files" / "c.webp").is_file())
            self.assertIn("Failed · b.png", ui.log.toPlainText())
            ui.close()

