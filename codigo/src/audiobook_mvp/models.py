from __future__ import annotations

from pathlib import Path
from typing import Any, Literal
from pydantic import BaseModel, Field

Lang = Literal["es", "en"]
SourceType = Literal["pdf", "epub", "txt"]


class RawBlock(BaseModel):
    id: str
    text: str
    meta: dict[str, Any] = Field(default_factory=dict)


class ExtractionResult(BaseModel):
    source_path: str
    source_type: SourceType
    title: str = "Unknown"
    author: str = "Unknown"
    lang: Lang
    raw_blocks: list[RawBlock] = Field(default_factory=list)
    source_meta: dict[str, Any] = Field(default_factory=dict)


class Chapter(BaseModel):
    id: str
    title: str
    text: str


class StructuredBook(BaseModel):
    source_path: str
    title: str
    author: str
    lang: Lang
    chapters: list[Chapter] = Field(default_factory=list)


class Segment(BaseModel):
    id: str
    chapter_id: str
    text: str
    char_count: int
    lang: Lang = "es"
    heading: bool = False   # título de capítulo
    para_end: bool = True   # último trozo de su párrafo (pausa larga detrás)


class Manifest(BaseModel):
    book_id: str
    title: str
    author: str
    lang: Lang
    engine_target: str
    voice: str
    segments: list[dict[str, Any]] = Field(default_factory=list)


class BuildPaths(BaseModel):
    book_slug: str
    work_dir: Path
    segments_dir: Path
