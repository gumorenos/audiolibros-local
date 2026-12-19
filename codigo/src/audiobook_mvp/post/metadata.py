from __future__ import annotations

import json
import re
import urllib.parse
import urllib.request
from pathlib import Path


def _fetch_json(url: str) -> dict | list:
    req = urllib.request.Request(url, headers={"User-Agent": "audiobook-mvp/0.1"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _extract_isbn(text: str) -> str | None:
    m = re.search(r'ISBN\s*[:：]?\s*([0-9Xx\-]{10,20})', text)
    if not m:
        return None
    return re.sub(r'[^0-9Xx]', '', m.group(1))


def query_openlibrary(title: str, author: str | None = None, isbn: str | None = None) -> dict:
    if isbn:
        url = f"https://openlibrary.org/api/books?bibkeys=ISBN:{isbn}&format=json&jscmd=data"
        data = _fetch_json(url)
        item = data.get(f"ISBN:{isbn}", {}) if isinstance(data, dict) else {}
        if item:
            return {
                "source": "openlibrary",
                "title": item.get("title"),
                "authors": [a.get("name") for a in item.get("authors", [])],
                "publish_date": item.get("publish_date"),
                "cover": (item.get("cover") or {}).get("large") or (item.get("cover") or {}).get("medium"),
                "raw": item,
            }
    q = title if not author else f"{title} {author}"
    url = f"https://openlibrary.org/search.json?title={urllib.parse.quote(title)}&author={urllib.parse.quote(author or '')}&limit=1"
    data = _fetch_json(url)
    docs = data.get("docs", []) if isinstance(data, dict) else []
    if docs:
        doc = docs[0]
        cover = f"https://covers.openlibrary.org/b/id/{doc['cover_i']}-L.jpg" if doc.get("cover_i") else None
        return {
            "source": "openlibrary",
            "title": doc.get("title"),
            "authors": doc.get("author_name", []),
            "publish_year": doc.get("first_publish_year"),
            "cover": cover,
            "isbn": (doc.get("isbn") or [None])[0],
            "raw": doc,
        }
    return {"source": "openlibrary", "error": f"No match for {q}"}


def query_google_books(title: str, author: str | None = None) -> dict:
    q = f"intitle:{title}"
    if author:
        q += f"+inauthor:{author}"
    url = f"https://www.googleapis.com/books/v1/volumes?q={urllib.parse.quote(q)}&maxResults=1"
    data = _fetch_json(url)
    items = data.get("items", []) if isinstance(data, dict) else []
    if items:
        info = items[0].get("volumeInfo", {})
        return {
            "source": "google_books",
            "title": info.get("title"),
            "authors": info.get("authors", []),
            "publishedDate": info.get("publishedDate"),
            "publisher": info.get("publisher"),
            "categories": info.get("categories", []),
            "cover": (info.get("imageLinks") or {}).get("thumbnail"),
            "raw": info,
        }
    return {"source": "google_books", "error": f"No match for {title}"}


def enrich_metadata(work_dir: Path) -> dict:
    manifest = json.loads((work_dir / "manifest.json").read_text(encoding="utf-8"))
    clean_text_path = work_dir / "clean.txt"
    clean_text = clean_text_path.read_text(encoding="utf-8")[:5000] if clean_text_path.exists() else ""
    isbn = _extract_isbn(clean_text)
    title = manifest.get("title") or work_dir.name
    author = manifest.get("author")

    openlibrary = query_openlibrary(title=title, author=author, isbn=isbn)
    google_books = query_google_books(title=title, author=author)
    result = {
        "local": {
            "title": title,
            "author": author,
            "lang": manifest.get("lang"),
            "isbn": isbn,
        },
        "openlibrary": openlibrary,
        "google_books": google_books,
    }
    out = work_dir / "metadata_enrichment.json"
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return result
