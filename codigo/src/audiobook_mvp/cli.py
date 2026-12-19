from __future__ import annotations

import argparse
from pathlib import Path

import json
from audiobook_mvp.extract.ocr import ocr_probe_pdf
from audiobook_mvp.pipeline import build_workflow
from audiobook_mvp.post.assemble import assemble_chapters
from audiobook_mvp.post.audio import process_assembled
from audiobook_mvp.post.metadata import enrich_metadata
from audiobook_mvp.tts.alltalk import AllTalkClient, synthesize_manifest
from audiobook_mvp.tts.jobs import run_job, split_manifest_by_chapter


def main() -> None:
    parser = argparse.ArgumentParser(prog="audiobook-mvp")
    sub = parser.add_subparsers(dest="command", required=True)

    build = sub.add_parser("build")
    build.add_argument("source")
    build.add_argument("--lang", choices=["es", "en"], default=None)
    build.add_argument("--voice", default=None)
    build.add_argument("--work-root", default="data/work")
    build.add_argument("--ocr-batch-size", type=int, default=10)
    build.add_argument("--max-chars", type=int, default=300)

    speak = sub.add_parser("speak", help="sintetizar el libro con un motor y generar m4b/mp3")
    speak.add_argument("work_dir")
    speak.add_argument("--engine", default=None, help="ver `engines`")
    speak.add_argument("--voice", default=None)
    speak.add_argument("--voice-lang", choices=["es", "en"], default=None, help="aplicar --voice solo a este idioma")
    speak.add_argument("--format", choices=["m4b", "mp3", "both"], default="m4b")
    speak.add_argument("--retries", type=int, default=3)
    speak.add_argument("--chapters", default=None, help="ids de capítulo separados por coma (ch001,ch003); por defecto todos")

    sub.add_parser("engines", help="lista los motores configurados")

    probe = sub.add_parser("probe-ocr")
    probe.add_argument("source")
    probe.add_argument("--lang", choices=["es", "en"], default="es")
    probe.add_argument("--pages", default="5-10")

    tts = sub.add_parser("tts-alltalk")
    tts.add_argument("work_dir")
    tts.add_argument("--base-url", default="http://127.0.0.1:7851")
    tts.add_argument("--voice", required=True)
    tts.add_argument("--resume", action="store_true")
    tts.add_argument("--healthcheck", action="store_true")

    assemble = sub.add_parser("assemble")
    assemble.add_argument("work_dir")

    finalize = sub.add_parser("finalize-audio")
    finalize.add_argument("work_dir")

    jobs_split = sub.add_parser("jobs-split")
    jobs_split.add_argument("work_dir")

    jobs_run = sub.add_parser("jobs-run")
    jobs_run.add_argument("work_dir")
    jobs_run.add_argument("chapter_id")
    jobs_run.add_argument("--base-url", default="http://127.0.0.1:7851")
    jobs_run.add_argument("--voice", required=True)
    jobs_run.add_argument("--resume", action="store_true")

    enrich = sub.add_parser("enrich-metadata")
    enrich.add_argument("work_dir")

    args = parser.parse_args()

    if args.command == "build":
        source = Path(args.source)
        work_root = Path(args.work_root)
        extraction, structured, segments, manifest, paths = build_workflow(
            source,
            work_root,
            lang=args.lang,
            voice=args.voice,
            ocr_batch_size=args.ocr_batch_size,
            max_chars=args.max_chars,
        )
        print(f"source_type={extraction.source_type}")
        print(f"lang={structured.lang}")
        print(f"chapters={len(structured.chapters)}")
        print(f"segments={len(segments)}")
        print(f"manifest={paths.work_dir / 'manifest.json'}")
        if extraction.source_meta.get("ocr_probe"):
            probe = extraction.source_meta["ocr_probe"]
            print(f"ocr_probe_usable_pages={probe['usable_pages']}")
            print(f"ocr_probe_avg_chars={probe['avg_chars']}")
            print(f"ocr_output_dir={extraction.source_meta.get('ocr_output_dir')}")

    if args.command == "engines":
        from audiobook_mvp.tts.engines import load_config
        cfg = load_config()
        for name, spec in cfg["engines"].items():
            print(f"{name}{' (por defecto)' if name == cfg['engine']['default'] else ''}: {spec.get('voices') or spec.get('instruct') or ''}")

    if args.command == "speak":
        from audiobook_mvp.post.book import build_audiobook
        from audiobook_mvp.tts.engines import load_config, synthesize_book
        cfg = load_config()
        engine = args.engine or cfg["engine"]["default"]
        work_dir = Path(args.work_dir)
        chs = args.chapters.split(",") if args.chapters else None
        synthesize_book(work_dir, engine, cfg, voice=args.voice, retries=args.retries, voice_lang=args.voice_lang, chapters=chs)
        res = build_audiobook(work_dir, engine, cfg, formats=("m4b", "mp3") if args.format == "both" else (args.format,), chapters=chs)
        print(f"duracion_s={res['total_seconds']} capitulos={len(res['chapters'])} ganancia_db={res['gain_db']}")
        for f in res["files"]:
            print(f"archivo={f}")

    if args.command == "probe-ocr":
        source = Path(args.source)
        pages: list[int] = []
        for chunk in args.pages.split(','):
            chunk = chunk.strip()
            if '-' in chunk:
                start, end = chunk.split('-', 1)
                pages.extend(range(int(start), int(end) + 1))
            elif chunk:
                pages.append(int(chunk))
        result = ocr_probe_pdf(source, lang=args.lang, pages=pages)
        print(f"total_pages={result['total_pages']}")
        print(f"sampled_pages={result['sampled_pages']}")
        print(f"usable_pages={result['usable_pages']}")
        print(f"avg_chars={result['avg_chars']}")
        print(f"looks_usable={result['looks_usable']}")
        for item in result['results']:
            print(f"page={item['page']} chars={item['char_count']} preview={item['preview']}")

    if args.command == "tts-alltalk":
        work_dir = Path(args.work_dir)
        manifest = json.loads((work_dir / "manifest.json").read_text(encoding="utf-8"))
        if args.healthcheck:
            client = AllTalkClient(base_url=args.base_url, voice=args.voice)
            ok = client.healthcheck()
            print(f"healthcheck={ok}")
            if not ok:
                return
        result = synthesize_manifest(
            manifest=manifest,
            segments_dir=work_dir / "segments",
            output_dir=work_dir / "tts_alltalk",
            base_url=args.base_url,
            voice=args.voice,
            resume=args.resume,
        )
        result_path = work_dir / "tts_alltalk" / "result.json"
        result_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"generated_items={len(result['items'])}")
        print(f"result={result_path}")

    if args.command == "assemble":
        work_dir = Path(args.work_dir)
        result = assemble_chapters(work_dir)
        print(f"assembled_chapters={len(result['assembled'])}")
        print(f"assembled_index={work_dir / 'tts_alltalk' / 'assembled' / 'assembled.json'}")

    if args.command == "finalize-audio":
        work_dir = Path(args.work_dir)
        result = process_assembled(work_dir)
        print(f"final_audio_items={len(result['final_audio'])}")
        print(f"final_audio_index={work_dir / 'final_audio' / 'final_audio.json'}")

    if args.command == "jobs-split":
        work_dir = Path(args.work_dir)
        result = split_manifest_by_chapter(work_dir)
        print(f"jobs={len(result['jobs'])}")
        print(f"jobs_index={work_dir / 'jobs' / 'jobs_index.json'}")

    if args.command == "jobs-run":
        work_dir = Path(args.work_dir)
        result = run_job(work_dir, args.chapter_id, base_url=args.base_url, voice=args.voice, resume=args.resume)
        print(f"chapter_id={result['chapter_id']}")
        print(f"state={result['state']}")
        print(f"segments_done={result['segments_done']}")
        print(f"status={work_dir / 'jobs' / args.chapter_id / 'status.json'}")

    if args.command == "enrich-metadata":
        work_dir = Path(args.work_dir)
        result = enrich_metadata(work_dir)
        print(f"title={result['local']['title']}")
        print(f"metadata_enrichment={work_dir / 'metadata_enrichment.json'}")


if __name__ == "__main__":
    main()
