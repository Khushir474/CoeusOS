"""Turn uploaded files and pasted links into plain text for the brief."""
import csv
import io
import pathlib

import httpx
import trafilatura

MAX_CHARS_PER_INPUT = 40_000


def file_text(path: pathlib.Path) -> str:
    ext = path.suffix.lower()
    if ext == ".pdf":
        from pypdf import PdfReader
        return "\n".join((p.extract_text() or "") for p in PdfReader(path).pages)
    if ext == ".docx":
        import docx
        return "\n".join(p.text for p in docx.Document(path).paragraphs)
    if ext in (".xlsx", ".xlsm"):
        import openpyxl
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
        rows = []
        for ws in wb.worksheets:
            rows.append(f"# sheet: {ws.title}")
            rows += [",".join("" if c is None else str(c) for c in r) for r in ws.iter_rows(values_only=True)]
        return "\n".join(rows)
    if ext == ".csv":
        return "\n".join(",".join(r) for r in csv.reader(io.StringIO(path.read_text(errors="replace"))))
    if ext in (".txt", ".md", ".html", ".htm", ".json"):
        return path.read_text(errors="replace")
    if ext in (".png", ".jpg", ".jpeg", ".webp"):
        return ""  # images are passed by path to models that read images; no text to extract
    raise ValueError(f"unsupported file type: {ext}")


async def fetch_page(client: httpx.AsyncClient, url: str) -> dict:
    """Fetch a URL and extract readable text. Never raises: returns status + error instead."""
    try:
        r = await client.get(url, follow_redirects=True, timeout=20)
    except Exception as e:
        return {"url": url, "status": "unreachable", "error": type(e).__name__, "text": ""}
    if r.status_code >= 400:
        return {"url": url, "status": "http_error", "error": str(r.status_code), "text": ""}
    return page_record(url, str(r.url), r.text)


def page_record(url, final_url, html, fallback_text=""):
    text = trafilatura.extract(html, include_comments=False, include_tables=True) or fallback_text
    meta = trafilatura.extract_metadata(html)
    return {"url": url, "final_url": final_url, "status": "ok", "text": text,
            "title": getattr(meta, "title", None), "publisher": getattr(meta, "sitename", None),
            "date": getattr(meta, "date", None)}


HEADERS = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
                         "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"}


def client():
    return httpx.AsyncClient(headers=HEADERS)


def clip(text, n=MAX_CHARS_PER_INPUT):
    return text if len(text) <= n else text[:n] + f"\n[... truncated, {len(text) - n} more characters]"
