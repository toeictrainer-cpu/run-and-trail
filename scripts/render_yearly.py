# /// script
# requires-python = ">=3.10"
# dependencies = ["pillow"]
# ///
"""연간 대회 일정 이미지 생성 (마라톤 / 트레일러닝 / 울트라마라톤).

사용법:
    uv run scripts/build_yearly.py 2027     # 데이터 먼저
    uv run scripts/render_yearly.py 2027    # 이미지 → ~/Desktop/런앤트레일_연간일정/

HTML로 그린 뒤 헤드리스 크롬으로 캡처하고, 아래쪽 빈 여백은 잘라낸다.
"""

import html
import json
import re
import subprocess
import sys
from datetime import date
from pathlib import Path

from PIL import Image, ImageChops

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = Path.home() / "Desktop" / "런앤트레일_연간일정"
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
DOW = "월화수목금토일"
BG = (14, 15, 14)
MAX_LINES = {"마라톤": 6, "트레일": 6, "울트라": 99}
# 휴대폰에서 읽히도록 대회가 많은 종목은 반년씩 나눈다
PAGES = {"마라톤": [(1, 6, "상반기"), (7, 12, "하반기")],
         "트레일": [(1, 6, "상반기"), (7, 12, "하반기")],
         "울트라": [(1, 12, "")]}
TITLES = {"마라톤": "마라톤", "트레일": "트레일러닝", "울트라": "울트라마라톤"}

CSS = """
* { margin:0; padding:0; box-sizing:border-box; }
body { width:1080px; background:#0e0f0e; color:#fff; font-weight:700;
  font-family:"Apple SD Gothic Neo","Pretendard",-apple-system,sans-serif; padding:64px 64px 52px; }
.brand { display:flex; align-items:center; gap:14px; }
.brand img { width:50px; height:50px; background:#fff; border-radius:50%; padding:3px; }
.brand span { letter-spacing:.3em; font-size:26px; color:#7cc59a; font-weight:800; }
h1 { font-size:68px; font-weight:900; margin-top:28px; letter-spacing:-1.5px; line-height:1.15; }
h1 b { color:#7cc59a; }
h1 em { font-style:normal; color:#fff; font-size:44px; display:block; margin-top:8px; }
.rule { border-top:3px solid #fff; margin:30px 0 24px; }
.stats { display:flex; gap:44px; align-items:baseline; }
.stats div { font-size:27px; color:#e2e4e2; }
.stats b { font-size:54px; font-weight:900; margin-right:8px; }
.stats .o b { color:#ff9a62; } .stats .e b { color:#a9c9b8; }
.legend { display:flex; gap:32px; margin-top:18px; font-size:22px; color:#d0d3d0; }
.dot { color:#ff9a62; }
.grid { display:grid; grid-template-columns:minmax(0,1fr) minmax(0,1fr); column-gap:52px; margin-top:28px; }
.month { border-top:2px solid #4a4e4a; padding:20px 0 24px; }
.mh { font-size:36px; font-weight:900; margin-bottom:10px; }
.mh small { font-size:24px; color:#a3a7a3; margin-left:8px; }
.row { display:flex; gap:12px; font-size:25px; line-height:1.78; white-space:nowrap; overflow:hidden; }
.row .d { width:78px; flex:none; }
.row .d small { font-size:18px; color:#a3a7a3; margin-left:4px; }
.row .n { overflow:hidden; text-overflow:ellipsis; }
.row .mk { width:18px; flex:none; color:transparent; }
.row.open .mk { color:#ff9a62; }
.row.expected { color:#a9c9b8; }
.more { font-size:22px; color:#a3a7a3; padding:4px 0 0 30px; }
.empty { font-size:24px; color:#6a6e6a; padding-left:30px; }
.foot { display:flex; justify-content:space-between; border-top:2px solid #4a4e4a; margin-top:20px;
  padding-top:22px; font-size:24px; color:#c4c7c4; }
"""


def display_name(name: str) -> str:
    """연도·회차는 해마다 바뀌므로 이미지에서는 지운다 (예상 대회에 '2026'이 남는 걸 방지)."""
    s = re.sub(r"\(?20\d\d\)?", " ", name)
    s = re.sub(r"제\s*\d+\s*회", " ", s)
    s = re.sub(r"\s+", " ", s).strip(" -·")
    return s or name


def render_html(year: int, kind: str, items: list[dict], built: str, m1: int = 1, m2: int = 12, half: str = "") -> str:
    rows = [i for i in items if i["kind"] == kind and "추가접수" not in i["name"]
            and m1 <= int(i["date"][5:7]) <= m2]
    n_conf = sum(1 for i in rows if i["status"] != "expected")
    n_open = sum(1 for i in rows if i["status"] == "open")
    n_exp = sum(1 for i in rows if i["status"] == "expected")
    limit = MAX_LINES[kind]
    months = []
    for m in range(m1, m2 + 1):
        mrows = [i for i in rows if int(i["date"][5:7]) == m]
        # 확정·접수중을 먼저 보여주고 예상은 남는 줄에
        shown = sorted(mrows, key=lambda i: (i["status"] == "expected", i["date"], i["name"]))[:limit]
        shown.sort(key=lambda i: (i["date"], i["name"]))
        lines = []
        for i in shown:
            d = date.fromisoformat(i["date"])
            lines.append(f'<div class="row {i["status"]}"><span class="mk">●</span><span class="d">{d.day}<small>{DOW[d.weekday()]}</small></span>'
                         f'<span class="n">{html.escape(display_name(i["name"]))}</span></div>')
        if len(mrows) > limit:
            lines.append(f'<div class="more">외 {len(mrows) - limit}개</div>')
        if not mrows:
            lines.append('<div class="empty">없음</div>')
        months.append(f'<div class="month"><div class="mh">{m}월<small>{len(mrows)}</small></div>{"".join(lines)}</div>')
    logo = (ROOT / "assets" / "logo.svg").resolve().as_uri()
    return f"""<!DOCTYPE html><html lang="ko"><head><meta charset="utf-8"><style>{CSS}</style></head><body>
<div class="brand"><img src="{logo}"><span>RUN &amp; TRAIL</span></div>
<h1>{year} <b>{TITLES[kind]}</b> 대회 일정{f"<em>{half} ({m1}~{m2}월)</em>" if half else ""}</h1>
<div class="rule"></div>
<div class="stats"><div class="c"><b>{n_conf}</b>확정</div><div class="o"><b>{n_open}</b>접수 중</div><div class="e"><b>{n_exp}</b>전년도 기준 예상</div></div>
<div class="legend"><span><span class="dot">●</span> 접수 중</span><span>흰 글씨 = 확정</span><span style="color:#a9c9b8">연두 글씨 = 작년 기준 예상</span></div>
<div class="grid">{"".join(months)}</div>
<div class="foot"><span>www.runandtrail.kr</span><span>{built.replace("-", ".")} 기준</span></div>
</body></html>"""


def screenshot(html_path: Path, png_path: Path) -> None:
    subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars",
                    "--force-device-scale-factor=1", "--window-size=1080,6000",
                    f"--screenshot={png_path}", html_path.as_uri()],
                   capture_output=True, check=True)
    img = Image.open(png_path).convert("RGB")
    bbox = ImageChops.difference(img, Image.new("RGB", img.size, BG)).getbbox()
    if bbox:
        img = img.crop((0, 0, img.width, min(img.height, bbox[3] + 48)))
    img.save(png_path)


def main() -> None:
    year = int(sys.argv[1]) if len(sys.argv) > 1 else date.today().year + 1
    data = json.loads((ROOT / "data" / f"yearly_{year}.json").read_text(encoding="utf-8"))
    OUT_DIR.mkdir(exist_ok=True)
    for old in OUT_DIR.glob(f"{year}_*"):
        old.unlink()
    n = 0
    for kind in ("마라톤", "트레일", "울트라"):
        for m1, m2, half in PAGES[kind]:
            n += 1
            stem = f"{year}_{n}_{TITLES[kind]}" + (f"_{half}" if half else "")
            h, p = OUT_DIR / f"{stem}.html", OUT_DIR / f"{stem}.png"
            h.write_text(render_html(year, kind, data["items"], data["built_at"], m1, m2, half), encoding="utf-8")
            screenshot(h, p)
            print(f"  {p.name}  ({Image.open(p).size[0]}x{Image.open(p).size[1]})")
    print(f"저장 폴더: {OUT_DIR}")


if __name__ == "__main__":
    main()
