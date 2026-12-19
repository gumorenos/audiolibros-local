from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
from pathlib import Path
import fitz


def _lang_code(lang: str) -> str:
    return {"es": "spa", "en": "eng"}.get(lang, "eng")


def _run_tesseract_image(img_path: Path, out_base: Path, tess_lang: str) -> str:
    cmd = ["tesseract", str(img_path), str(out_base), "-l", tess_lang]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    txt_path = out_base.with_suffix(".txt")
    return txt_path.read_text(encoding="utf-8") if txt_path.exists() else ""


def ocr_probe_pdf(path: Path, lang: str = "es", pages: list[int] | None = None, dpi: int = 200) -> dict:
    if shutil.which("tesseract") is None:
        raise RuntimeError("tesseract is not installed")

    doc = fitz.open(path)
    total_pages = len(doc)
    selected = pages or list(range(5, min(total_pages, 10) + 1))
    selected = [p for p in selected if 1 <= p <= total_pages]
    tess_lang = _lang_code(lang)
    results = []

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        for page_no in selected:
            page = doc[page_no - 1]
            pix = page.get_pixmap(dpi=dpi)
            img_path = tmp / f"probe_{page_no:04d}.png"
            out_base = tmp / f"probe_{page_no:04d}"
            pix.save(str(img_path))
            text = _run_tesseract_image(img_path, out_base, tess_lang)
            results.append(
                {
                    "page": page_no,
                    "char_count": len(text.strip()),
                    "preview": text[:300].replace("\n", " ").strip(),
                }
            )

    usable_pages = sum(1 for item in results if item["char_count"] >= 80)
    avg_chars = int(sum(item["char_count"] for item in results) / len(results)) if results else 0
    return {
        "total_pages": total_pages,
        "sampled_pages": selected,
        "usable_pages": usable_pages,
        "avg_chars": avg_chars,
        "results": results,
        "looks_usable": usable_pages >= max(1, len(results) // 2),
    }


def ocr_pdf(
    path: Path,
    lang: str = "es",
    batch_size: int = 10,
    start_page: int = 1,
    end_page: int | None = None,
    progress_path: Path | None = None,
    output_dir: Path | None = None,
    resume: bool = True,
    dpi: int = 200,
) -> list[str]:
    if shutil.which("tesseract") is None:
        raise RuntimeError("tesseract is not installed")

    doc = fitz.open(path)
    total_pages = len(doc)
    last_page = end_page or total_pages
    tess_lang = _lang_code(lang)
    results: list[str] = [""] * total_pages

    if progress_path:
        progress_path.parent.mkdir(parents=True, exist_ok=True)
    if output_dir:
        output_dir.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        for batch_start in range(start_page, last_page + 1, batch_size):
            batch_end = min(batch_start + batch_size - 1, last_page)
            for page_no in range(batch_start, batch_end + 1):
                page_txt = output_dir / f"page_{page_no:04d}.txt" if output_dir else None
                if resume and page_txt and page_txt.exists():
                    text = page_txt.read_text(encoding="utf-8")
                else:
                    page = doc[page_no - 1]
                    pix = page.get_pixmap(dpi=dpi)
                    img_path = tmp / f"page_{page_no:04d}.png"
                    out_base = tmp / f"page_{page_no:04d}"
                    pix.save(str(img_path))
                    text = _run_tesseract_image(img_path, out_base, tess_lang)
                    if page_txt:
                        page_txt.write_text(text, encoding="utf-8")
                results[page_no - 1] = text
            if progress_path:
                progress_path.write_text(
                    json.dumps(
                        {
                            "source": str(path),
                            "total_pages": total_pages,
                            "start_page": start_page,
                            "end_page": last_page,
                            "batch_size": batch_size,
                            "done_pages": batch_end,
                            "remaining_pages": max(0, last_page - batch_end),
                            "status": "running" if batch_end < last_page else "done",
                            "output_dir": str(output_dir) if output_dir else None,
                            "resume": resume,
                        },
                        ensure_ascii=False,
                        indent=2,
                    ),
                    encoding="utf-8",
                )
    return results[start_page - 1:last_page]
