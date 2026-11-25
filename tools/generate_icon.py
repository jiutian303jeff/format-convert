"""Draw the application mark at high resolution, then write Windows icon sizes."""
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
SIZES = [16, 20, 24, 32, 40, 48, 64, 128, 256]


def main():
    canvas = Image.new("RGBA", (512, 512))
    draw = ImageDraw.Draw(canvas)
    draw.rounded_rectangle((8, 8, 504, 504), radius=116, fill="#103d37")
    # Opposing arrows stay recognizable even in the small Start Menu icon.
    draw.polygon([(104, 145), (305, 145), (305, 91), (410, 186),
                  (305, 279), (305, 223), (104, 223)], fill="#96f4b8")
    draw.polygon([(408, 367), (207, 367), (207, 421), (102, 326),
                  (207, 233), (207, 289), (408, 289)], fill="#ffffff")
    folder = ROOT / "assets"
    folder.mkdir(exist_ok=True)
    canvas.save(folder / "app.ico", sizes=[(n, n) for n in SIZES])


if __name__ == "__main__":
    main()

