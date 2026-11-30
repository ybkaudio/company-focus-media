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
import json, sys, html, datetime, pathlib
from PIL import Image

ROOT = pathlib.Path(__file__).resolve().parent.parent
SITE = ROOT / "out" / "preview" / "site"
TPL = ROOT / "publisher" / "preview_page.html"


def build(stems):
    eps = []
    for stem in stems:
        ep = json.loads((ROOT / "episodes" / f"{stem}.json").read_text())
        src = ROOT / "out" / "preview" / stem
        (SITE / "img" / stem).mkdir(parents=True, exist_ok=True)
        slides = []
        for i, s in enumerate(ep["slides"], 1):
            f = src / f"{i:02d}.png"
            if not f.exists():
                continue
            im = Image.open(f).convert("RGB")
            im.thumbnail((720, 900))
            im.save(SITE / "img" / stem / f"{i:02d}.jpg", quality=82, optimize=True)
            label = "표지" if i == 1 else s.get("index", f"{i - 1:02d}")
            slides.append({"n": i, "label": label, "title": (s.get("title") or "").replace("\n", " / "),
                           "src": f"img/{stem}/{i:02d}.jpg"})
        cover = None
        if (src / "cover-bg.png").exists() and (src / "cover.json").exists():   # 고른 제목을 표지에 실시간으로 얹기(render --preview가 만듦)
            im = Image.open(src / "cover-bg.png").convert("RGB")
            im.thumbnail((720, 900))
            im.save(SITE / "img" / stem / "cover-bg.jpg", quality=82, optimize=True)
            cover = {**json.loads((src / "cover.json").read_text()), "bg": f"img/{stem}/cover-bg.jpg"}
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
            "cover": cover,
        })
    now = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9)))
    data = {"date": now.strftime("%m/%d"), "updated": now.strftime("%m/%d %H:%M"), "episodes": eps}
    out = TPL.read_text().replace("__DATA__", json.dumps(data, ensure_ascii=False).replace("<", "\\u003c"))
    (SITE / "index.html").write_text(out)
    print(SITE / "index.html", sum(len(e["slides"]) for e in eps), "장")


if __name__ == "__main__":
    build(sys.argv[1:])
