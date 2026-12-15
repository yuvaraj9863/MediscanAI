"""Hybrid PDF/image text extraction with page-by-page OCR fallback and diagnostics.

OCR pipeline (ported from the 4 Dec 2026 fixed reader, which proved itself
on clean, mixed and faint fixtures):
- Three preprocessing variants (enhanced grayscale, Otsu, adaptive local
  threshold) x page-segmentation modes, keeping the best-scoring result,
  so faint, coloured or thin-stroke text is not destroyed by a single
  hard binarization threshold. The adaptive variant is what rescues faint
  rows on a page that also has dark print.
- Pages are rendered at 5x: at lower zoom Tesseract drops decimal points
  ("1.4" becomes "14").
- Rotated pages are retried via OSD when almost nothing is recognised.

FIXED vs Aurora Pro 1 (2026-12-05):
- The old code did ``raise TesseractNotFoundError("long message")``.
  pytesseract's TesseractNotFoundError takes NO message argument, so when
  Tesseract was missing the app crashed with the confusing error
  ``TypeError: TesseractNotFoundError.__init__() takes 1 positional
  argument but 2 were given`` instead of telling the user to install
  Tesseract. This module now raises RuntimeError with a clear message.
- On Windows it also looks in the standard install folders
  (C:\\Program Files\\Tesseract-OCR\\tesseract.exe, etc.) before giving up,
  so a normal Tesseract install works even if it is not on PATH.
- pytesseract itself can raise TesseractNotFoundError from inside
  image_to_string; that is caught here and re-raised as the same clear
  RuntimeError instead of leaking out as a crash.
"""
import io
import os
import re
import shutil

import fitz
import pytesseract
from PIL import Image, ImageChops, ImageEnhance, ImageFilter, ImageOps
from pytesseract import TesseractNotFoundError

TESSERACT_HELP = (
    "Tesseract OCR is not installed or not found. "
    "Text PDFs still work without it. For scanned PDFs and photos, install "
    "Tesseract OCR for Windows from https://github.com/UB-Mannheim/tesseract/wiki "
    "(tick 'Add to PATH' during setup), then restart MediScan AI. "
    "Or set TESSERACT_CMD to the full path of tesseract.exe, e.g. "
    "C:\\Program Files\\Tesseract-OCR\\tesseract.exe"
)

_WINDOWS_TESSERACT_PATHS = (
    r"C:\Program Files\Tesseract-OCR\tesseract.exe",
    r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
)

_COMMON_TESSERACT_PATHS = (
    "/usr/bin/tesseract",
    "/usr/local/bin/tesseract",
    "/opt/homebrew/bin/tesseract",
)


def _find_tesseract():
    """Return a working tesseract path, or '' if none is found."""
    custom = os.environ.get("TESSERACT_CMD", "").strip()
    if custom and os.path.isfile(custom):
        return custom
    found = shutil.which("tesseract")
    if found:
        return found
    for candidate in _COMMON_TESSERACT_PATHS + _WINDOWS_TESSERACT_PATHS:
        if os.path.isfile(candidate):
            return candidate
    return ""


def configure_tesseract():
    path = _find_tesseract()
    if not path:
        raise RuntimeError(TESSERACT_HELP)
    pytesseract.pytesseract.tesseract_cmd = path
    try:
        pytesseract.get_tesseract_version()
    except Exception as exc:
        raise RuntimeError(
            "Tesseract was located but could not start. Check the installation and PATH."
        ) from exc


def _otsu_threshold(gray):
    """Otsu's threshold for a PIL grayscale image (pure Pillow, no numpy)."""
    hist = gray.histogram()
    total = sum(hist)
    if total == 0:
        return 128
    sum_all = sum(i * hist[i] for i in range(256))
    sum_bg = 0
    weight_bg = 0
    best_var = -1.0
    best_t = 128
    for t in range(256):
        weight_bg += hist[t]
        if weight_bg == 0:
            continue
        weight_fg = total - weight_bg
        if weight_fg == 0:
            break
        sum_bg += t * hist[t]
        mean_bg = sum_bg / weight_bg
        mean_fg = (sum_all - sum_bg) / weight_fg
        var_between = weight_bg * weight_fg * (mean_bg - mean_fg) ** 2
        if var_between > best_var:
            best_var = var_between
            best_t = t
    return best_t


def _prepare_variants(image):
    """Return [(label, PIL image)] preprocessing variants to OCR.

    1. "gray": enhanced grayscale, NO binarization - keeps faint, coloured
       and thin-stroke text that a fixed threshold would erase.
    2. "otsu": Otsu binarization computed from the image itself, so the
       threshold adapts to each document instead of a fixed 175.
    3. "adaptive": local-background threshold (blurred background minus the
       image). This is the variant that rescues faint rows on a page that
       also has dark print: global Otsu picks a threshold between the dark
       ink and the faint ink and erases the faint rows entirely.
    """
    image = ImageOps.exif_transpose(image).convert("RGB")
    if image.width < 2200:
        scale = min(2.5, 2200 / max(image.width, 1))
        image = image.resize(
            (int(image.width * scale), int(image.height * scale)),
            Image.Resampling.LANCZOS,
        )
    gray = ImageOps.autocontrast(ImageOps.grayscale(image))
    gray = ImageEnhance.Contrast(gray).enhance(1.4).filter(ImageFilter.SHARPEN)
    threshold = _otsu_threshold(gray)
    otsu = gray.point(lambda p: 0 if p <= threshold else 255)
    background = gray.filter(ImageFilter.GaussianBlur(25))
    darker_than_bg = ImageChops.subtract(background, gray)
    adaptive = darker_than_bg.point(lambda p: 0 if p > 25 else 255)
    return [("gray", gray), ("otsu", otsu), ("adaptive", adaptive)]


def _score(text):
    """Rough OCR quality: word-like tokens plus a bonus for digits.

    Lab reports are number-heavy, so a pass that finds more digits and
    complete words beats a longer but junky pass (e.g. sparse-text noise).
    """
    tokens = re.findall(r"[A-Za-z0-9]{2,}", text)
    digits = sum(ch.isdigit() for ch in text)
    return len(tokens) + 2 * digits


def _ocr_with_config(image, psm):
    try:
        return pytesseract.image_to_string(
            image, lang="eng", config=f"--oem 3 --psm {psm}"
        ).strip()
    except TesseractNotFoundError:
        raise RuntimeError(TESSERACT_HELP)
    except Exception:
        return ""


def _ocr(image):
    """OCR an image with several variants x PSM modes; keep the best result.

    Also retries rotated 90/180/270 degrees (via OSD) when the first passes
    yield almost nothing, which rescues sideways-scanned pages.
    """
    configure_tesseract()
    variants = _prepare_variants(image)
    best_text, best_score = "", -1

    def _try(variant, psm):
        nonlocal best_text, best_score
        text = _ocr_with_config(variant, psm)
        score = _score(text)
        if score > best_score:
            best_text, best_score = text, score

    # Phase 1: every variant with PSM 6 (the usual winner for clean scans).
    for _label, variant in variants:
        _try(variant, 6)
    # Phase 2: only while the result is weak, try the rescue PSMs.
    if best_score < 120:
        for _label, variant in variants:
            for psm in (3, 4, 11):
                _try(variant, psm)
    if best_score < 10:
        # Almost nothing recognised: the page may be rotated.
        try:
            osd = pytesseract.image_to_osd(variants[0][1])
            angle = int(re.search(r"Rotate:\s*(\d+)", osd).group(1))
        except Exception:
            angle = 0
        if angle:
            rotated = variants[0][1].rotate(-angle, expand=True)
            text = _ocr_with_config(rotated, 6)
            if _score(text) > best_score:
                best_text = text
    return best_text.strip()


def _merge_text(embedded, ocr_text):
    """Merge embedded PDF text with OCR text, dropping duplicate lines."""
    seen = set()
    lines = []

    def _norm(line):
        return re.sub(r"\s+", " ", line).strip().lower()

    for source in (embedded, ocr_text):
        for line in source.split("\n"):
            line = re.sub(r"[\t ]+", " ", line).strip()
            if not line:
                continue
            key = _norm(line)
            if key in seen:
                continue
            seen.add(key)
            lines.append(line)
    return "\n".join(lines)


def _page_has_images(page):
    try:
        return bool(page.get_images(full=True))
    except Exception:
        return False


def extract_document(file_bytes: bytes, filename: str):
    """Return (full_text, diagnostics). OCR every image-bearing or text-poor PDF page."""
    if not file_bytes:
        raise ValueError("The uploaded file is empty.")

    name = filename.lower()
    diagnostics = {"pages": 0, "ocr_pages": 0, "text_pages": 0, "characters": 0}

    if name.endswith(".pdf"):
        try:
            doc = fitz.open(stream=file_bytes, filetype="pdf")
        except Exception as exc:
            raise ValueError("The PDF could not be opened. It may be damaged or password-protected.") from exc

        page_texts = []
        diagnostics["pages"] = len(doc)
        for page_no, page in enumerate(doc, start=1):
            embedded = page.get_text("text", sort=True).strip()
            has_images = _page_has_images(page)
            # OCR pages that are scans, contain embedded page images, or have very little text.
            needs_ocr = has_images or len(re.sub(r"\s+", "", embedded)) < 80
            ocr_text = ""
            if needs_ocr:
                # 5x render: embedded table images are small on the page, and
                # at lower zoom Tesseract drops decimal points ("1.4" -> "14").
                pix = page.get_pixmap(matrix=fitz.Matrix(5.0, 5.0), alpha=False, colorspace=fitz.csRGB)
                page_image = Image.open(io.BytesIO(pix.tobytes("png")))
                ocr_text = _ocr(page_image)
                diagnostics["ocr_pages"] += 1
            if embedded:
                diagnostics["text_pages"] += 1

            # Retain both sources on image-bearing pages, de-duplicated:
            # text-layer extraction can omit scanned tables or annotations.
            if embedded and ocr_text:
                merged = _merge_text(embedded, ocr_text)
                page_texts.append(f"[PDF TEXT + OCR page {page_no}]\n{merged}")
            elif embedded:
                page_texts.append(f"[PDF TEXT page {page_no}]\n{embedded}")
            elif ocr_text:
                page_texts.append(f"[OCR TEXT page {page_no}]\n{ocr_text}")
            else:
                page_texts.append(f"[PAGE {page_no}: no readable text detected]")
        doc.close()
        result = "\n\n".join(page_texts).strip()
        if not result or not re.search(r"[A-Za-z0-9]", result):
            raise ValueError("No readable text was extracted. Use a clearer scan or a higher-resolution PDF.")
        diagnostics["characters"] = len(result)
        return result, diagnostics

    if name.endswith((".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".webp")):
        diagnostics["pages"] = 1
        diagnostics["ocr_pages"] = 1
        try:
            with Image.open(io.BytesIO(file_bytes)) as image:
                result = _ocr(image)
        except RuntimeError:
            raise
        except Exception as exc:
            raise ValueError(f"Could not read the uploaded image: {exc}") from exc
        if not result:
            raise ValueError("OCR found no readable text. Try a sharper, well-lit image showing the complete page.")
        diagnostics["characters"] = len(result)
        return result, diagnostics

    raise ValueError("Unsupported file type. Upload PDF, PNG, JPG, JPEG, TIFF, BMP or WEBP.")


def extract_text(file_bytes: bytes, filename: str) -> str:
    """Backward-compatible wrapper used by earlier versions of the app."""
    text, _ = extract_document(file_bytes, filename)
    return text
