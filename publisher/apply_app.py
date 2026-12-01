#!/usr/bin/env python3
"""맥 편집 앱(macapp/)에서 한 편집을 원고에 빠짐없이 옮기고 확인함(textbook 10장 '맥 편집 앱').

앱은 편집한 편 전체를 app/edits/<stem>.json 으로 올림 {ep(편집본), base_ep(편집 시작 때 원고), titles, caption, base_caption, new_photos}.
올리기를 누르면 app/edits/<stem>.upload.json {method, count, done:false}.

  git pull → doc2episode.py <문서> "<탭>" <stem> --apply --preview   (지금 문서 = 현재 원고)
  python3 publisher/apply_app.py plan   <stem>   → 문서에 고칠 것 / JSON에만 넣을 것 / 충돌(코드 2)
  (문서 고치기: Google Docs 커넥터) → doc2episode --apply(--preview 없이)
  python3 publisher/apply_app.py apply  <stem>   → JSON에만 있는 것(사진 틀 photo_frame, 바꾼 사진 파일)
  python3 publisher/apply_app.py verify <stem>   → episodes JSON이 앱 편집본과 모두 같은지(다르면 코드 1)
  python3 publisher/apply_app.py done   <stem>   → 올라간 뒤 upload.json에 done:true (커밋·푸시하면 앱에 '올라갔어요')
충돌 = 앱에서 고친 칸을 그 사이 문서에서도 다르게 고친 것. 덮어쓰지 않고 사용자에게 물음."""
import json, os, re, shutil, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

# (원고 칸, 이름, 어디 고치나)  doc = 구글 문서 탭, json = episodes JSON에만
FIELDS = [("index", "장 이름", "doc ■ 머리"), ("when", "연도·나이", "doc ■ 머리"), ("value", "회사 가치 줄", "doc"),
          ("title", "제목", "doc"), ("body", "본문", "doc"), ("points", "마무리 항목", "doc"), ("stats", "숫자", "doc"),
          ("photo_note", "사진 설명", "doc"), ("photo_frame", "사진 틀", "json")]


def norm(v):
    if v is None:
        return None
    if isinstance(v, str):
        return " ".join(v.split()) or None
    if isinstance(v, list):
        if all(isinstance(x, str) for x in v):
            return " ".join(" ".join(v).split()) or None
        return json.dumps(v, ensure_ascii=False, sort_keys=True)
    if isinstance(v, dict):
        return json.dumps({k: (round(float(x), 1) if isinstance(x, (int, float)) else x) for k, x in v.items()}, sort_keys=True)
    return str(v)


def load(stem):
    e = json.load(open(os.path.join(ROOT, "app", "edits", f"{stem}.json"), encoding="utf-8"))
    jp = os.path.join(ROOT, "episodes", f"{stem}.json")
    return e, jp, json.load(open(jp, encoding="utf-8"))


def diff(stem):
    import render
    e, jp, ep = load(stem)
    A, B = e["ep"]["slides"], (e.get("base_ep") or {}).get("slides")
    C = ep["slides"]
    todo, conflicts, notes = [], [], []
    if len(A) != len(C):
        conflicts.append(f"장 수가 다름: 앱 {len(A)}장, 지금 원고 {len(C)}장(원고 구성이 바뀜)")
        return e, jp, ep, todo, conflicts, notes
    for i, (a, c) in enumerate(zip(A, C)):
        b = B[i] if B and i < len(B) else None
        for k, label, where in FIELDS:
            if i == 0 and k == "title":
                label = "표지 제목"
            if k == "body":   # 줄 나눔도 편집으로 봄(문서 모양 " / ")
                bf = lambda s: s and (" / ".join(s.get("body") or []) if s.get("body_lines") else s.get("body"))
                a, c = dict(a, body=bf(a)), dict(c, body=bf(c))
                if b is not None:
                    b = dict(b, body=bf(b))
            va, vc = norm(a.get(k)), norm(c.get(k))
            if va == vc:
                continue
            vb = norm(b.get(k)) if b is not None else None
            if b is not None and va == vb:
                continue   # 앱에서 안 고친 칸(문서가 바뀐 것) → 문서 그대로
            if b is None or (vb != vc):
                conflicts.append(f"{i + 1:02d} {label}: 앱에서 고친 뒤 문서도 바뀜 → 어느 쪽인지 물음 (앱 {str(a.get(k))[:40]!r} / 문서 {str(c.get(k))[:40]!r})")
                continue
            todo.append((i, k, label, where, a.get(k), c.get(k)))
    for nn, np in (e.get("new_photos") or {}).items():
        i = int(nn) - 1
        if not np.get("path"):
            conflicts.append(f"{nn} 바꾼 사진이 아직 GitHub에 안 올라옴(앱을 열어 저장되게 해야 함)")
            continue
        todo.append((i, "photo_file", "바꾼 사진", "doc 사진 + json", np["path"], None))
        a = A[i]
        if norm(a.get("photo_note")) == norm(C[i].get("photo_note")):
            notes.append(f"{nn}: 사진을 바꿨는데 사진 설명이 그대로 → 사진을 보고 무엇·누구·연도로 고침(7장)")
    cap, bc, cc = e.get("caption"), e.get("base_caption"), render.final_caption(ep)
    if norm(cap) != norm(cc):
        if bc is not None and norm(cap) == norm(bc):
            pass
        elif bc is None or norm(bc) != norm(cc):
            conflicts.append("설명란: 앱에서 고친 뒤 문서 설명란도 바뀜 → 어느 쪽인지 물음")
        else:
            todo.append((None, "caption", "설명란", "doc ■ 설명란(출처 줄은 남김)", cap, cc))
    return e, jp, ep, todo, conflicts, notes


def main():
    mode, stem = sys.argv[1], sys.argv[2]
    if mode == "done":
        up = os.path.join(ROOT, "app", "edits", f"{stem}.upload.json")
        d = json.load(open(up, encoding="utf-8")); d["done"] = True
        json.dump(d, open(up, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print("올라감 표시:", up)
        return
    e, jp, ep, todo, conflicts, notes = diff(stem)
    if mode == "plan":
        print("[문서에 고칠 것] (커넥터로 고친 뒤 doc2episode --apply)")
        for i, k, label, where, new, old in todo:
            if "doc" in where:
                show = new if isinstance(new, str) else json.dumps(new, ensure_ascii=False)
                print(f"  {'' if i is None else f'{i + 1:02d} '}{label} [{where}]: {show[:200]!r}")
        print("[JSON에만 넣을 것] (apply)")
        for i, k, label, where, new, old in todo:
            if where.startswith("json") or k == "photo_file":
                print(f"  {i + 1:02d} {label}: {json.dumps(new, ensure_ascii=False)[:120]}")
        for n in notes:
            print("참고:", n)
        for c in conflicts:
            print("충돌:", c)
        sys.exit(2 if conflicts else 0)
    if mode == "apply":
        # 사용자가 앱에서 고친 글 칸 표시 → render --check가 문체·형식 검사를 건너뜀(12/01 사용자, textbook 9장)
        A, B = e["ep"]["slides"], (e.get("base_ep") or {}).get("slides") or []
        for i, s in enumerate(ep["slides"]):
            if i < len(A) and i < len(B):
                ue = sorted(set(s.get("user_edit") or []) | {k for k in ("title", "index", "body", "points") if norm(A[i].get(k)) != norm(B[i].get(k))})
                if ue:
                    s["user_edit"] = ue
        for i, k, label, where, new, old in todo:
            s = ep["slides"][i] if i is not None else None
            if k == "photo_frame":
                s["photo_frame"] = new
                for x in ("bgsize", "bgpos", "photo_fade"):
                    s.pop(x, None)
            elif k == "photo_file":
                src = os.path.join(ROOT, new)
                if not os.path.exists(src):
                    sys.exit(f"{label}: {new} 없음 → git pull")
                dst = os.path.join(ROOT, "episodes", stem, "photos", f"{i + 1:02d}.jpg")
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                shutil.copy(src, dst)
                s["app_photo"] = new
                if not e["ep"]["slides"][i].get("photo_frame"):
                    s.pop("photo_frame", None)
        json.dump(ep, open(jp, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
        open(jp, "a", encoding="utf-8").write("\n")
        print("적용:", jp)
        return
    if mode == "verify":
        bad = [f"{'' if i is None else f'{i + 1:02d} '}{label}: 원고 {str(old)[:40]!r} ≠ 앱 {str(new)[:40]!r}" for i, k, label, where, new, old in todo if k != "photo_file"]
        bad += [f"{i + 1:02d} 바꾼 사진이 원고에 안 들어감" for i, k, label, where, new, old in todo
                if k == "photo_file" and ep["slides"][i].get("app_photo") != new]
        bad += ["충돌 남음: " + c for c in conflicts]
        print("\n".join(bad) or "통과: 앱 편집이 모두 원고에 들어감")
        sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
