"""Exercise real codecs and inspect the generated documents."""
import os
import tempfile
import unittest
from pathlib import Path

if os.name != "nt":
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtWidgets import QApplication
from PIL import Image
from docx import Document

from converter.engine import common_targets, convert

APP = QApplication.instance() or QApplication([])


class ConversionTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.out = self.root / "out"

    def test_mixed_batch(self):
        self.assertEqual(common_targets([Path("poster.PNG"), Path("notes.md")]), ["pdf"])
        self.assertEqual(common_targets([Path("a.pdf"), Path("b.ico"), Path("c.md")]), [])

    def test_markdown_documents(self):
        source = self.root / "notes.md"
        source.write_text("# Meeting notes\n\nA **big** idea.\n", encoding="utf-8")
        doc = Document(convert(source, "docx", self.out)[0])
        self.assertEqual(doc.paragraphs[0].style.name, "Heading 1")
        self.assertTrue(any(r.bold and r.text == "big" for r in doc.paragraphs[1].runs))
        pdf, = convert(source, "pdf", self.out)
        txt, = convert(pdf, "txt", self.out)
        self.assertIn("Meeting notes", txt.read_text(encoding="utf-8"))
        html, = convert(source, "html", self.out)
        self.assertIn("<strong>big</strong>", html.read_text(encoding="utf-8"))

    def test_image_pages_and_name_collisions(self):
        source = self.root / "draft.png"
        Image.new("RGBA", (64, 40), (255, 0, 0, 0)).save(source)
        self.out.mkdir()
        existing = self.out / "draft.jpg"
        existing.write_bytes(b"previous output")
        result, = convert(source, "jpg", self.out)
        self.assertEqual(existing.read_bytes(), b"previous output")
        with Image.open(result) as img:
            self.assertEqual(img.getpixel((0, 0)), (255, 255, 255))
        source = self.root / "pages.pdf"
        first = Image.new("RGB", (80, 50), "red")
        first.save(source, save_all=True, append_images=[Image.new("RGB", (90, 60), "blue")])
        pages = convert(source, "png", self.out)
        self.assertEqual(len(set(pages)), 2)
        with Image.open(pages[1]) as img:
            self.assertGreater(img.getpixel((5, 5))[2], 200)
        with self.assertRaisesRegex(ValueError, "text"):
            convert(source, "md", self.out)

    def test_invalid_input_leaves_no_output(self):
        source = self.root / "broken.png"
        source.write_bytes(b"broken")
        with self.assertRaises(Exception):
            convert(source, "pdf", self.out)
        self.assertFalse(list(self.out.glob("*")))

    def test_all_v1_routes_produce_readable_output(self):
        from pypdfium2 import PdfDocument


        photo = Image.new("RGB", (64, 64), "green")
        image_formats = {"png", "jpg", "ico", "webp", "tiff", "bmp"}
        for suffix in image_formats:
            photo.save(self.root / f"sample.{suffix}")
        for suffix in ("txt", "md"):
            (self.root / f"sample.{suffix}").write_text("Sample content", encoding="utf-8")
        doc = Document()
        doc.add_paragraph("Sample content")
        doc.save(self.root / "sample.docx")
        convert(self.root / "sample.txt", "pdf", self.root)
        # Preserve the original v1 route matrix independently of newly added codecs.
        routes = {fmt: (image_formats - {fmt}) | {"pdf"} for fmt in image_formats}
        routes.update(pdf={"md", "txt", "png"}, docx={"txt", "md"},
                      md={"txt", "docx", "html", "pdf"}, txt={"md", "docx", "html", "pdf"})
        for kind, targets in routes.items():
            for target in targets:
                with self.subTest(source=kind, target=target):
                    output, = convert(self.root / f"sample.{kind}", target, self.out)
                    if target in image_formats:
                        with Image.open(output) as img:
                            img.load()
                            self.assertGreater(img.width, 0)
                    elif target == "pdf":
                        with PdfDocument(output) as pdf:
                            self.assertGreater(len(pdf), 0)
                    elif target == "docx":
                        self.assertIn("Sample content", Document(output).paragraphs[0].text)
                    else:
                        self.assertIn("Sample content", output.read_text(encoding="utf-8"))

    def test_docx_text_keeps_table_in_reading_order(self):
        doc = Document()
        doc.add_heading("Tasks", level=1)
        doc.add_table(rows=1, cols=1).cell(0, 0).text = "Review"
        doc.add_paragraph("Done")
        source = self.root / "tasks.docx"
        doc.save(source)
        path, = convert(source, "txt", self.out)
        self.assertEqual(path.read_text(encoding="utf-8").split(), ["Tasks", "Review", "Done"])

