#!/usr/bin/env python3
"""Preview the real Anki renderer with a minimal browser audio bridge.

This development harness is not an Anki client and is not a mobile-device test.
It keeps the card HTML, CSS, and JS, adding only Anki's missing page container,
local font paths, and replay-button support for native AV placeholders.
"""
from __future__ import annotations

import argparse
import html
import json
from pathlib import Path
import re
import shutil
import tempfile

from anki.collection import Collection
from build_deck import ROOT, add_rows, create_model_and_decks, load_schema, load_notes, read_templates
from verify_deck import validate_render, write_native_renders


BRIDGE = """<script>
  window.previewPlay = function(name) {
    document.querySelectorAll('audio').forEach(a => a.pause());
    const audio = document.createElement('audio');
    audio.src = 'media/' + encodeURIComponent(name); audio.hidden = true;
    document.body.append(audio); audio.play().catch(() => {});
  };
</script>"""


def render_word_variants(word: str, slug: str, row: dict, schema: dict, templates: dict, out: Path) -> list[dict]:
    native_dir = out / "native" / slug
    with tempfile.TemporaryDirectory(prefix="eju-browser-preview-") as tmp:
        col = Collection(str(Path(tmp) / "collection.anki2"))
        try:
            model = create_model_and_decks(col, schema, templates)
            add_rows(col, model, schema, [row], reverse=True)
            fields = dict(row["fields"], Alt2="1")
            renders = [validate_render(col.get_card(cid), fields) for cid in col.find_cards("")]
            write_native_renders(native_dir, renders, fields, ROOT / "build/media", schema)
        finally:
            col.close()
    shutil.copytree(native_dir / "media", out / "media", dirs_exist_ok=True)
    manifest = json.loads((native_dir / "render-manifest.json").read_text(encoding="utf-8"))
    pages = []
    for record in manifest["files"]:
        for side in ("front", "back"):
            source = (native_dir / record[side]).read_text(encoding="utf-8")
            for font in schema["static_media"]:
                source = source.replace("url('" + font + "')", "url('media/" + font + "')")
            audio_names = record[side + "_audio"]

            def sound(match):
                filename = audio_names[int(match[1])]
                js = html.escape("previewPlay(" + json.dumps(filename, ensure_ascii=False) + "); return false;", quote=True)
                return (
                    '<a class="replay-button" href="#" aria-label="播放音频" onclick="' + js + '">'
                    '<svg viewBox="0 0 64 64"><circle cx="32" cy="32" r="29"/>'
                    '<path d="M56.502,32.301l-37.502,20.101l0.329,-40.804l37.173,20.703Z"/></svg></a>'
                )

            source = re.sub(r"\[anki:play:[qa]:(\d+)\]", sound, source)
            for variant, html_cls, body_cls, transform in (
                ("light", "", "card", lambda s: s),
                ("dark", ' class="night-mode"', "card nightMode", lambda s: s),
                ("tc", "", "card", lambda s: s.replace("lang: 'zh-Hans'", "lang: 'zh-Hant'")),
            ):
                suffix = "" if variant == "light" else f"-{variant}"
                filename = f"{slug}-{record['direction']}-{side}{suffix}.html"
                body = transform(source)
                document = (
                    f'<!doctype html><html{html_cls}><head><meta charset="utf-8">'
                    '<meta name="viewport" content="width=device-width,initial-scale=1">'
                    f"<title>{html.escape(word)} · EJU card preview</title></head>"
                    f'<body class="{body_cls}">{BRIDGE}<div id="qa">{body}</div></body></html>'
                )
                (out / filename).write_text(document, encoding="utf-8")
            pages.append({"word": word, "slug": slug, "direction": record["direction"], "side": side})
    return pages


def write_gallery_page(out: Path, filename: str, title: str, subtitle: str, words: list[tuple[str, str]], variant: str) -> None:
    dark = variant == "dark"
    suffix = "" if variant == "light" else f"-{variant}"
    bg = "#1e1f22" if dark else "#f2f1ec"
    fg = "#e5e7eb" if dark else "#1f2937"
    sub = "#9ca3af" if dark else "#5d635c"
    border = "#3c3f44" if dark else "#d7d6d1"
    card_bg = "#2c2c2c" if dark else "#fffaf0"
    sections = []
    for word, slug in words:
        cards = []
        for label, d, s in (("日 → 中 · 正面", "jp", "front"), ("日 → 中 · 背面", "jp", "back"), ("中 → 日 · 背面", "cn", "back")):
            src = f"{slug}-{d}-{s}{suffix}.html"
            cards.append(
                f'<div class="panel"><h3>{html.escape(word)} · {label}</h3>'
                f'<iframe title="{html.escape(word)} {label}" src="{src}"></iframe></div>'
            )
        sections.append(f'<section class="word-row">{"".join(cards)}</section>')
    page = f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><title>{html.escape(title)}</title>
<style>
body{{margin:24px;background:{bg};color:{fg};font:15px/1.6 system-ui,-apple-system,sans-serif}}
header{{max-width:1185px;margin:0 auto 20px;display:flex;justify-content:space-between;align-items:baseline;flex-wrap:wrap;gap:12px}}
h1{{font-size:20px;margin:0}}p{{margin:4px 0 0;color:{sub};font-size:13px}}
nav{{display:flex;gap:12px;font-size:13px}}nav a{{color:{fg};text-decoration:underline}}
.word-row{{max-width:1185px;margin:0 auto 28px;display:flex;gap:20px;flex-wrap:wrap}}
.panel{{width:375px}}h3{{font-size:13px;font-weight:500;margin:0 0 8px;color:{sub}}}
iframe{{width:375px;height:760px;border:1px solid {border};background:{card_bg};border-radius:8px;display:block}}
</style></head><body>
<header><div><h1>{html.escape(title)}</h1><p>{html.escape(subtitle)}</p></div>
<nav><a href="index.html">浅色模式</a><a href="index-dark.html">暗色模式</a><a href="index-tc.html">繁體中文</a><a href="showcase-light.html">README 浅色图</a><a href="showcase-dark.html">README 暗色图</a></nav></header>
{''.join(sections)}</body></html>"""
    (out / filename).write_text(page, encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--word", help="Single word compatibility mode")
    parser.add_argument("--words", default="心理学,環境,ゼミ,言う", help="Comma-separated words for multi-card gallery")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "build/preview")
    args = parser.parse_args()
    out = args.output_dir.resolve()
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True, exist_ok=True)
    schema = load_schema()
    templates = read_templates(schema)
    notes = load_notes(ROOT / "deck-source/notes.json", schema)["notes"]
    word_list = [args.word] if args.word else [w.strip() for w in args.words.split(",") if w.strip()]
    rendered_words = []
    for idx, word in enumerate(word_list, 1):
        row = next((n for n in notes if n["fields"]["VocabKanji"] == word), None)
        if row is None:
            raise ValueError(f"Word not found in notes.json: {word}")
        slug = f"w{idx}"
        render_word_variants(word, slug, row, schema, templates, out)
        rendered_words.append((word, slug))
        if idx == 1:
            for d in ("jp", "cn"):
                for s in ("front", "back"):
                    src = out / f"{slug}-{d}-{s}.html"
                    if src.exists():
                        shutil.copyfile(src, out / f"{d}-{s}.html")

    desc = "由 Anki 官方核心直接渲染的原生卡面（375px 移动端宽度）。"
    write_gallery_page(out, "index.html", "anki-eju-decks · 原生卡面预览（浅色 / 简体）", desc, rendered_words, "light")
    write_gallery_page(out, "index-dark.html", "anki-eju-decks · 原生卡面预览（暗色 / 简体）", desc, rendered_words, "dark")
    write_gallery_page(out, "index-tc.html", "anki-eju-decks · 原生卡面預覽（淺色 / 繁體）", desc, rendered_words, "tc")

    showcase_words = rendered_words[:1]
    write_gallery_page(out, "showcase-light.html", "anki-eju-decks v26.12.10.1 · Light", "EJU 过去问高频词 · 浅色主题 · 375px 移动端视图", showcase_words, "light")
    write_gallery_page(out, "showcase-dark.html", "anki-eju-decks v26.12.10.1 · Dark", "EJU 过去问高频词 · 暗色主题 · 375px 移动端视图", showcase_words, "dark")
    print(out / "index.html")


if __name__ == "__main__":
    main()
