from __future__ import annotations

from audiobook_mvp.models import Manifest, Segment, StructuredBook


def build_manifest(book: StructuredBook, segments: list[Segment], voice: str, engine_target: str = "alltalk") -> Manifest:
    chapter_titles = {chapter.id: chapter.title for chapter in book.chapters}
    return Manifest(
        book_id=book.title.lower().replace(' ', '_'),
        title=book.title,
        author=book.author,
        lang=book.lang,
        engine_target=engine_target,
        voice=voice,
        segments=[
            {
                "id": s.id,
                "chapter_id": s.chapter_id,
                "char_count": s.char_count,
                "lang": s.lang,
                "heading": s.heading,
                "para_end": s.para_end,
                "chapter_title": chapter_titles.get(s.chapter_id, s.chapter_id),
                "text_file": f"segments/{s.id}.txt",
            }
            for s in segments
        ],
    )
