"""Copyable text for ligatures in PowerPoint's PDFs.

PowerPoint for Mac draws Calibri's ligatures ("ti", "ft", "tt", "fi"…) as single
glyphs and leaves their codes out of the font's /ToUnicode map. A PDF viewer then
falls back to the raw code, so "Functional" selects and copies as "Func6onal",
"initial" as "ini@al" and "drift" as "dri\\x81" (Victor, 2026-12-02).

The subset fonts in the PDF carry no glyph names, but their outlines are the
originals: each unmapped glyph is matched by outline against the same font on this
Mac (PowerPoint's own copy first), whose GSUB ligature table says which letters it
stands for, and the missing /ToUnicode entries are added. Only codes the map lacks
are touched, and only with a ligature found that way, so a PDF without this bug, a
font not installed here or a missing fontTools leaves the file as it was.
"""
from __future__ import annotations

import hashlib
import io
import re
from functools import cache
from pathlib import Path

from pypdf import PdfReader, PdfWriter
from pypdf.generic import DecodedStreamObject, NameObject

from daemon import log

FONT_DIRS = (
    Path("/Applications/Microsoft PowerPoint.app/Contents/Resources/DFonts"),
    Path("/Library/Fonts"),
    Path.home() / "Library/Fonts",
)

_SUBSET_PREFIX = re.compile(r"^[A-Z]{6}\+")
_BFCHAR_BLOCK = re.compile(r"beginbfchar(.*?)endbfchar", re.S)
_BFRANGE_BLOCK = re.compile(r"beginbfrange(.*?)endbfrange", re.S)
_BFCHAR_CODE = re.compile(r"<([0-9A-Fa-f]{2,4})>\s*<[0-9A-Fa-f]+>")
_BFRANGE = re.compile(r"<([0-9A-Fa-f]{2,4})>\s*<([0-9A-Fa-f]{2,4})>\s*(?:<[0-9A-Fa-f]+>|\[[^\]]*\])")


def _outline(font, glyph: str) -> str:
    coords, ends, _flags = font["glyf"][glyph].getCoordinates(font["glyf"])
    return hashlib.md5(repr((list(coords), list(ends))).encode()).hexdigest()


@cache
def _installed_fonts() -> dict[str, Path]:
    """PostScript name → font file, the first directory of FONT_DIRS winning."""
    from fontTools.ttLib import TTFont
    found: dict[str, Path] = {}
    for folder in FONT_DIRS:
        for path in sorted(folder.glob("*.tt[fc]")) if folder.is_dir() else []:
            try:
                font = TTFont(path, lazy=True, fontNumber=0)
                name = font["name"].getDebugName(6)
            except Exception:
                continue
            if name and name not in found:
                found[name] = path
    return found


@cache
def _ligatures_of(ps_name: str) -> dict[str, str]:
    """Outline → the text of each ligature glyph in the installed font `ps_name` ({} if not installed)."""
    from fontTools.ttLib import TTFont
    path = _installed_fonts().get(ps_name)
    if path is None:
        return {}
    font = TTFont(path, fontNumber=0)
    if "GSUB" not in font or "glyf" not in font:
        return {}
    char_of = {glyph: chr(code) for code, glyph in sorted((font.getBestCmap() or {}).items(), reverse=True)}
    out: dict[str, str] = {}
    for lookup in font["GSUB"].table.LookupList.Lookup:
        for sub in lookup.SubTable:
            sub = getattr(sub, "ExtSubTable", sub)
            for first, ligatures in (getattr(sub, "ligatures", None) or {}).items():
                for lig in ligatures:
                    parts = [char_of.get(g, "") for g in [first, *lig.Component]]
                    if all(parts) and lig.LigGlyph in font["glyf"]:
                        out.setdefault(_outline(font, lig.LigGlyph), "".join(parts))
    return out


def _mapped_codes(cmap_text: str) -> set[int]:
    codes: set[int] = set()
    for block in _BFCHAR_BLOCK.findall(cmap_text):
        codes.update(int(c, 16) for c in _BFCHAR_CODE.findall(block))
    for block in _BFRANGE_BLOCK.findall(cmap_text):
        for lo, hi in _BFRANGE.findall(block):
            codes.update(range(int(lo, 16), int(hi, 16) + 1))
    return codes


def _missing_entries(font_dict) -> dict[int, str]:
    """Code → text for the ligature glyphs this simple TrueType font uses but its /ToUnicode lacks."""
    from fontTools.ttLib import TTFont
    if font_dict.get("/Subtype") != "/TrueType" or "/ToUnicode" not in font_dict:
        return {}
    ps_name = _SUBSET_PREFIX.sub("", str(font_dict.get("/BaseFont", "")).lstrip("/"))
    known = _ligatures_of(ps_name)
    file2 = font_dict.get("/FontDescriptor", {}).get_object().get("/FontFile2") if known else None
    if file2 is None:
        return {}
    subset = TTFont(io.BytesIO(file2.get_object().get_data()))
    if "glyf" not in subset:
        return {}
    mapped = _mapped_codes(font_dict["/ToUnicode"].get_object().get_data().decode("latin-1"))
    tables = {(t.platformID, t.platEncID): t.cmap for t in subset["cmap"].tables}
    first, last = int(font_dict.get("/FirstChar", 0)), int(font_dict.get("/LastChar", 255))
    out: dict[int, str] = {}
    for code in range(first, last + 1):
        if code in mapped:
            continue
        glyph = tables.get((3, 0), {}).get(0xF000 + code) or tables.get((1, 0), {}).get(code)
        text = known.get(_outline(subset, glyph)) if glyph and glyph in subset["glyf"] else None
        if text:
            out[code] = text
    return out


def _with_entries(cmap_text: str, entries: dict[int, str]) -> str:
    lines = [f"{len(entries)} beginbfchar"]
    lines += [f"<{code:02X}> <{text.encode('utf-16-be').hex().upper()}>" for code, text in sorted(entries.items())]
    lines.append("endbfchar")
    block = "\n".join(lines) + "\n"
    at = cmap_text.rfind("endcmap")
    return cmap_text[:at] + block + cmap_text[at:] if at >= 0 else cmap_text + block


def repair(path: Path) -> int:
    """Add the missing ligature entries to every font of the PDF at `path`, in place.
    Returns how many entries were added (0: the file is untouched)."""
    try:
        import fontTools  # noqa: F401
    except ImportError:
        return 0
    writer = PdfWriter(clone_from=PdfReader(str(path)))
    added, seen = 0, set()
    for page in writer.pages:
        resources = page.get("/Resources")
        fonts = resources.get_object().get("/Font") if resources is not None else None
        for ref in (fonts.get_object().values() if fonts is not None else []):
            font = ref.get_object()
            key = getattr(ref, "idnum", id(font))
            if key in seen:
                continue
            seen.add(key)
            try:
                entries = _missing_entries(font)
            except Exception as e:  # a font fontTools cannot read is left as it is
                log.info("slides", f"ligature check skipped a font: {e}")
                continue
            if not entries:
                continue
            old = font["/ToUnicode"].get_object()
            stream = DecodedStreamObject()
            stream.set_data(_with_entries(old.get_data().decode("latin-1"), entries).encode("latin-1"))
            font[NameObject("/ToUnicode")] = writer._add_object(stream)
            added += len(entries)
    if added:
        tmp = path.with_suffix(".lig.pdf")
        with open(tmp, "wb") as target:
            writer.write(target)
        tmp.replace(path)
    return added
