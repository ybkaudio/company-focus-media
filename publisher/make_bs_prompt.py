#!/usr/bin/env python3
"""Aside 자동 게시 루틴 프롬프트(2시간마다 대기열 맨 앞 1편, 12/01) 만들기 (textbook/11-게시.md의 PROMPT 틀 그대로).
  python3 publisher/make_bs_prompt.py
결과: 화면 출력 + out/aside-auto-post.txt (+ /mnt/project-files/production/aside-auto-post.md, 있으면)
루틴은 매번 schedule.json을 새로 읽으므로 편성표가 바뀌어도 다시 만들 필요 없음. 틀이 바뀔 때만 실행.
(11/23 Business Suite는 인스타 캐러셀 10장 제한이라 instagram.com 직접 게시로 돌아감. 파일 이름은 그대로 둠.)"""
import datetime as dt, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KST = dt.timezone(dt.timedelta(hours=9))


def main():
    rules = open(os.path.join(ROOT, "textbook/11-게시.md"), encoding="utf-8").read()
    m = re.search(r"<!-- PROMPT START -->\n(.*?)<!-- PROMPT END -->", rules, re.S)
    if not m:
        sys.exit("textbook/11-게시.md에 PROMPT START/END 틀이 없음")
    prompt = m.group(1).strip()
    now = dt.datetime.now(KST)
    os.makedirs(os.path.join(ROOT, "out"), exist_ok=True)
    open(os.path.join(ROOT, "out/aside-auto-post.txt"), "w", encoding="utf-8").write(prompt + "\n")
    shared = "/mnt/project-files/production"
    if os.path.isdir(shared):
        open(os.path.join(shared, "aside-auto-post.md"), "w", encoding="utf-8").write(
            f"# Aside 자동 게시 루틴 (기업집중탐구, {now:%m/%d %H:%M} KST 생성, textbook/11-게시.md 틀)\n\n"
            "- 시작 링크: https://www.instagram.com/ (홈스테이션 컴퓨터 Aside에서 이 페이지를 열고 아래 전체를 붙여 넣음, 한 번만)\n"
            "- Aside가 2시간마다(KST 짝수 시 정각) 대기열을 보고 안 올라간 맨 앞 1편을 올림. 대기열 보기: https://github.com/ybkaudio/company-focus-media/blob/main/publisher/upcoming.txt\n"
            "- 컴퓨터·Aside는 켜 두고 instagram.com에 company.focus로 로그인해 둠. 로그인 창이 뜨면 루틴이 멈추고 Notion에 '로그인 필요'를 남김.\n"
            "- 예전 기업집중탐구 게시 루틴이 있으면 이 프롬프트가 지우고 새로 만듦.\n"
            "- 결과는 Notion '인스타 게시 기록'에 남음.\n\n```\n" + prompt + "\n```\n")
    print(prompt)


if __name__ == "__main__":
    main()
