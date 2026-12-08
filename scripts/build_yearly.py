# /// script
# requires-python = ">=3.10"
# dependencies = ["beautifulsoup4"]
# ///
"""다음 해 대회 일정 정리 (확정 / 접수중 / 전년도 기준 예상).

사용법:
    uv run scripts/build_yearly.py 2027

- 확정: 로드런에 해당 연도 날짜로 등록된 대회
- 접수중: 확정 대회 중 오늘 접수기간 안에 있는 대회 (상세 페이지의 접수기간 기준)
- 예상: 전년도에 열렸지만 아직 해당 연도 등록이 없는 대회 → 날짜 + 52주 (같은 요일)

결과는 data/yearly_{연도}.json 으로 저장되고, 이미지 생성(render_yearly.py)에 쓰인다.
"""

import json
import re
import sys
import time
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from collect_roadrun import LIST_URL, DETAIL_URL, parse_races, parse_detail  # noqa: E402

import subprocess

ROOT = Path(__file__).resolve().parent.parent
FETCH_DELAY = 0.3


def fetch_year(year: int) -> str:
    r = subprocess.run(
        ["curl", "-sk", "--max-time", "40", "-d", f"syear_key={year}", LIST_URL],
        capture_output=True, check=True,
    )
    return r.stdout.decode("euc-kr", errors="replace")


def norm_name(name: str) -> str:
    """연도·회차 표기를 지워서 같은 대회끼리 매칭."""
    s = re.sub(r"20\d\d", "", name)
    s = re.sub(r"제\s*\d+\s*회", "", s)
    s = re.sub(r"\d+\s*(th|st|nd|rd)\b", "", s, flags=re.I)
    s = re.sub(r"[\s·\-_()\[\]'\"!.,]", "", s)
    return s.lower()


def classify(name: str, events: str) -> str:
    t = name + " " + events
    if re.search(r"울트라|100\s*km|ultra", t, re.I) and not re.search(r"트레일|trail", t, re.I):
        return "울트라"
    if re.search(r"트레일|trail|스카이|산악", t, re.I):
        return "트레일"
    return "마라톤"


def main() -> None:
    year = int(sys.argv[1]) if len(sys.argv) > 1 else date.today().year + 1
    today = date.today()

    print(f"{year} 목록 수집...")
    confirmed = parse_races(fetch_year(year), base_year=year)
    print(f"  확정 {len(confirmed)}개 — 접수기간 확인 위해 상세 수집 중")
    for r in confirmed:
        if r.get("detail_no"):
            try:
                r.update(parse_detail(subprocess.run(
                    ["curl", "-sk", "--max-time", "20", DETAIL_URL.format(no=r["detail_no"])],
                    capture_output=True, check=True).stdout.decode("euc-kr", errors="replace")))
            except Exception:
                pass
            time.sleep(FETCH_DELAY)

    print(f"{year - 1} 목록 수집...")
    prev = parse_races(fetch_year(year - 1), base_year=year - 1)
    print(f"  전년도 {len(prev)}개")

    confirmed_keys = {norm_name(r["name"]) for r in confirmed}
    items = []
    for r in confirmed:
        opened = bool(r.get("reg_start")) and r["reg_start"] <= today.isoformat() <= (r.get("reg_end") or "9999-12-31")
        items.append({"date": r["date"], "name": r["name"], "region": r.get("region", ""),
                      "events": r["events"], "kind": classify(r["name"], r["events"]),
                      "status": "open" if opened else "confirmed"})

    seen = set()
    for r in prev:
        key = norm_name(r["name"])
        if key in confirmed_keys or key in seen:
            continue
        seen.add(key)
        guess = date.fromisoformat(r["date"]) + timedelta(weeks=52)
        if guess.year != year:
            continue
        items.append({"date": guess.isoformat(), "name": r["name"], "region": r.get("region", ""),
                      "events": r["events"], "kind": classify(r["name"], r["events"]),
                      "status": "expected"})

    items.sort(key=lambda x: (x["date"], x["status"] != "open", x["name"]))
    out = {"year": year, "built_at": today.isoformat(), "items": items}
    path = ROOT / "data" / f"yearly_{year}.json"
    path.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")

    from collections import Counter
    c = Counter((i["kind"], i["status"]) for i in items)
    for kind in ("마라톤", "트레일", "울트라"):
        print(f"  {kind}: 확정 {c[(kind,'confirmed')] + c[(kind,'open')]} (접수중 {c[(kind,'open')]}) / 예상 {c[(kind,'expected')]}")
    print(f"저장: {path}")


if __name__ == "__main__":
    main()
