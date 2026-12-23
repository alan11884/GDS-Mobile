import os
import re
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

from django.conf import settings


MONEY_WORD_RE = re.compile(
    r"^\$+\s*$|^\$?\s*(?:\d{1,3}(?:[,\s]\d{3})+|\d+)(?:\.\d{2})\s*(?:mxn|m\.n\.)?$|^(?:mxn|m\.n\.)$",
    re.IGNORECASE,
)

ECONOMIC_COLUMN_LABELS = {
    "precio",
    "precios",
    "costo",
    "costos",
    "importe",
    "importes",
    "subtotal",
    "sub-total",
    "total",
    "iva",
    "moneda",
    "unitario",
    "p.u.",
    "pu",
    "cambio",
    "descuento",
    "descuentos",
}

SUMMARY_LABELS = {
    "subtotal",
    "sub-total",
    "total",
    "iva",
    "monto",
    "anticipo",
    "saldo",
    "descuento",
    "descuentos",
}


def _find_executable(name):
    found = shutil.which(name)
    if found:
        return found

    candidates = [
        Path(settings.BASE_DIR).parent / "miktex" / "bin" / "x64" / name,
        Path(r"C:\Program Files\MiKTeX\miktex\bin\x64") / name,
        Path.home()
        / ".cache"
        / "codex-runtimes"
        / "codex-primary-runtime"
        / "dependencies"
        / "native"
        / "poppler"
        / "Library"
        / "bin"
        / name,
    ]
    for candidate in candidates:
        if candidate.exists():
            return str(candidate)
    return None


def _normalize_word(text):
    return (text or "").strip().lower().strip(":;,.")


def _looks_like_money_word(text):
    value = (text or "").strip()
    return bool(MONEY_WORD_RE.match(value))


def _parse_word_boxes(pdf_path):
    pdftotext = _find_executable("pdftotext.exe") or _find_executable("pdftotext")
    if not pdftotext:
        raise RuntimeError("No se encontro pdftotext para analizar el PDF.")

    result = subprocess.run(
        [pdftotext, "-bbox", str(pdf_path), "-"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="ignore",
        timeout=30,
    )
    output = result.stdout or ""
    if "<page" not in output:
        raise RuntimeError("No se pudo leer texto del PDF para generar la Vista tecnica.")

    root = ET.fromstring(output)
    pages = []
    for page in root.findall(".//{*}page"):
        width = float(page.attrib.get("width", 0) or 0)
        height = float(page.attrib.get("height", 0) or 0)
        words = []
        for word in page.findall(".//{*}word"):
            text = "".join(word.itertext()).strip()
            if not text:
                continue
            words.append(
                {
                    "text": text,
                    "x0": float(word.attrib.get("xMin", 0) or 0),
                    "y0": float(word.attrib.get("yMin", 0) or 0),
                    "x1": float(word.attrib.get("xMax", 0) or 0),
                    "y1": float(word.attrib.get("yMax", 0) or 0),
                }
            )
        pages.append({"width": width, "height": height, "words": words})
    return pages


def _group_rows(words, tolerance=5):
    rows = []
    for word in sorted(words, key=lambda item: (item["y0"], item["x0"])):
        current = None
        for row in rows:
            if abs(row["mid_y"] - word["y0"]) <= tolerance:
                current = row
                break
        if current is None:
            current = {"mid_y": word["y0"], "words": []}
            rows.append(current)
        current["words"].append(word)
        current["mid_y"] = sum(item["y0"] for item in current["words"]) / len(current["words"])
    return [sorted(row["words"], key=lambda item: item["x0"]) for row in rows]


def _row_contains_economic_header(row):
    normalized = [_normalize_word(word["text"]) for word in row]
    row_text = " ".join(normalized)
    if "cantidad" in normalized:
        return False
    return any(label in normalized for label in ECONOMIC_COLUMN_LABELS) or any(
        phrase in row_text
        for phrase in [
            "precio unitario",
            "precio total",
            "tipo de cambio",
            "importe total",
            "costo unitario",
        ]
    )


def _economic_column_ranges(rows):
    ranges = []
    for row in rows:
        if not _row_contains_economic_header(row):
            continue

        for index, word in enumerate(row):
            normalized = _normalize_word(word["text"])
            if normalized not in ECONOMIC_COLUMN_LABELS:
                continue

            neighbors = row[max(index - 1, 0) : index + 3]
            x0 = min(
                neighbor["x0"]
                for neighbor in neighbors
                if _normalize_word(neighbor["text"]) in ECONOMIC_COLUMN_LABELS or _normalize_word(neighbor["text"]) in {"de", "del"}
            )
            x1 = max(
                neighbor["x1"]
                for neighbor in neighbors
                if _normalize_word(neighbor["text"]) in ECONOMIC_COLUMN_LABELS or _normalize_word(neighbor["text"]) in {"de", "del"}
            )
            ranges.append(
                {
                    "x0": max(x0 - 10, 0),
                    "x1": x1 + 70,
                    "y_start": max(word["y1"] + 2, 0),
                }
            )

    return ranges


def _word_inside_range(word, column_range):
    center_x = (word["x0"] + word["x1"]) / 2
    return (
        word["y0"] >= column_range["y_start"]
        and column_range["x0"] <= center_x <= column_range["x1"]
    )


def _collect_redactions(page):
    boxes = []
    words = page["words"]
    rows = _group_rows(words)
    column_ranges = _economic_column_ranges(rows)

    for word in words:
        if any(_word_inside_range(word, column_range) for column_range in column_ranges):
            boxes.append((word["x0"], word["y0"], word["x1"], word["y1"]))

    for row in rows:
        normalized = [_normalize_word(word["text"]) for word in row]
        summary_words = [
            word for word in row if _normalize_word(word["text"]) in SUMMARY_LABELS
        ]
        if not summary_words:
            continue

        label_right = max(word["x1"] for word in summary_words)
        for word in row:
            if word["x0"] > label_right and _looks_like_money_word(word["text"]):
                boxes.append((word["x0"], word["y0"], word["x1"], word["y1"]))

    # Fallback conservador: solo oculta valores explicitamente monetarios, no
    # cantidades, partidas, fechas, modelos ni telefonos.
    for word in words:
        if "$" in word["text"] or _normalize_word(word["text"]) in {"mxn", "m.n."}:
            boxes.append((word["x0"], word["y0"], word["x1"], word["y1"]))

    expanded = []
    seen = set()
    for x0, y0, x1, y1 in boxes:
        key = (round(x0, 1), round(y0, 1), round(x1, 1), round(y1, 1))
        if key in seen:
            continue
        seen.add(key)
        expanded.append((max(x0 - 2, 0), max(y0 - 2, 0), x1 + 3, y1 + 3))
    return expanded


def _render_pages(pdf_path, output_prefix, dpi=144):
    pdftoppm = _find_executable("pdftoppm.exe") or _find_executable("pdftoppm")
    if not pdftoppm:
        raise RuntimeError("No se encontro pdftoppm para renderizar el PDF.")

    subprocess.run(
        [pdftoppm, "-r", str(dpi), "-png", str(pdf_path), str(output_prefix)],
        capture_output=True,
        text=True,
        timeout=60,
        check=True,
    )
    return sorted(Path(output_prefix).parent.glob(Path(output_prefix).name + "-*.png"))


def build_technical_pdf(original_path, output_path):
    from PIL import Image, ImageDraw

    original = Path(original_path)
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)

    pages = _parse_word_boxes(original)
    if not pages or not any(page["words"] for page in pages):
        raise RuntimeError("El PDF no contiene texto detectable para ocultar precios.")

    with tempfile.TemporaryDirectory() as tmp:
        prefix = Path(tmp) / "quote_page"
        image_paths = _render_pages(original, prefix)
        if not image_paths:
            raise RuntimeError("No se pudieron renderizar las paginas del PDF.")

        rendered_pages = []
        for page_index, image_path in enumerate(image_paths):
            image = Image.open(image_path).convert("RGB")
            page = pages[min(page_index, len(pages) - 1)]
            scale_x = image.width / page["width"] if page["width"] else 1
            scale_y = image.height / page["height"] if page["height"] else 1
            draw = ImageDraw.Draw(image)
            for x0, y0, x1, y1 in _collect_redactions(page):
                draw.rounded_rectangle(
                    [
                        int(x0 * scale_x),
                        int(y0 * scale_y),
                        int(x1 * scale_x),
                        int(y1 * scale_y),
                    ],
                    radius=3,
                    fill=(255, 255, 255),
                )
            rendered_pages.append(image)

        rendered_pages[0].save(
            output,
            "PDF",
            save_all=True,
            append_images=rendered_pages[1:],
            resolution=144,
        )

    return output
