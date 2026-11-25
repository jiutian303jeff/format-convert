"""Local text, Markdown and Word conversions. Qt handles PDF pagination."""
import html
from pathlib import Path

from docx import Document
from docx.table import Table
from markdown_it import MarkdownIt
from PyQt6.QtCore import QMarginsF
from PyQt6.QtGui import QFont, QPageSize, QPdfWriter, QTextDocument

MARKDOWN = MarkdownIt("commonmark", {"html": False})
# Keep descriptions of linked images without resolving filesystem or network URLs.
MARKDOWN.renderer.rules["image"] = lambda tokens, i, *_: html.escape(tokens[i].content)


def _word_text(path, markdown):
    parts = []
    for block in Document(path).iter_inner_content():
        if isinstance(block, Table):
            parts.extend("\t".join(c.text for c in row.cells) for row in block.rows)
        else:
            value = block.text
            style = block.style.name if block.style else ""
            if markdown and style.startswith("Heading ") and style[8:].isdigit():
                value = "#" * min(6, int(style[8:])) + " " + value
            parts.append(value)
    return "\n\n".join(parts)


def _word_inline(paragraph, children):
    bold = italic = 0
    for token in children:
        if token.type.startswith("strong_"):
            bold += token.nesting
        elif token.type.startswith("em_"):
            italic += token.nesting
        elif token.type in {"text", "image", "code_inline", "softbreak", "hardbreak"}:
            value = "\n" if token.type.endswith("break") else token.content
            run = paragraph.add_run(value)
            run.bold, run.italic = bool(bold), bool(italic)
            if token.type == "code_inline":
                run.font.name = "Consolas"


def _markdown_word(text, output):
    doc = Document()
    lists = []
    heading = 0
    for token in MARKDOWN.parse(text):
        if token.type == "heading_open":
            heading = int(token.tag[1:])
        elif token.type == "heading_close":
            heading = 0
        elif token.type in {"bullet_list_open", "ordered_list_open"}:
            lists.append("List Bullet" if token.type.startswith("bullet") else "List Number")
        elif token.type in {"bullet_list_close", "ordered_list_close"}:
            lists.pop()
        elif token.type == "inline":
            style = f"Heading {heading}" if heading else (lists[-1] if lists else "Normal")
            _word_inline(doc.add_paragraph(style=style), token.children or [])
        elif token.type in {"fence", "code_block"}:
            doc.add_paragraph().add_run(token.content.rstrip("\n")).font.name = "Consolas"
        elif token.type == "hr":
            doc.add_paragraph("—")
    doc.save(output)


def _read_text(path):
    data = path.read_bytes()
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16")
    return data.decode("utf-8-sig")


def write_document(source: Path, source_type, output: Path, target):
    if source_type == "docx":
        output.write_text(_word_text(source, target == "md"), encoding="utf-8")
        return
    text = _read_text(source)
    if target == "docx":
        if source_type == "md":
            _markdown_word(text, output)
        else:
            doc = Document()
            for line in text.splitlines():
                doc.add_paragraph(line)
            doc.save(output)
        return
    body = MARKDOWN.render(text) if source_type == "md" else "<pre>" + html.escape(text) + "</pre>"
    if target == "html":
        output.write_text(
            '<!doctype html>\n<html><head><meta charset="utf-8"><title>'
            + html.escape(source.stem) + "</title></head><body>\n" + body + "</body></html>\n",
            encoding="utf-8",
        )
    elif target == "md":
        output.write_text(text, encoding="utf-8")
    else:
        doc = QTextDocument()
        doc.setDefaultFont(QFont("Segoe UI", 11))
        if source_type == "txt":
            doc.setPlainText(text)
        else:
            doc.setHtml(body)
        if target == "txt":
            output.write_text(doc.toPlainText(), encoding="utf-8")
        else:
            printer = QPdfWriter(str(output))
            printer.setTitle(source.stem)
            printer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
            printer.setPageMargins(QMarginsF(16, 16, 16, 16))
            doc.print(printer)
            del printer  # Flush and close the file before the engine renames it.
            if not output.is_file() or output.stat().st_size == 0:
                raise OSError("The PDF could not be written.")

