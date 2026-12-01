#!/usr/bin/env python3
"""매일 프리뷰 페이지에서 사용자가 한 편집을 빠짐없이 원고에 옮기고, 옮긴 뒤 하나도 안 빠졌는지 확인함(textbook 10장 '매일 프리뷰 만들기').

  1) 페이지 db를 받음: ArtifactData list(collection = titles·stitles·frames·photos·captions·feedback·decisions·uploads, out_dir = <db폴더>)
     바꾼 사진은 Artifact read(path = asset id, out_dir = <db폴더>/assets)로 받음
  2) python3 publisher/apply_preview.py plan   <stem> <db폴더>   → 문서에 고칠 것·JSON에 넣을 것·충돌·남은 의견을 보여 줌(코드 2 = 충돌)
  3) 문서 고치기(Google Docs 커넥터) → doc2episode --apply(--preview 없이) → 아래 apply
  4) python3 publisher/apply_preview.py apply  <stem> <db폴더>   → JSON에만 있는 것(장 이름 index, photo_frame, 바꾼 사진 파일)
  5) python3 publisher/apply_preview.py verify <stem> <db폴더>   → episodes JSON이 페이지 편집과 모두 같은지(다르면 코드 1)
충돌 = 페이지에서 고친 뒤 원고(문서)가 따로 바뀐 장. 덮어쓰지 않고 사용자에게 물음."""
import glob, json, os, re, shutil, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)


def load(dbdir, coll, stem):
    out = {}
    for f in glob.glob(os.path.join(dbdir, coll, "*.json")):
        d = json.load(open(f, encoding="utf-8"))
        d = d.get("data", d) if isinstance(d, dict) else d
        if isinstance(d, dict) and d.get("stem") == stem:
            out[os.path.splitext(os.path.basename(f))[0]] = d
    return out


def raw_body(s):
    b = s.get("points") if s.get("type") == "outro" else s.get("body")
    if not b:
        return ""
    return "\n".join(b) if (s.get("type") == "outro" or s.get("body_lines") or not any(len(x) > 30 for x in b)) else " ".join(b)


def norm(t):
    return " ".join((t or "").split())


def expected(stem, dbdir, ep):
    """페이지 편집이 원고에 들어가면 episodes JSON이 가져야 할 값."""
    import render
    exp, conflicts, notes = [], [], []
    sl = ep["slides"]
    t = load(dbdir, "titles", stem).get(stem)
    if t and t.get("sel"):
        it = next((x for x in t.get("items", []) if x.get("id") == t["sel"]), None)
        if it:
            exp.append(("01 표지 제목", "title", 0, it["text"].replace(" / ", "\n").strip()))
    for key, d in sorted(load(dbdir, "stitles", stem).items()):
        n = int(d["slide"])
        if n < 2 or n > len(sl):
            conflicts.append(f"{n:02d}장: 페이지에서 고친 장이 지금 원고에 없음(장 수가 바뀜)")
            continue
        s, o = sl[n - 1], d.get("orig") or {}
        cur = {"text": s.get("title") or "", "body": raw_body(s), "index": s.get("index") or ""}
        for k, label, field in (("text", "장 제목", "title"), ("body", "본문", "body"), ("index", "장 이름", "index")):
            if d.get(k) is None or norm(d[k]) == norm(o.get(k)):
                continue   # 그 칸은 안 고침
            if o.get(k) is not None and norm(o[k]) != norm(cur[k]) and norm(d[k]) != norm(cur[k]):
                conflicts.append(f"{n:02d}장 {label}: 페이지에서 고친 뒤 원고도 바뀜 → 어느 쪽인지 물음")
                continue
            exp.append((f"{n:02d} {label}", field, n - 1, d[k]))
    c = load(dbdir, "captions", stem).get(stem)
    if c and norm(c.get("text")) != norm(c.get("orig")):
        if norm(c.get("orig")) != norm(render.final_caption(ep)) and norm(c["text"]) != norm(render.final_caption(ep)):
            conflicts.append("설명란: 페이지에서 고친 뒤 원고 설명란도 바뀜 → 어느 쪽인지 물음")
        else:
            exp.append(("설명란", "caption", None, c["text"]))
    photos = {int(d["slide"]): d for d in load(dbdir, "photos", stem).values()}
    for d in load(dbdir, "frames", stem).values():
        n = int(d["slide"])
        p = photos.get(n)
        if (d.get("asset") or None) != ((p or {}).get("asset") or None):
            notes.append(f"{n:02d}장: 사진을 바꾸기 전에 맞춘 틀은 버림")
            continue
        exp.append((f"{n:02d} 사진 틀", "photo_frame", n - 1, {k: d[k] for k in ("x", "y", "w", "h", "cl", "ct", "cr", "cb")}))
    for n, p in sorted(photos.items()):
        exp.append((f"{n:02d} 사진", "photo_asset", n - 1, p.get("asset")))
    pins = [d for d in load(dbdir, "feedback", stem).values() if d.get("kind") == "pin" and not d.get("done")]
    decs = [d for d in load(dbdir, "decisions", stem).values() if not d.get("done")]
    return exp, conflicts, notes, pins, decs


def cur_value(ep, field, i, stem):
    import render
    if field == "caption":
        return render.final_caption(ep)
    s = ep["slides"][i]
    if field == "body":
        return raw_body(s)
    if field == "photo_asset":
        return s.get("photo_asset")
    return s.get(field)


def same(field, a, b):
    if field == "photo_frame":
        return isinstance(a, dict) and isinstance(b, dict) and all(abs(float(a[k]) - float(b.get(k, -1e9))) < 0.05 for k in a)
    if field == "photo_asset":
        return (a or None) == (b or None)
    return norm(a if isinstance(a, str) else str(a or "")) == norm(b if isinstance(b, str) else str(b or ""))


def main():
    mode, stem, dbdir = sys.argv[1], sys.argv[2], sys.argv[3]
    jp = os.path.join(ROOT, "episodes", stem + ".json")
    ep = json.load(open(jp, encoding="utf-8"))
    exp, conflicts, notes, pins, decs = expected(stem, dbdir, ep)
    if mode == "plan":
        doc = [e for e in exp if e[1] in ("title", "body", "caption")]
        js = [e for e in exp if e[1] in ("index", "photo_frame", "photo_asset")]
        print("[문서에 고칠 것] (커넥터로, 그다음 doc2episode --apply)")
        for label, field, i, v in doc:
            if not same(field, cur_value(ep, field, i, stem) if i is not None or field == "caption" else None, v):
                print(f"  {label}: {str(v)[:80]!r}")
        print("[JSON에 넣을 것] (apply)")
        for label, field, i, v in js:
            if field == "photo_asset" and v:
                print(f"  {label}: 바꾼 사진 {v} → episodes/{stem}/photos/{i + 1:02d}.jpg, 문서 사진·'사진 설명:'도 바꿈(7장)")
            elif field == "photo_asset":
                print(f"  {label}: 원래 사진으로 되돌림")
            else:
                print(f"  {label}: {json.dumps(v, ensure_ascii=False)[:80]}" + ("  (문서 ■ 머리도 같이)" if field == "index" else ""))
        for n in notes:
            print("참고:", n)
        for p in pins:
            print(f"의견 {int(p['slide']):02d}장 (가로 {p.get('x')}%, 세로 {p.get('y')}%): {p.get('text')}")
        for d in decs:
            print(f"결정 {d.get('id')}: {d.get('choice')} — {str(d.get('text'))[:60]}")
        for c in conflicts:
            print("충돌:", c)
        sys.exit(2 if conflicts else 0)
    if mode == "apply":
        for label, field, i, v in exp:
            s = ep["slides"][i] if i is not None else None
            if field == "index":
                s["index"] = v
            elif field == "photo_frame":
                s["photo_frame"] = v
            elif field == "photo_asset":
                dst = os.path.join(ROOT, "episodes", stem, "photos", f"{i + 1:02d}.jpg")
                if v:
                    src = (glob.glob(os.path.join(dbdir, "assets", v + ".*")) or [None])[0]
                    if not src:
                        sys.exit(f"{label}: 받은 사진 파일이 없음 → Artifact read(path={v}, out_dir={dbdir}/assets)")
                    from PIL import Image
                    Image.open(src).convert("RGB").save(dst, quality=92)
                    s["photo_asset"] = v
                else:
                    s.pop("photo_asset", None)
        for i, s in enumerate(ep["slides"]):   # 사진을 바꿨는데 그 사진에 맞춘 틀이 없으면 옛 틀은 뺌
            if s.get("photo_frame") and not any(e[1] == "photo_frame" and e[2] == i for e in exp) and any(e[1] == "photo_asset" and e[2] == i for e in exp):
                s.pop("photo_frame")
        json.dump(ep, open(jp, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
        open(jp, "a", encoding="utf-8").write("\n")
        print("적용:", jp)
        return
    if mode == "verify":
        bad = [f"{label}: 원고 {str(cur_value(ep, field, i, stem))[:40]!r} ≠ 페이지 {str(v)[:40]!r}"
               for label, field, i, v in exp if not same(field, cur_value(ep, field, i, stem), v)]
        bad += ["충돌 남음: " + c for c in conflicts]
        bad += [f"처리 안 한 의견 {int(p['slide']):02d}장: {p.get('text')}" for p in pins]
        bad += [f"처리 안 한 결정: {d.get('id')}" for d in decs]
        print("\n".join(bad) or f"통과: 페이지 편집 {len(exp)}건이 모두 원고에 들어감")
        sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
