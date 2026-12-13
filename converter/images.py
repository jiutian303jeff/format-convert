"""Offline image decoding, pixel edits, animation and bounded encoding."""
from functools import lru_cache
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance, ImageFont, ImageOps
from pillow_heif import register_heif_opener

register_heif_opener()

_OUTPUTS = set("png jpg webp bmp ico tiff gif apng heic heif avif svg tga dds icns".split())
RAW = set("cr2 cr3 nef nrw arw srf sr2 raf orf rw2 dng pef raw".split())
TARGETS = {ext: _OUTPUTS | {"pdf"} for ext in _OUTPUTS | RAW | {"psd"}}
_FORMATS = {"jpg": "JPEG", "apng": "PNG", "heic": "HEIF"}
_ANIMATED = {"gif", "webp", "apng", "avif"}
_LOSSY = {"jpg", "webp", "heic", "heif", "avif", "pdf"}
_LANCZOS = Image.Resampling.LANCZOS


def _check(options):
    if options.get("cancelled") and options["cancelled"]():
        raise ValueError("Conversion cancelled.")


def _decode(path, options):
    if path.suffix.lower().lstrip(".") in RAW:
        import rawpy

        with rawpy.imread(str(path)) as raw:
            return Image.fromarray(raw.postprocess(use_camera_wb=True))
    if path.suffix.lower() == ".svg":
        from resvg_py import svg_to_bytes

        # Rasterize directly at the desired resolution when coordinates permit.
        size = {}
        if not options.get("crop") and not options.get("rotate"):
            if options.get("width"):
                size["width"] = options["width"]
            elif options.get("height"):
                size["height"] = options["height"]
        return Image.open(BytesIO(svg_to_bytes(svg_path=str(path), **size)))
    return Image.open(path)


def open_image(path: Path) -> Image.Image:
    """Return a detached, oriented RGBA image for previews and composition."""
    try:
        with _decode(Path(path), {}) as img:
            return ImageOps.exif_transpose(img).convert("RGBA")
    except Exception as exc:
        raise ValueError(f"Cannot open image: {exc}") from exc


@lru_cache(maxsize=1)
def _segmenter():
    import onnxruntime as ort

    model = Path(__file__).resolve().parent.parent / "assets" / "u2netp.onnx"
    if not model.is_file():
        raise ValueError("The offline background removal model is missing.")
    return ort.InferenceSession(str(model), providers=["CPUExecutionProvider"])


def _cutout(img):
    import numpy as np
    from PIL import ImageChops

    session = _segmenter()
    rgb = np.asarray(img.convert("RGB").resize((320, 320), _LANCZOS), dtype=np.float32)
    rgb /= max(1, rgb.max())
    rgb -= (0.485, 0.456, 0.406)
    rgb /= (0.229, 0.224, 0.225)
    inputs = {session.get_inputs()[0].name: rgb.transpose(2, 0, 1)[None]}
    mask = session.run([session.get_outputs()[0].name], inputs)[0][0, 0]
    mask -= mask.min()
    mask *= 255 / max(1e-6, mask.max())
    matte = Image.fromarray(mask.astype("uint8")).resize(img.size, _LANCZOS)
    img.putalpha(ImageChops.multiply(img.getchannel("A"), matte))


def _watermark(img, text):
    overlay = Image.new("RGBA", img.size)
    size = max(8, min(img.size) // 18)
    try:
        font = ImageFont.truetype("msyh.ttc", size)
    except OSError:
        font = ImageFont.load_default(size=size)
    draw = ImageDraw.Draw(overlay)
    pad = size // 2
    draw.text((img.width - pad, img.height - pad), text, font=font, anchor="rd",
              fill=(255, 255, 255, 210), stroke_width=max(1, size // 24),
              stroke_fill=(0, 0, 0, 150))
    img.alpha_composite(overlay)


def _edit(original, target, opts):
    img = ImageOps.exif_transpose(original).convert("RGBA")
    if opts.get("crop"):
        left, top, right, bottom = opts["crop"]
        if not (0 <= left < right <= img.width and 0 <= top < bottom <= img.height):
            raise ValueError("The crop rectangle must fit inside the image.")
        img = img.crop(opts["crop"])
    if opts.get("rotate"):
        img = img.rotate(-opts["rotate"], expand=True, resample=Image.Resampling.BICUBIC)
    if opts.get("flip"):
        img = ImageOps.mirror(img)
    w, h = opts.get("width", 0), opts.get("height", 0)
    if w or h:
        w = w or max(1, round(img.width * h / img.height))
        h = h or max(1, round(img.height * w / img.width))
        if min(w, h) < 1 or w * h > 80_000_000:
            raise ValueError("Choose positive dimensions up to 80 megapixels.")
        img = img.resize((w, h), _LANCZOS)
    if opts.get("remove_bg"):
        _cutout(img)
    if opts.get("grayscale"):
        img = img.convert("LA").convert("RGBA")
    for key, enhancer in (("brightness", ImageEnhance.Brightness),
                          ("contrast", ImageEnhance.Contrast),
                          ("saturation", ImageEnhance.Color)):
        value = opts.get(key, 100)
        if value != 100:
            img = enhancer(img).enhance(value / 100)
    if opts.get("background") or target in {"jpg", "bmp", "pdf"}:
        matte = Image.new("RGBA", img.size, opts.get("background") or "white")
        matte.alpha_composite(img)
        img = matte
    if opts.get("watermark"):
        _watermark(img, opts["watermark"])
    if target in {"ico", "icns"}:
        side = 256 if target == "ico" else 1024
        img = ImageOps.pad(img, (side, side), method=_LANCZOS)
    if target in {"jpg", "bmp", "pdf"}:
        img = img.convert("RGB")
    # Frame metadata such as palette transparency must not override edited pixels.
    img.info.clear()
    return img


def _frames(source, target, opts):
    frames, durations, params = [], [], {}
    with _decode(source, opts) as original:
        count = 1
        if target in _ANIMATED | {"pdf", "tiff"} and original.format != "PSD":
            count = getattr(original, "n_frames", 1)
        start = int(count > 1 and original.info.get("default_image", False))
        loop = original.info.get("loop", 0)
        pixels = 0
        for n in range(start, count):
            _check(opts)
            if n:
                original.seek(n)
            frame = _edit(original, target, opts)
            pixels += frame.width * frame.height
            if pixels > 120_000_000:
                raise ValueError("Combined frame size exceeds 120 megapixels.")
            frames.append(frame)
            durations.append(round(original.info.get("duration", 100)))
    if len(frames) > 1 and target in _ANIMATED:
        if len({img.size for img in frames}) > 1:
            raise ValueError("Set both width and height to animate different page sizes.")
        params.update(loop=loop, duration=durations)
        if target == "gif":
            params["disposal"] = 2
    return frames, params


def _encode(frames, target, quality, params):
    buf = BytesIO()
    if target == "svg":
        import vtracer

        img = frames[0]
        # The tracer cannot cluster an empty mask or resolve a single pixel.
        if not img.getbbox() or img.size == (1, 1):
            w, h = img.size
            r, g, b, a = img.getpixel((0, 0))
            return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}">'
                    f'<path d="M0 0h{w}v{h}H0Z" fill="rgb({r},{g},{b})" '
                    f'fill-opacity="{a / 255}"/></svg>').encode()
        img.save(buf, "PNG")
        config = vtracer.Config()
        if min(frames[0].size) < 16:
            config.filter_speckle = 0
        try:
            return vtracer.convert_bytes(buf.getvalue(), config).encode("utf-8")
        except BaseException as exc:
            # PyO3 panics inherit directly from BaseException.
            if type(exc).__name__ != "PanicException":
                raise
            raise ValueError("The image could not be traced into SVG.") from exc
    if target in _LOSSY:
        params["quality"] = quality
    if len(frames) > 1:
        params.update(save_all=True, append_images=frames[1:])
    frames[0].save(buf, _FORMATS.get(target, target.upper()), **params)
    return buf.getvalue()


def _bounded_encode(frames, target, opts, params):
    quality = opts.get("quality", 92)
    limit = opts.get("target_bytes", 0)
    if not 1 <= quality <= 100 or limit < 0:
        raise ValueError("Use quality 1–100 and a nonnegative byte limit.")
    if opts.get("dpi"):
        params["dpi"] = (opts["dpi"],) * 2
    if target == "tiff":
        params["compression"] = "tiff_deflate"
    if target in {"png", "apng", "jpg"} and limit:
        params["optimize"] = True
    while True:
        _check(opts)
        encoded = _encode(frames, target, quality, params)
        if not limit or len(encoded) <= limit:
            return encoded
        if target in _LOSSY and quality > 1:
            _check(opts)
            encoded = _encode(frames, target, 1, params)
            if len(encoded) <= limit:
                low, high = 1, quality
                while high - low > 1:
                    _check(opts)
                    mid = (low + high) // 2
                    trial = _encode(frames, target, mid, params)
                    if len(trial) <= limit:
                        low, encoded = mid, trial
                    else:
                        high = mid
                return encoded
        if (opts.get("width") or opts.get("height") or target in {"ico", "icns"}
                or all(img.size == (1, 1) for img in frames)):
            raise ValueError("Cannot meet the byte limit. Increase it or reduce dimensions.")
        ratio = min(0.8, (limit / len(encoded)) ** 0.5)
        frames = [img.resize(tuple(max(1, int(d * ratio)) for d in img.size), _LANCZOS)
                  for img in frames]


def write_image(source: Path, output: Path, options: dict) -> None:
    """Encode completely before writing to the engine's staging path."""
    source, output = Path(source), Path(output)
    target = output.suffix.lower().lstrip(".")
    target = {"jpeg": "jpg", "tif": "tiff"}.get(target, target)
    if target not in _OUTPUTS | {"pdf"}:
        raise ValueError("Unsupported image output format.")
    try:
        _check(options)
        frames, params = _frames(source, target, options)
        data = _bounded_encode(frames, target, options, params)
        _check(options)
        output.write_bytes(data)
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError(f"Image conversion failed: {exc}") from exc


def combine(sources, output, mode, cancelled):
    """Combine the first oriented frame of each source in selection order."""
    if not sources or mode not in {"pdf", "gif", "horizontal", "vertical"}:
        raise ValueError("Select images and a valid combination mode.")
    opts = {"cancelled": cancelled}
    images = []
    pixels = 0
    for path in sources:
        _check(opts)
        img = open_image(path)
        pixels += img.width * img.height
        if pixels > 120_000_000:
            raise ValueError("Combined frame size exceeds 120 megapixels.")
        if mode == "pdf":
            matte = Image.new("RGB", img.size, "white")
            matte.paste(img, mask=img.getchannel("A"))
            img = matte
        images.append(img)

    params = {}
    target = mode
    if mode != "pdf":
        widths, heights = zip(*(img.size for img in images))
        w = sum(widths) if mode == "horizontal" else max(widths)
        h = sum(heights) if mode == "vertical" else max(heights)
        if w * h * (len(images) if mode == "gif" else 1) > 120_000_000:
            raise ValueError("Combined canvas is too large. Resize the inputs first.")
        if mode == "gif":
            for index, img in enumerate(images):
                _check(opts)
                images[index] = ImageOps.pad(img, (w, h), method=_LANCZOS)
            params.update(duration=500, loop=0, disposal=2)
        else:
            target = "png"
            canvas = Image.new("RGBA", (w, h))
            offset = 0
            for img in images:
                _check(opts)
                if mode == "horizontal":
                    canvas.paste(img, (offset, (h - img.height) // 2))
                    offset += img.width
                else:
                    canvas.paste(img, ((w - img.width) // 2, offset))
                    offset += img.height
            images = [canvas]
    data = _bounded_encode(images, target, opts, params)
    _check(opts)
    Path(output).write_bytes(data)
