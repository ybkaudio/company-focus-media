"""9장 매일 프리뷰 페이지 만들기.

  python3 publisher/preview_page.py <stem> [<stem> ...]

먼저 편마다:
  doc2episode.py <문서> "<탭>" <stem> --apply --preview
  render.py --preview episodes/<stem>.json        → out/preview/<stem>/NN.png, warnings.txt
  out/preview/<stem>/titles.json                    ← 표지 제목 추천 5개(6장, 학습자료 먼저)
  out/preview/<stem>/recs.json, fixed.json          ← 결정이 필요한 수정 [{id,text,detail}], 알아서 고친 것 [문장]
그다음 이 스크립트 → out/preview/site/index.html + img/ → Artifact로 같은 file_path에 다시 게시(주소 고정).
피드백은 페이지의 db 컬렉션 'feedback'(stem, slide, text, at). 10장 '코멘트할 때'대로 처리.
"""
import re, shutil, json, sys, html, datetime, pathlib
from PIL import Image

ROOT = pathlib.Path(__file__).resolve().parent.parent
SITE = ROOT / "out" / "preview" / "site"
TPL = ROOT / "publisher" / "preview_page.html"


def default_frame(s, iw, ih):
    """render.py가 photo_frame 없이 놓는 자리(편집 시작점). 가로로 긴 사진 = 폭 맞춰 위, 아니면 꽉 채우고 가운데 위."""
    if s.get("photo_frame"):
        return s["photo_frame"]
    if iw / ih >= 1.0 and not s.get("bgsize") and not s.get("photo_fade"):
        return {"x": 0, "y": 0, "w": 1080, "h": round(1080 * ih / iw, 1), "cl": 0, "ct": 0, "cr": 0, "cb": 0}
    k = max(1080 / iw, 1350 / ih)
    w, h = iw * k, ih * k
    return {"x": round((1080 - w) / 2, 1), "y": 0, "w": round(w, 1), "h": round(h, 1), "cl": 0, "ct": 0, "cr": 0, "cb": 0}


def photo_layer(ep, s, i, stem, src):
    """사진 편집용: 원본 사진(줄임) + 사진 뺀 글자 층(render --preview의 fg/NN.png) + 시작 틀."""
    fg = src / "fg" / f"{i:02d}.png"
    if not fg.exists():
        return {}
    ph = s.get("photo") or ""
    pp = ROOT / "episodes" / ph if ph else None
    if not pp or not pp.exists():
        cand = ROOT / "episodes" / stem / "photos" / f"{i:02d}.jpg"
        pp = cand if cand.exists() else None
    (SITE / "img" / stem / "fg").mkdir(parents=True, exist_ok=True)
    f = Image.open(fg)
    f.thumbnail((720, 900))
    f.save(SITE / "img" / stem / "fg" / f"{i:02d}.png", optimize=True)
    d = {"fg": f"img/{stem}/fg/{i:02d}.png"}
    if pp:
        (SITE / "img" / stem / "p").mkdir(parents=True, exist_ok=True)
        im = Image.open(pp).convert("RGB")
        iw, ih = im.size
        im.thumbnail((1400, 1400))
        im.save(SITE / "img" / stem / "p" / f"{i:02d}.jpg", quality=84, optimize=True)
        d.update({"photo": f"img/{stem}/p/{i:02d}.jpg", "frame0": default_frame(s, iw, ih)})
    return d


def render_css():
    """render.py의 장 CSS를 페이지의 .sl 안으로 한정(같은 글꼴 파일·같은 규칙 → 렌더와 같은 글자)."""
    src = (ROOT / "render.py").read_text()
    css = re.search(r'CSS = """(.*?)"""', src, re.S).group(1)
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    out = []
    for sel, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
        parts = []
        for x in sel.split(","):
            x = x.strip()
            if not x or x in ("html", "body", ".s"):
                continue
            if x.startswith(".cover"):
                parts.append(".sl" + x)
            elif x == "*":
                parts.append(".sl *")
            else:
                parts.append(".sl " + x)
        if parts:
            out.append(",".join(parts) + "{" + body.strip() + "}")
    return "\n".join(out)


def final_caption(ep):
    sys.path.insert(0, str(ROOT))
    import render
    try:
        return render.final_caption(ep)
    except Exception:
        return ep.get("caption") or ""


CHUNK = 6   # 12/02: 게시 파일 수 한도(한 판 511개) → 장 그림·글자 층을 6장씩 세로로 이어 붙인 묶음 그림으로(편마다 장 수 + 몇 개)


def sprites(stem, slides):
    """img/<stem>/NN.jpg·fg/NN.png를 묶음 그림 s<k>.jpg·f<k>.png로 합치고 낱장 파일은 지움. 장 데이터에 위치(sp/spk/spn, fs/fsk/fsn)를 적음."""
    d = SITE / "img" / stem
    for kind, ext, key in (("", "jpg", "sp"), ("fg/", "png", "fs")):
        items = [(s, d / f"{kind}{s['n']:02d}.{ext}") for s in slides if (d / f"{kind}{s['n']:02d}.{ext}").exists()]
        for c in range(0, len(items), CHUNK):
            part = items[c:c + CHUNK]
            ims = [Image.open(f) for _, f in part]
            w, h = ims[0].size
            sheet = Image.new("RGB" if ext == "jpg" else "RGBA", (w, h * len(ims)))
            for k, im in enumerate(ims):
                sheet.paste(im.resize((w, h)), (0, k * h))
            name = f"{'s' if ext == 'jpg' else 'f'}{c // CHUNK + 1}.{ext}"
            if ext == "jpg":
                sheet.save(d / name, quality=82, optimize=True)
            else:
                sheet.save(d / name, optimize=True)
            for k, (s, f) in enumerate(part):
                s[key], s[key + "k"], s[key + "n"] = f"img/{stem}/{name}", k, len(part)
                s.pop("src" if ext == "jpg" else "fg", None)
                f.unlink()


def build(stems):
    eps = []
    for stem in stems:
        ep = json.loads((ROOT / "episodes" / f"{stem}.json").read_text())
        src = ROOT / "out" / "preview" / stem
        (SITE / "img" / stem).mkdir(parents=True, exist_ok=True)
        slides = []
        lay = json.loads((src / "layers.json").read_text()) if (src / "layers.json").exists() else {"accent": ep.get("accent", "#1f6fb2"), "slides": {}}
        for i, s in enumerate(ep["slides"], 1):
            f = src / f"{i:02d}.png"
            if not f.exists():
                continue
            im = Image.open(f).convert("RGB")
            im.thumbnail((720, 900))
            im.save(SITE / "img" / stem / f"{i:02d}.jpg", quality=82, optimize=True)
            label = "표지" if i == 1 else s.get("index", f"{i - 1:02d}")
            d = {"n": i, "label": label, "title": (s.get("title") or "").replace("\n", " / "), "src": f"img/{stem}/{i:02d}.jpg"}
            d.update(photo_layer(ep, s, i, stem, src))
            if d.get("fg") and lay["slides"].get(f"{i:02d}"):
                d["layer"] = lay["slides"][f"{i:02d}"]
                d["title_raw"] = s.get("title") or ""
                b = s.get("points") if s.get("type") == "outro" else s.get("body")
                if i > 1 and b:   # 본문: 마무리 = 줄마다 한 항목, 짧은 줄 본문 = 줄바꿈, 긴 문장 본문 = 한 덩어리(render lines()와 같은 기준)
                    d["body_raw"] = "\n".join(b) if (s.get("type") == "outro" or s.get("body_lines") or not any(len(x) > 30 for x in b)) else " ".join(b)
                    d["body_kind"] = "points" if s.get("type") == "outro" else "p"
                d["index_raw"] = s.get("index") or ""
            slides.append(d)
        promo = None
        if (src / "promo.png").exists() and not ep.get("no_promo"):   # render --preview가 만든 고정 홍보 장(12/01 사용자)
            im = Image.open(src / "promo.png").convert("RGB"); im.thumbnail((720, 900))
            # 12/02: 게시 파일 수 한도(한 판 511개) 때문에 홍보 장은 파일 대신 페이지 안에 넣음
            import io, base64
            buf = io.BytesIO(); im.save(buf, "JPEG", quality=78, optimize=True)
            promo = "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()
        sprites(stem, slides)
        tf, wf = src / "titles.json", src / "warnings.txt"
        eps.append({
            "stem": stem,
            "name": ep.get("person_ko") or ep.get("person") or stem,
            "company": ep.get("company_ko") or ep.get("company") or "",
            "titles": json.loads(tf.read_text()) if tf.exists() else [],
            "warnings": [w for w in (wf.read_text().splitlines() if wf.exists() else []) if w.strip()],
            "recs": json.loads((src / "recs.json").read_text()) if (src / "recs.json").exists() else [],
            "fixed": json.loads((src / "fixed.json").read_text()) if (src / "fixed.json").exists() else [],
            "slides": slides,
            "promo": promo,
            "accent": lay["accent"],
            "caption": final_caption(ep),   # 게시되는 설명란 그대로(출처 뺌·질문 넣음, render.final_caption)
            "count": len(ep["slides"]) + (0 if ep.get("no_promo") else 1),   # 게시 장 수(홍보 장 포함). 게시는 장 수와 상관없이 Aside 자동 루틴(12/01)
        })
    now = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9)))
    data = {"date": now.strftime("%m/%d"), "updated": now.strftime("%m/%d %H:%M"), "episodes": eps}
    (SITE / "fonts").mkdir(parents=True, exist_ok=True)
    for ff in (ROOT / "publisher" / "fonts").glob("*.woff2"):
        shutil.copy(ff, SITE / "fonts" / ff.name)
    out = TPL.read_text().replace("__RENDERCSS__", render_css()).replace("__DATA__", json.dumps(data, ensure_ascii=False).replace("<", "\\u003c"))
    (SITE / "index.html").write_text(out)
    print(SITE / "index.html", sum(len(e["slides"]) for e in eps), "장")


if __name__ == "__main__":
    build(sys.argv[1:])
