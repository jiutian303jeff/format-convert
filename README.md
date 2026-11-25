# Format Convert

An offline Windows desktop app for batch conversion of images, PDFs, Markdown, text, and Word documents. Drop files, choose a shared output format, and convert. Each file gets a result in the activity log.

[Download Setup.exe for Windows x64](https://github.com/jiutian303jeff/format-convert/releases/latest/download/Setup.exe) · [Releases and checksums](https://github.com/jiutian303jeff/format-convert/releases)

![The Format Convert desktop window, showing the drop zone, conversion settings and activity log](assets/screenshot.png)

## Install and use

1. Run `Setup.exe` on 64-bit Windows 10 version 1809 or later, or Windows 11 x64. Setup installs for the current user and adds both a desktop shortcut and a Start Menu entry. Press the Windows key and type **Format Convert** to find it. Windows controls Start Menu indexing time.
2. Drag files into the drop zone or select **Browse Files**. Ctrl-click or Shift-click to select multiple files. The queue detects formats by extension, including uppercase extensions, JPEG, TIF, and MARKDOWN aliases.
3. Choose **Convert To**. A mixed queue offers the intersection of its supported formats. If that list is empty, select one or more queue entries and choose **Remove** to split the batch.
4. Choose an output folder or use the default `Converted_Files` beside the **first** queued file. All outputs from that batch go there, even when the inputs come from several directories.
5. Select **Convert Files**, then **Open Output Folder**. Conversion runs in a background thread. An unreadable file gets a failed result and the remaining files continue. Repeated names gain a suffix such as `photo (2).png`.

Setup includes Python, Qt, the codecs, and document templates. Conversion works without internet access, Office, or a separate Python installation. Use Windows **Installed apps** to uninstall.

## Supported conversions

| Input | Output |
| --- | --- |
| PNG, JPEG, WebP, BMP, ICO, TIFF | Any other image format in this row, or PDF |
| PDF | PNG (one file per page at 144 DPI), TXT, Markdown |
| Markdown | PDF, standalone HTML, DOCX, TXT |
| TXT | PDF, standalone HTML, DOCX, Markdown |
| DOCX | TXT, Markdown |

- PDF text export reads the embedded text layer in the order supplied by PDFium. Markdown groups the text by page. For an image-only scan, use PNG. OCR and layout reconstruction are outside this version.
- Markdown uses CommonMark. HTML and PDF support headings, lists, emphasis, and code. Word export preserves basic headings, lists, bold, italic, and code. Linked images become their descriptions and raw HTML is escaped. Word import extracts body paragraphs and table cells in document order. It preserves heading levels in Markdown. Complex Word layouts, embedded media, and headers/footers are outside this text export.
- TXT and Markdown inputs accept UTF-8 with or without a BOM, and UTF-16 with a BOM. Text output is UTF-8. TXT to Markdown preserves the source text.
- Image conversion supports single-frame inputs. JPEG, BMP, and PDF flatten transparency onto white. ICO centers the image on a square canvas. Conversion creates a separate PDF for each input image. PDF page images use names such as `report-page-001.png`.
- The application and installer controls are English. Filenames, user content, and the Windows shell retain their original language.

## Project layout

```text
app.py                     Desktop entry point
converter/
  __init__.py
  ui.py                    PyQt6 window, drop zone, queue, background worker
  engine.py                Format registry, image/PDF codecs, staged output
  documents.py             Markdown, plain text, DOCX and PDF writing
assets/
  app.ico                  Multi-resolution Windows icon
  screenshot.png           Desktop interface preview
tools/
  generate_icon.py         Rebuild the default icon with Pillow
  collect_notices.py       Collect dependency notices for distribution
tests/
  test_converter.py        File contents, conversion matrix, collisions, failures
  test_interface.py        Batch processing through the desktop interface
requirements.txt           Direct runtime dependencies
requirements-build.txt     Runtime dependencies plus PyInstaller
build.ps1                  Test, bundle, and compile the installer
installer.iss              English Inno Setup installer and shortcuts
LICENSE                    GNU GPL version 3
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
.\.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean --onedir --windowed --name FormatConvert --icon assets/app.ico --add-data "assets/app.ico:assets" --add-data "build/notices:notices" --collect-all pypdfium2_raw --collect-data docx app.py
& "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" .\installer.iss
Get-FileHash .\release\Setup.exe -Algorithm SHA256
```

For a custom icon, replace `assets\app.ico` with a multi-resolution ICO before building. Both the executable and installer embed it. The shortcuts use the executable's icon. The installer packages the complete one-folder build. [PyInstaller command reference](https://pyinstaller.org/en/stable/usage.html) · [Inno Setup shortcut reference](https://jrsoftware.org/ishelp/topic_iconssection.htm)

## License

Format Convert is distributed under GPL-3.0-only. The bundled libraries retain their respective licenses. The portable build includes notices under `_internal\notices`. [Application license](LICENSE)

