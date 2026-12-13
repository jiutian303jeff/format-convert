"""Real image export, edits, animation, and cancellation."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from PIL import Image, ImageDraw

from converter.images import TARGETS, open_image, write_image


class ImageTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.src = self.root / "sample.png"
        img = Image.new("RGBA", (96, 64))
        ImageDraw.Draw(img).rectangle((32, 12, 64, 51), fill="red")
        img.save(self.src)

    def export(self, suffix, **opts):
        path = self.root / f"export.{suffix}"
        write_image(self.src, path, opts)
        return path

    def test_codecs(self):
        for ext in sorted(TARGETS["png"] - {"pdf"}):
            with self.subTest(ext=ext):
                path = self.export(ext, dpi=144)
                img = open_image(path)
                size = {"ico": (256, 256), "icns": (1024, 1024)}.get(ext, (96, 64))
                self.assertEqual(img.size, size)
                r, g, b, a = img.getpixel((img.width // 2, img.height // 2))
                self.assertGreater(r, g + 100)
                self.assertGreater(a, 200)
                if ext == "svg":
                    self.assertIn("<path", path.read_text(encoding="utf-8"))

    def test_animated(self):
        self.src = self.root / "animated.gif"
        Image.new("RGB", (64, 64), "red").save(
            self.src, save_all=True, append_images=[Image.new("RGB", (64, 64), "blue")],
            loop=2, duration=[150, 250])
        for ext in ("apng", "webp", "gif", "tiff", "avif"):
            with self.subTest(ext=ext), Image.open(self.export(ext)) as img:
                self.assertEqual(img.n_frames, 2)
                img.seek(1)
                self.assertGreater(img.convert("RGB").getpixel((5, 5))[2], 200)
                if ext != "tiff":
                    self.assertAlmostEqual(img.info["duration"], 250, delta=1)

    def test_transform(self):
        img = open_image(self.export("png", crop=(0, 0, 64, 32), rotate=90, flip=True,
                                     width=64, grayscale=True, background="#00FF00", dpi=300))
        self.assertEqual(img.size, (64, 128))
        self.assertEqual(img.getpixel((0, 0)), (0, 255, 0, 255))
        r, g, b, a = img.getpixel((52, 100))
        self.assertEqual(r, g)
        self.assertEqual(g, b)
        self.assertAlmostEqual(img.info["dpi"][0], 300, delta=1)
        with self.assertRaisesRegex(ValueError, "crop"):
            self.export("png", crop=(1, 3, 900, 400))

    def test_target_bytes(self):
        Image.effect_noise((240, 240), 100).save(self.src)
        self.assertLessEqual(self.export("jpg", target_bytes=8500).stat().st_size, 8500)
        self.assertLessEqual(self.export("png", target_bytes=4000).stat().st_size, 4000)
        with self.assertRaisesRegex(ValueError, "byte limit"):
            self.export("bmp", width=240, target_bytes=1)
        self.assertFalse((self.root / "export.bmp").exists())

    def test_cancel(self):
        with self.assertRaisesRegex(ValueError, "cancelled"):
            self.export("jpg", cancelled=lambda: True)
        self.assertFalse((self.root / "export.jpg").exists())

    def test_offline_model(self):
        img = open_image(self.export("png", remove_bg=True))
        self.assertEqual(img.getpixel((0, 0))[3], 0)
        self.assertGreater(img.getchannel("A").getextrema()[1], 0)

    def test_combine(self):
        from converter.images import combine
        from pypdfium2 import PdfDocument

        other = self.root / "other.png"
        Image.new("RGB", (48, 80), "blue").save(other)
        for mode, size in [("horizontal", (144, 80)), ("vertical", (96, 144)), ("gif", (96, 80))]:
            output = self.root / ("combined.gif" if mode == "gif" else "combined.png")
            combine([self.src, other], output, mode, lambda: False)
            with Image.open(output) as img:
                self.assertEqual(img.size, size)
                if mode == "gif":
                    self.assertEqual(img.n_frames, 2)
                    self.assertEqual(img.info["duration"], 500)
                else:
                    self.assertEqual(img.mode, "RGBA")
                    self.assertEqual(img.getpixel((0, 0))[3], 0)
        output = self.root / "combined.pdf"
        combine([self.src, other], output, "pdf", lambda: False)
        with PdfDocument(output) as doc:
            self.assertEqual(len(doc), 2)
        with self.assertRaisesRegex(ValueError, "cancelled"):
            combine([self.src, other], output, "gif", lambda: True)

    def test_camera_raw(self):
        import numpy as np

        # Minimal 16-bit DNG with an RGGB Bayer mosaic and synthetic camera ID.
        self.src = self.root / "sensor.dng"
        raw = Image.fromarray(np.full((128, 128), 20000, dtype=np.uint16))
        raw.save(self.src, "TIFF", tiffinfo={
            50706: bytes([1, 4, 0, 0]), 50707: bytes([1, 1, 0, 0]),
            50708: "Synthetic", 33422: bytes([0, 1, 1, 2]), 33421: (2, 2),
            262: 32803, 271: "Test", 272: "Synthetic",
        })
        self.assertEqual(open_image(self.export("jpg")).size, (128, 128))

    def test_psd_composite(self):
        import struct

        self.src = self.root / "sample.psd"
        header = struct.pack(">4sH6xHIIHH", b"8BPS", 1, 3, 8, 8, 8, 3)
        self.src.write_bytes(header + bytes(14) + bytes([255]) * 64 + bytes(128))
        self.assertEqual(open_image(self.export("png")).getpixel((2, 2)), (255, 0, 0, 255))

    def test_empty_svg(self):
        Image.new("RGBA", (24, 24)).save(self.src)
        self.assertIsNone(open_image(self.export("svg")).getbbox())
