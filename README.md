# Format Convert 2.0

Convert images, audio, video and documents offline on Windows. Preview the result, choose settings for each file, or combine several inputs into one output.

[Download Setup.exe](https://github.com/jiutian303jeff/format-convert/releases/latest/download/Setup.exe) · [Portable ZIP](https://github.com/jiutian303jeff/format-convert/releases/latest/download/FormatConvert-Portable.zip) · [Releases and checksums](https://github.com/jiutian303jeff/format-convert/releases)

![Before and after comparison of an icon converted to grayscale WebP](assets/screenshot.png)

## Getting started

1. Run `Setup.exe` on Windows 10 version 1809 or later, or Windows 11 x64. The per-user installer adds desktop and Start Menu shortcuts. Alternatively extract the entire portable ZIP and run `FormatConvert.exe` inside. Both packages include Python, FFmpeg and the background removal model. Neither package requires internet access at runtime.
2. Drop files or folders, use **Browse Files** (Ctrl+O), or **Paste Clipboard** (Ctrl+V) for images, text and copied files. Folder drops import supported files directly inside each folder.
3. Select a queue entry, choose **Convert To**, and adjust its settings. Scroll down in the settings panel for more controls. **Apply to All** copies the format and settings to compatible files. Each queue entry shows the selected output.
4. Compare the original and preview. Use the image mode menu for side-by-side, slider or single-image views. Zoom with the mouse wheel, drag to pan and choose **Expand** for a larger window. Switch between original and converted media to play short samples. Hide the panel with **Show preview**.
5. Select **Convert Files** and then **Open Output Folder**. The default is `Converted_Files` beside the first queued file, or under Pictures for a pasted screenshot or text. A custom folder applies to the entire batch. Existing files are preserved with numbered suffixes. **Retry Failed** runs failed entries again. **Cancel** keeps finished outputs and stops ongoing work at the next cancellation point.

## Conversion tools

| Input | Available operations |
| --- | --- |
| MP4, MOV, MKV, AVI, WebM, WMV, FLV, M4V, MPEG, TS | Convert between video formats, extract audio, make GIFs, save a PNG frame |
| MP3, WAV, FLAC, M4A, AAC, OGG, Opus, AIFF, WMA | Convert between audio formats, including WAV to MP3 |
| PNG, JPG/JPEG/JFIF, WebP, BMP, ICO, TIFF, GIF, APNG, HEIC, HEIF, AVIF, SVG, TGA, DDS, ICNS | Re-encode, convert to another image format, or export to PDF |
| PSD and camera RAW | Import the PSD composite or a LibRaw-supported image, including DNG, CR2, CR3, NEF and ARW |
| GIF | Also convert to video |
| PDF | PNG per page at 144 DPI, TXT or Markdown |
| Markdown | PDF, HTML, DOCX or TXT |
| TXT | PDF, HTML, DOCX or Markdown |
| DOCX | TXT or Markdown |

**Image editing.** Change quality, dimensions, DPI, rotation, brightness, contrast and saturation. Flip horizontally, convert to grayscale, crop, add a text watermark or remove backgrounds locally. Use PNG or WebP for transparency, or enter a background color such as `#ffffff`. Enter one dimension to preserve proportions or both for an exact size. The crop box accepts left, top, right and bottom pixel coordinates before rotation and resizing. SVG output traces rasterized artwork. Fine details, hair and transparent objects may need manual cleanup.

**Media editing.** Select start time and duration in seconds, speed, volume, normalization, channel count and supported sample rates. Video settings include height, rotation, FPS, quality and muting. To save a frame, choose PNG and set the start time. Audio extraction requires an audio stream. Media previews use up to five seconds and show the sample size. Local playback depends on the codecs supported by Qt. Image previews use actual temporary encodes. Document and combined-output previews are outside this version.

**Combining files.** Add at least two compatible inputs. The menu above **Convert To** offers one PDF, an animated GIF, horizontal or vertical stitching, MP3 audio joining or MP4 video joining. Combined exports use the original files in queue order. GIFs use half a second per image. Joined MP4 clips use the first frame size and 30 fps.

**Compression.** Set **Max size** in decimal MB. For images with automatic dimensions the encoder can reduce dimensions to meet the limit. Specify dimensions to keep the requested size. Media encoding uses duration and bitrate estimates. An unmet limit produces a failed result. Lossless and fixed-rate formats offer fewer compression options.

**Documents.** PDF text export uses the embedded text layer. For scanned pages, export PNG. Markdown export groups text by page. Word import extracts body text and tables. Markdown to Word preserves basic headings, lists, emphasis and code. Linked images become descriptions. Text input supports UTF-8 and BOM-marked UTF-16. Output uses UTF-8.

## PowerShell usage

Open files in the GUI by passing their paths to the executable. For an unattended conversion, use `--convert-to`. The windowed executable returns exit code 0 on success and 1 if a conversion failed. Use `--remove-background` for image cutouts.

```powershell
$job = Start-Process -FilePath '.\FormatConvert.exe' -ArgumentList '--convert-to mp3 --output "D:\Audio" "D:\Media\Interview.mp4"' -PassThru -Wait
$job.ExitCode
```

## Project layout

```text
app.py                    Desktop and command-line entry points
converter/
  engine.py               Format registry, staging, PDF extraction, safe output names
  images.py               Image edits, tracing, segmentation and composition
  media.py                Bundled FFmpeg, clip joining, waveform rendering
  documents.py            Markdown, plain text, DOCX and PDF writing
  ui.py                   Queue, clipboard, controls and activity log
  options.py              Per-file settings
  preview.py              Comparison canvas and audio/video player
  jobs.py                 Cancellable background jobs
assets/                   Icon, screenshot, U²-Net model, credits
tools/                    Icon generation and third-party notice collection
tests/                    Codec, preview, batch and document tests
requirements.txt          Pinned direct runtime dependencies
requirements-build.txt    Runtime dependencies plus PyInstaller
build.ps1                 Tests, Windows bundle, ZIP and installer
installer.iss             Inno Setup script and Windows shortcuts
```

## Build from source on Windows

Run these PowerShell commands from the repository root. The tested build uses **64-bit CPython 3.13** and **Inno Setup 6.7.4**. Install Python with the Windows launcher. Install Inno Setup on the build PC if you want an installer. The first dependency installation needs an internet connection or a local wheel cache. [Python downloads](https://www.python.org/downloads/windows/) · [Inno Setup downloads](https://jrsoftware.org/isdl.php)

### 1. Create the environment and install packages

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-build.txt
```

| Direct pip dependency | Tested version | Purpose |
| --- | --- | --- |
| PyQt6 | 6.12.1 | Desktop UI, rich text and PDF writing |
| Pillow | 13.0.0 | Image codecs and icon generation |
| pypdfium2 | 5.15.2 | Local PDF text extraction and rendering |
| python-docx | 1.2.0 | Word documents |
| markdown-it-py | 4.3.0 | CommonMark parsing and HTML |
| imageio-ffmpeg | 0.8.2 | Local FFmpeg executable |
| pillow-heif | 1.9.0 | HEIF and HEIC |
| resvg-py | 0.5.0 | SVG rendering |
| vtracer | 1.0.0 | Raster tracing |
| rawpy | 0.28.0 | Camera RAW decoding |
| numpy | 2.5.5 | Image and mask processing |
| onnxruntime | 1.32.0 | U²-Net CPU inference |
| PyInstaller | 6.22.3 | Windows bundling, build PC only |

Pip resolves the Qt runtime, SIP, lxml, Markdown URL parser and other transitive packages. To run the source app or the tests:

```powershell
.\.venv\Scripts\python.exe app.py
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

### 2. Build the installer

```powershell
.\build.ps1
```

If ISCC is installed outside the usual folders, pass its location:

```powershell
.\build.ps1 -IsccPath 'C:\Program Files (x86)\Inno Setup 6\ISCC.exe'
```

The script runs the tests, generates the icon if missing, collects license notices, bundles the portable application, and compiles **`release\Setup.exe`**. It prints the installer SHA-256 digest. To build only the portable folder, run `.\build.ps1 -PortableOnly`. Copy the **entire** `dist\FormatConvert` folder, including `_internal`, when distributing it without an installer.

### 3. Equivalent manual commands

Use these commands after step 1 to run the packaging stages individually. The supplied icon is ready to use. Run the icon generator only when you want to restore the default design.

```powershell
# Optional: regenerate assets\app.ico, replacing the existing icon.
.\.venv\Scripts\python.exe tools\generate_icon.py

.\.venv\Scripts\python.exe tools\collect_notices.py
.\.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean --onedir --windowed --name FormatConvert --icon assets/app.ico --add-data "assets/app.ico:assets" --add-data "build/notices:notices" --add-data "assets/u2netp.onnx:assets" --collect-binaries onnxruntime --collect-binaries rawpy --collect-all imageio_ffmpeg --collect-all pypdfium2_raw --collect-data docx app.py
New-Item -ItemType Directory -Path release -Force | Out-Null
.\.venv\Scripts\python.exe -m zipfile -c release/FormatConvert-Portable.zip dist/FormatConvert
& "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" .\installer.iss
Get-FileHash .\release\Setup.exe -Algorithm SHA256
```

For a custom icon, replace `assets\app.ico` with a multi-resolution ICO before building. Both the executable and installer embed it. The shortcuts use the executable's icon. The installer packages the complete one-folder build. [PyInstaller command reference](https://pyinstaller.org/en/stable/usage.html) · [Inno Setup shortcut reference](https://jrsoftware.org/ishelp/topic_iconssection.htm)

## License

Format Convert is distributed under GPL-3.0-only. The bundled libraries retain their respective licenses. The portable build includes notices under `_internal\notices`. [Application license](LICENSE)

