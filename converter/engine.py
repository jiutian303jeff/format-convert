"""Conversion registry, local codecs, and collision-safe publication of output files."""
import os
from itertools import count
from pathlib import Path
from tempfile import TemporaryDirectory

import pypdfium2 as pdfium
from PIL import Image, ImageOps

from .documents import write_document

IMAGES = {"png", "jpg", "webp", "bmp", "ico", "tiff"}
ALIASES = {"jpeg": "jpg", "tif": "tiff", "markdown": "md"}
TARGETS = {fmt: (IMAGES | {"pdf"}) - {fmt} for fmt in IMAGES}
TARGETS.update({
    "pdf": {"md", "txt", "png"},
    "md": {"docx", "html", "pdf", "txt"},
    "txt": {"docx", "html", "md", "pdf"},
    "docx": {"txt", "md"},
})
EXTENSIONS = sorted(set(TARGETS) | set(ALIASES))


class ConversionError(ValueError):
    """An English message suitable for the activity log."""


def kind(path):
    suffix = Path(path).suffix.lower().lstrip(".")
    return ALIASES.get(suffix, suffix)


def common_targets(paths):
    choices = [TARGETS.get(kind(path), set()) for path in paths]
    return sorted(set.intersection(*choices)) if choices else []


def _image(source, output, target):
    with Image.open(source) as original:
        if getattr(original, "n_frames", 1) > 1:
            raise ConversionError("This image contains multiple frames. Export a single frame first.")
        img = ImageOps.exif_transpose(original).convert("RGBA")
        if target in {"jpg", "pdf", "bmp"}:
            matte = Image.new("RGB", img.size, "white")
            matte.paste(img, mask=img.getchannel("A"))
            img = matte
        if target == "ico":
            # Contain the artwork within a square so wide images keep their shape.
            size = 256
            scaled = ImageOps.contain(img, (size, size), Image.Resampling.LANCZOS)
            tile = Image.new("RGBA", (size, size))
            tile.paste(scaled, ((size - scaled.width) // 2, (size - scaled.height) // 2))
            img = tile
        options = {"quality": 92} if target in {"jpg", "webp"} else {}
        img.save(output, **options)


def _pdf(source, stage, target):
    pages = []
    text = []
    with pdfium.PdfDocument(source) as doc:
        for index in range(len(doc)):
            page = doc[index]
            try:
                if target == "png":
                    width, height = page.get_size()
                    if width * height * 4 > 80_000_000:
                        raise ConversionError("A page is too large to render at 144 DPI.")
                    bitmap = page.render(scale=2)
                    try:
                        path = stage / f"{source.stem}-page-{index + 1:03}.png"
                        bitmap.to_pil().save(path)
                        pages.append(path)
                    finally:
                        bitmap.close()
                else:
                    layer = page.get_textpage()
                    try:
                        text.append(layer.get_text_bounded().replace("\r\n", "\n").strip())
                    finally:
                        layer.close()
            finally:
                page.close()
    if pages:
        return pages
    if not any(text):
        raise ConversionError("No selectable text was found. Use PNG for scanned pages.")
    output = stage / f"{source.stem}.{target}"
    if target == "md":
        text = [f"## Page {i}\n\n{body}" for i, body in enumerate(text, 1)]
    output.write_text("\n\n".join(text) + "\n", encoding="utf-8")
    return [output]


def _publish(staged, destination):
    # On Windows rename fails atomically if another process claimed this name.
    for index in count(1):
        suffix = "" if index == 1 else f" ({index})"
        output = destination / f"{staged.stem}{suffix}{staged.suffix}"
        try:
            if os.name == "nt":
                staged.rename(output)
            else:
                os.link(staged, output)
            return output
        except FileExistsError:
            continue


def convert(source, target, destination):
    """Convert one file, staging every page before publishing any output."""
    source, destination = Path(source), Path(destination)
    source_type = kind(source)
    if target not in TARGETS.get(source_type, set()):
        raise ConversionError("This input and output format combination is unavailable.")
    destination.mkdir(parents=True, exist_ok=True)
    published = []
    with TemporaryDirectory(prefix=".format-convert-", dir=destination) as work:
        stage = Path(work)
        output = stage / f"{source.stem}.{target}"
        if source_type == "pdf":
            staged = _pdf(source, stage, target)
        elif source_type in IMAGES:
            _image(source, output, target)
            staged = [output]
        else:
            write_document(source, source_type, output, target)
            staged = [output]
        try:
            for file in staged:
                published.append(_publish(file, destination))
        except OSError:
            for file in published:
                file.unlink(missing_ok=True)
            raise
    return published

