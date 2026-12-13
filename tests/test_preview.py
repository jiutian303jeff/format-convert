"""Exercise compact layout, rendered pixels and immediate file release."""
import tempfile
import unittest
import wave
from pathlib import Path

from PIL import Image
from PyQt6.QtCore import Qt, QPoint
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from converter.preview import Preview

APP = QApplication.instance() or QApplication([])


class PreviewTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.folder = Path(work.name)
        self.preview = Preview()
        self.addCleanup(self.preview.close)
        self.addCleanup(self.preview.release)
        self.preview.resize(580, 260)
        self.preview.show()

    def test_image_modes(self):
        a, b = self.folder / "a.png", self.folder / "b.png"
        Image.new("RGB", (64, 64), "red").save(a)
        Image.new("RGB", (64, 64), "blue").save(b)
        p = self.preview
        p.show_pair(a, b)
        APP.processEvents()
        self.assertTrue(p.canvas.isVisible(), p.message.text())
        self.assertLessEqual(p.width(), 580)
        self.assertLessEqual(p.height(), 260)
        self.assertIn("64 × 64", p.summary.text())
        img = p.canvas.grab().toImage()
        self.assertEqual(img.pixelColor(img.width() // 4, img.height() // 2).name(), "#ff0000")
        self.assertEqual(img.pixelColor(img.width() * 3 // 4, img.height() // 2).name(), "#0000ff")
        p.mode.setCurrentText("Slider")
        center = p.canvas.rect().center()
        QTest.mousePress(p.canvas, Qt.MouseButton.LeftButton, pos=center)
        QTest.mouseMove(p.canvas, center + QPoint(40, 0))
        QTest.mouseRelease(p.canvas, Qt.MouseButton.LeftButton, pos=center + QPoint(40, 0))
        self.assertGreater(p.canvas.split, 0.5)
        p.mode.setCurrentText("Converted")
        p.zoom_buttons[-1].click()
        self.assertGreater(p.canvas.zoom, 1)
        p.expand.click()
        APP.processEvents()
        self.assertTrue(p.dialog.isVisible())
        p.clear("Ready")
        APP.processEvents()
        self.assertIsNone(p.dialog)
        self.assertEqual(p.message.text(), "Ready")
        self.assertTrue(p.message.isVisible())
        self.assertFalse(p.canvas.frames)

    def test_media_switch_and_release(self):
        paths = [self.folder / name for name in ("a.wav", "b.wav")]
        for path in paths:
            with wave.open(str(path), "wb") as f:
                f.setparams((1, 2, 8000, 0, "NONE", ""))
                f.writeframes(bytes(96000))
        p = self.preview
        p.show_pair(*paths, sample=True)
        self.assertIsNotNone(p.player, p.message.text())
        self.assertIn("sample", p.summary.text())
        self.assertNotIn("%", p.summary.text())
        self.assertEqual(Path(p.player.source().toLocalFile()), paths[1])
        for _ in range(100):
            if p.player.duration():
                break
            QTest.qWait(20)
        self.assertEqual(p.seek.maximum(), 5000)
        p.play.click()
        QTest.qWait(50)
        p.mode.setCurrentIndex(0)
        self.assertEqual(Path(p.player.source().toLocalFile()), paths[0])
        p.release()
        self.assertIsNone(p.player)
        for path in paths:
            path.unlink()

    def test_animation_and_video_still(self):
        from converter.media import transcode

        gif, png, mp4 = [self.folder / name for name in ("a.gif", "b.png", "c.mp4")]
        red = Image.new("RGB", (64, 64), "red")
        red.save(gif, save_all=True, append_images=[Image.new("RGB", red.size, "blue")],
                 duration=250, loop=0)
        red.save(png)
        p = self.preview
        p.show_pair(gif, png)
        self.assertTrue(p.motion.isVisible(), p.message.text())
        p.motion.click()
        self.assertEqual(p.motion.text(), "Play")
        transcode(gif, mp4, {"preview": True})
        p.show_pair(mp4, png, sample=True)
        self.assertTrue(p.canvas.isVisible(), p.message.text())
        gif.unlink()
        p.mode.setCurrentIndex(0)
        self.assertTrue(p.video.isVisible())
        p.play.click()
        for _ in range(100):
            if p.player.hasVideo():
                break
            QTest.qWait(20)
        self.assertTrue(p.player.hasVideo(), p.message.text())
        p.release()
        mp4.unlink()

    def test_unavailable(self):
        p = self.preview
        file = self.folder / "bad.png"
        file.write_bytes(b"not an image")
        p.show_pair(file, file)
        self.assertFalse(p.tools.isVisible())
        self.assertTrue(p.message.text())
        doc = self.folder / "test.txt"
        doc.write_text("hello")
        p.show_pair(doc, doc)
        self.assertIn("unavailable", p.message.text())
