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
            self.assertNotEqual(ui.targets[c], "webp")
            ui.apply_btn.click()
            self.assertEqual(ui.targets[c], "webp")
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

    def test_preview_uses_current_settings_and_keeps_other_targets(self):
        from PyQt6.QtTest import QTest
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work)
            source = folder / "photo.jpg"
            Image.new("RGB", (120, 50), "red").save(source)
            note = folder / "memo.txt"
            note.write_text("Example", encoding="utf-8")
            ui = Window()
            ui.add_files([source, note])
            ui.target.setCurrentText("WEBP")
            ui.options.fields["width"].setValue(60)
            ui.options.fields["width"].setValue(48)
            for _ in range(100):
                QTest.qWait(40)
                if ui.preview_folder:
                    break
            self.assertIsNotNone(ui.preview_folder)
            temp = Path(ui.preview_folder.name)
            with Image.open(next(temp.glob("*.webp"))) as preview:
                self.assertEqual(preview.size, (48, 20))
            self.assertFalse((folder / "Converted_Files").exists())
            ui.queue.setCurrentRow(1)
            self.assertFalse(temp.exists())
            self.assertEqual(ui.target.currentText(), "PDF")
            ui.queue.setCurrentRow(0)
            self.assertEqual(ui.options.fields["width"].value(), 48)
            ui.close()

