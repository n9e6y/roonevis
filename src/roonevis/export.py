"""A finished text as a Word document or a PDF. The text file stays the main one. Nothing here leaves the computer."""

import base64
import html
import io
import re
import subprocess
import tempfile
import time
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

from . import system

KINDS = ("docx", "pdf", "srt")  # srt is made by subtitles.py, because it needs the times
FONTS = Path(__file__).parent / "panel" / "web"
PDF_WAIT = 90  # seconds. An old laptop needs a few to start the browser.


class NoBrowser(Exception):
    """No Edge or Chrome here, and one of them has to make the PDF."""


# Word. The format is a zip of a few small XML files, so it needs no library.

_NOT_XML = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]")
_LATIN = re.compile(r"([A-Za-z](?:[A-Za-z0-9 .,'&/_+-]*[A-Za-z0-9])?)")
_W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
_HEAD = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
_PACKAGE = "http://schemas.openxmlformats.org/package/2006"
_OFFICE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_WORD = "application/vnd.openxmlformats-officedocument.wordprocessingml"
_PARTS = {
    "[Content_Types].xml": f'<Types xmlns="{_PACKAGE}/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        f'<Override PartName="/word/document.xml" ContentType="{_WORD}.document.main+xml"/>'
        f'<Override PartName="/word/styles.xml" ContentType="{_WORD}.styles+xml"/></Types>',
    "_rels/.rels": f'<Relationships xmlns="{_PACKAGE}/relationships">'
        f'<Relationship Id="r1" Type="{_OFFICE}/officeDocument" Target="word/document.xml"/></Relationships>',
    "word/_rels/document.xml.rels": f'<Relationships xmlns="{_PACKAGE}/relationships">'
        f'<Relationship Id="r1" Type="{_OFFICE}/styles" Target="styles.xml"/></Relationships>',
    # Tahoma is on every Windows and has all Persian letters. Sizes are in half points.
    "word/styles.xml": f'<w:styles {_W}><w:docDefaults><w:rPrDefault><w:rPr>'
        '<w:rFonts w:ascii="Tahoma" w:hAnsi="Tahoma" w:eastAsia="Tahoma" w:cs="Tahoma"/><w:sz w:val="24"/><w:szCs w:val="24"/>'
        '<w:lang w:val="en-US" w:bidi="fa-IR"/></w:rPr></w:rPrDefault>'
        '<w:pPrDefault><w:pPr><w:spacing w:after="240" w:line="400" w:lineRule="auto"/></w:pPr></w:pPrDefault></w:docDefaults>'
        '<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/></w:style>'
        '<w:style w:type="paragraph" w:styleId="Title"><w:name w:val="Title"/><w:basedOn w:val="Normal"/>'
        '<w:rPr><w:sz w:val="36"/><w:szCs w:val="36"/></w:rPr></w:style></w:styles>',
}


def _runs(text: str) -> str:
    """Persian runs are marked right to left. English words are not, or Word would show them wrongly."""
    runs = []
    for i, piece in enumerate(_LATIN.split(_NOT_XML.sub("", text))):
        if piece:
            runs.append(f'<w:r>{"" if i % 2 else "<w:rPr><w:rtl/></w:rPr>"}<w:t xml:space="preserve">{escape(piece)}</w:t></w:r>')
    return "".join(runs)


def docx(title: str, paragraphs: list[str]) -> bytes:
    body = "".join(f'<w:p><w:pPr>{style}<w:bidi/></w:pPr>{_runs(text)}</w:p>' for style, text in
                   [('<w:pStyle w:val="Title"/>', title), *(("", p) for p in paragraphs)])
    page = ('<w:sectPr><w:pgSz w:w="11906" w:h="16838"/>'
            '<w:pgMar w:top="1440" w:right="1300" w:bottom="1440" w:left="1300" w:header="708" w:footer="708" w:gutter="0"/><w:bidi/></w:sectPr>')
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as file:
        for name, text in {**_PARTS, "word/document.xml": f"<w:document {_W}><w:body>{body}{page}</w:body></w:document>"}.items():
            file.writestr(zipfile.ZipInfo(name), _HEAD + text, zipfile.ZIP_DEFLATED)  # a fixed date: same text, same file
    return out.getvalue()


# PDF. Joining Persian letters is hard, and the browser that Windows already has does it well.

def _page(title: str, paragraphs: list[str]) -> str:
    def font(name: str, file: str, letters: str) -> str:
        data = base64.b64encode((FONTS / file).read_bytes()).decode()
        return f'@font-face{{font-family:{name};src:url(data:font/woff2;base64,{data});unicode-range:{letters}}}'

    fonts = (font("Zero", "Vazirmatn.woff2", "U+6F0")
             + font("Plex", "Plex-arabic-400.woff2", "U+600-6EF,U+6F1-6FF,U+200C-200E,U+FB50-FDFF,U+FE70-FEFC")
             + font("Plex", "Plex-latin-400.woff2", "U+0-2FF,U+2013-2026"))
    body = "".join(f"<p>{html.escape(p)}</p>" for p in paragraphs)
    return (f'<!doctype html><html lang="fa" dir="rtl"><meta charset="utf-8">'
            '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; font-src data:">'
            f"<title>{html.escape(title)}</title><style>{fonts}@page{{size:A4;margin:22mm 20mm}}"
            "body{margin:0;font:12.5pt/2 Zero,Plex,Tahoma,sans-serif}h1{font-size:20pt;font-weight:400;line-height:1.5;margin:0 0 8mm}"
            f"p{{margin:0 0 5mm;orphans:2;widows:2;overflow-wrap:anywhere}}</style><h1>{html.escape(title)}</h1>{body}</html>")


def pdf(title: str, paragraphs: list[str]) -> bytes:
    browser = system.browser()
    if not browser:
        raise NoBrowser
    # Its own empty profile, so that it can't meet her open browser window. The browser may hold a file a moment longer.
    with tempfile.TemporaryDirectory(prefix="roonevis-", ignore_cleanup_errors=True) as place:
        page, out = Path(place) / "text.html", Path(place) / "text.pdf"
        page.write_text(_page(title, paragraphs), encoding="utf-8")
        try:
            subprocess.run([browser, "--headless", "--disable-gpu", "--no-first-run", "--disable-extensions", "--disable-sync",
                            "--disable-background-networking", "--disable-component-update", "--no-pdf-header-footer",
                            "--host-resolver-rules=MAP * ~NOTFOUND",  # it finds no address, so it can't call its maker either
                            f"--user-data-dir={Path(place) / 'profile'}", f"--print-to-pdf={out}", page.as_uri()],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=PDF_WAIT, **system.no_console())
        except subprocess.TimeoutExpired as error:
            raise OSError("the browser did not finish the PDF") from error
        until = time.monotonic() + 5  # some versions hand the work to another process and return at once
        while True:
            data = out.read_bytes() if out.exists() else b""
            if data.startswith(b"%PDF") and data.rstrip().endswith(b"%%EOF"):
                return data
            if time.monotonic() > until:
                raise OSError("the browser made no PDF")
            time.sleep(0.1)


def make(kind: str, title: str, paragraphs: list[str]) -> bytes:
    return {"docx": docx, "pdf": pdf}[kind](title, paragraphs)
