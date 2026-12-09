#!/usr/bin/env python3
"""Preview the real Anki renderer with a minimal browser audio bridge.

This development harness is not an Anki client and is not a mobile-device test.
It keeps the card HTML, CSS, and JS, adding only Anki's missing page container,
local font paths, and replay-button support for native AV placeholders.
"""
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--word", default="環境")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "build/preview")
    args = parser.parse_args()
    out = args.output_dir.resolve()
    out.mkdir(parents=True, exist_ok=True)
    notes = load_notes(ROOT / "deck-source/notes.json", load_schema())["notes"]
    row = next(n for n in notes if n["fields"]["VocabKanji"] == args.word)
    schema = load_schema()
    with tempfile.TemporaryDirectory(prefix="eju-browser-preview-") as tmp:
        col = Collection(str(Path(tmp) / "collection.anki2"))
        try:
            model = create_model_and_decks(col, schema, read_templates(schema))
            add_rows(col, model, schema, [row], reverse=True)
            fields = dict(row["fields"], Alt2="1")
            renders = [validate_render(col.get_card(cid), fields) for cid in col.find_cards("")]
            write_native_renders(out / "native", renders, fields, ROOT / "build/media", schema)
        finally:
            col.close()
    shutil.copytree(out / "native/media", out / "media", dirs_exist_ok=True)
    manifest = json.loads((out / "native/render-manifest.json").read_text())
    bridge = """<script>
      window.previewPlay = function(name) {
        document.querySelectorAll('audio').forEach(a => a.pause());
        const audio = document.createElement('audio');
        audio.src = 'media/' + encodeURIComponent(name); audio.hidden = true;
        document.body.append(audio); audio.play().catch(() => {});
      };
    </script>"""
    for record in manifest["files"]:
        for side in ("front", "back"):
            source = (out / "native" / record[side]).read_text()
            for font in schema["static_media"]:
                source = source.replace("url('" + font + "')", "url('media/" + font + "')")
            audio_names = record[side + "_audio"]
            def sound(match):
                filename = audio_names[int(match[1])]
                js = html.escape("previewPlay(" + json.dumps(filename, ensure_ascii=False) + "); return false;", quote=True)
                return '<a class="replay-button" href="#" aria-label="播放音频" onclick="' + js + '"><svg viewBox="0 0 64 64"><circle cx="32" cy="32" r="29"/><path d="M56.502,32.301l-37.502,20.101l0.329,-40.804l37.173,20.703Z"/></svg></a>'
            source = re.sub(r"\[anki:play:[qa]:(\d+)\]", sound, source)
            filename = record["direction"] + "-" + side + ".html"
            document = '<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>EJU card preview</title></head><body class="card">' + bridge + '<div id="qa">' + source + '</div></body></html>'
            (out / filename).write_text(document, encoding="utf-8")
    index = """<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><title>EJU Anki 卡面预览</title>
    <style>body{margin:24px;background:#e9e8e3;color:#242823;font:15px/1.7 system-ui,sans-serif}h1{font-size:22px}p{color:#5d635c}main{display:flex;gap:20px;align-items:flex-start;flex-wrap:wrap}section{width:375px}h2{font-size:14px;font-weight:500}iframe{width:375px;height:850px;border:1px solid #d7d6d1;background:#fff;border-radius:3px}a{color:inherit}</style></head><body>
    <h1>anki-eju-decks · 原生卡面预览</h1><p>示例：環境。卡面由 Anki 官方核心直接渲染；浏览器仅补充页面容器和音频按钮。此预览不等同于手机实机测试。</p>
    <main><section><h2>日 → 中 · 正面</h2><iframe title="日中正面" src="jp-front.html"></iframe></section>
    <section><h2>日 → 中 · 背面</h2><iframe title="日中背面" src="jp-back.html"></iframe></section>
    <section><h2>中 → 日 · 背面</h2><iframe title="中日背面" src="cn-back.html"></iframe></section></main></body></html>"""
    (out / "index.html").write_text(index.replace("示例：環境", "示例：" + html.escape(args.word)), encoding="utf-8")
    print(out / "index.html")


if __name__ == "__main__":
    main()
