#!/usr/bin/env python3
"""맥 편집 앱(macapp/)이 읽는 원고 데이터 만들기 → app/data/ (커밋·푸시하면 앱이 GitHub에서 읽음).

  python3 publisher/app_sync.py <stem> [<stem> ...]      # 이 편들만 앱 목록에 둠(목록 순서 = 인자 순서)

먼저 편마다 doc2episode.py ... --apply --preview 로 문서 → episodes/<stem>.json + photos/ 를 맞춰 둠(9장 매일 프리뷰와 같음).
쓰는 것:
  app/data/index.json         편 목록 {synced, episodes:[{stem,name,company,version}], promo}
  app/data/<stem>.json        {stem,name,company,version,ep,photos:{NN:{f,w,h}},files:{원래 경로: app 경로},titles,caption,count}
  app/data/<stem>/NN.jpg      장 사진(긴 변 1600px), 표지 로고 스티커 등
  app/data/promo/…            고정 홍보 장 사진
  app/data/render.css         render.py 장 CSS(.sl 안으로 한정) = 앱이 렌더와 같은 글자로 그림
version = episodes JSON 내용의 해시. 앱 편집(app/edits/<stem>.json)의 base_version과 다르면 그 사이 원고가 바뀐 것(apply_app.py가 충돌로 봄).
"""
import hashlib, json, pathlib, shutil, sys, datetime
from PIL import Image

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "publisher"))
OUT = ROOT / "app" / "data"


def ep_version(ep):
    return hashlib.sha1(json.dumps(ep, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:12]


def save_img(src, dst, long=1600):
    im = Image.open(src)
    if im.mode not in ("RGB", "L"):
        bg = Image.new("RGB", im.size, (0, 0, 0)); bg.paste(im.convert("RGBA"), mask=im.convert("RGBA").split()[3]); im = bg
    im = im.convert("RGB"); im.thumbnail((long, long))
    dst.parent.mkdir(parents=True, exist_ok=True); im.save(dst, quality=86, optimize=True)
    return im.size


def build(stem):
    import render
    epath = ROOT / "episodes" / f"{stem}.json"
    ep = json.loads(epath.read_text())
    d = OUT / stem
    if d.exists():
        shutil.rmtree(d)
    d.mkdir(parents=True)
    photos, files = {}, {}
    pdir = ROOT / "episodes" / stem / "photos"
    for i, s in enumerate(ep["slides"], 1):
        for ext in ("jpg", "jpeg", "png", "webp"):
            p = pdir / f"{i:02d}.{ext}"
            if p.exists():
                w, h = Image.open(p).size   # 원본 크기 비율(가로 사진 판단·틀 계산은 원본 비율 기준, 줄인 사진도 비율 같음)
                save_img(p, d / f"{i:02d}.jpg")
                photos[f"{i:02d}"] = {"f": f"{stem}/{i:02d}.jpg", "w": w, "h": h}
                break
        for key in ("sticker", "title_logo"):
            if s.get(key) and s[key].get("src"):
                src = ROOT / "episodes" / s[key]["src"]
                if src.exists():
                    dst = d / ("logo-" + pathlib.Path(s[key]["src"]).name)
                    dst = dst.with_suffix(".png")
                    Image.open(src).save(dst)
                    files[s[key]["src"]] = f"{stem}/{dst.name}"
    tf = ROOT / "out" / "preview" / stem / "titles.json"
    data = {
        "stem": stem,
        "name": ep.get("person_ko") or ep.get("person") or stem,
        "company": ep.get("company_ko") or ep.get("company") or "",
        "version": ep_version(ep),
        "ep": ep,
        "photos": photos,
        "files": files,
        "titles": json.loads(tf.read_text()) if tf.exists() else [],
        "caption": render.final_caption(ep),
        "count": len(ep["slides"]) + (0 if ep.get("no_promo") else 1),
    }
    (OUT / f"{stem}.json").write_text(json.dumps(data, ensure_ascii=False, indent=1))
    return {k: data[k] for k in ("stem", "name", "company", "version")}


def main(stems):
    from preview_page import render_css
    OUT.mkdir(parents=True, exist_ok=True)
    eps = [build(s) for s in stems]
    pd = ROOT / "assets" / "promo"
    cfg = json.loads((pd / "promo.json").read_text())
    for c in cfg["photos"]:
        save_img(pd / c["file"], OUT / "promo" / c["file"], 900)
        c["f"] = "promo/" + c["file"]
    css = render_css().replace(".sl .cover", ".sl.cover")
    (OUT / "render.css").write_text(css)
    now = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9)))
    idx = {"synced": now.strftime("%m/%d %H:%M"), "episodes": eps, "promo": cfg}
    (OUT / "index.json").write_text(json.dumps(idx, ensure_ascii=False, indent=1))
    print(f"app/data: {len(eps)}편 ({idx['synced']})")


if __name__ == "__main__":
    main(sys.argv[1:])
