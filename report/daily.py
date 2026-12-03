"""은평구 아파트 신고가 데일리 리포트.

사용:
  python -m report.daily --mode check                 # API 접속·활용신청 점검(1개월씩)
  python -m report.daily --mode backfill --from 202101 # 이력 채우기(있는 달은 건너뜀)
  python -m report.daily --mode daily                  # 최근 N개월 재수집 → 신고가 판정 → HTML
종료 코드: 0 정상, 2 수집 실패(실패 안내가 담긴 HTML은 그래도 만든다)
"""
import argparse
import csv
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import fetch, judge

LAWD_CD = "11380"            # 서울 은평구 (첫 check 실행에서 확인)
REGION_LABEL = "서울 은평구"
SGG_LABEL = "은평구"
KINDS = ("apt", "presale")
KIND_LABEL = {"apt": "매매", "presale": "분양권"}
RECENT_MONTHS = 3            # 신고기한 30일 + 해제 정정 반영
AREA_BANDS = {"59㎡ 주요거래": (50, 65), "84㎡ 주요거래": (75, 90)}   # 전용면적 구간(가정)
TOP_HIGH, TOP_BAND = 15, 10

ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT / "수집"
OUT_DIR = ROOT / "산출"
TEMPLATE = Path(__file__).resolve().parent / "template.html"
KST = timezone(timedelta(hours=9))   # 한국은 서머타임 없음
WEEKDAY = "월화수목금토일"


# ---------- 파일 ----------
def raw_path(kind, ym):
    return RAW_DIR / kind / f"{ym}.csv"


def read_rows(path):
    if not path.exists():
        return None
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def write_rows(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    cols = sorted({k for r in rows for k in r}) or ["aptNm"]
    with path.open("w", encoding="utf-8-sig", newline="") as f:   # 엑셀에서 한글 안 깨지게 BOM
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)


def month_list(start, end):
    y, m = int(start[:4]), int(start[4:])
    out = []
    while f"{y:04d}{m:02d}" <= end:
        out.append(f"{y:04d}{m:02d}")
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def recent_months(now, n):
    ym = now.strftime("%Y%m")
    y, m = now.year, now.month
    for _ in range(n - 1):
        y, m = (y - 1, 12) if m == 1 else (y, m - 1)
    return month_list(f"{y:04d}{m:02d}", ym)


def load_all(kind):
    items = []
    for p in sorted((RAW_DIR / kind).glob("*.csv")):
        for r in read_rows(p) or []:
            n = judge.normalize(kind, r)
            if n:
                items.append(n)
    return items


# ---------- 화면 데이터 ----------
def to_row(it, tag=None):
    return {
        "name": it["name"], "tag": tag, "price": it["price"], "delta": it["delta"],
        "sgg": SGG_LABEL, "dong": it["dong"],
        "areaText": f'{int(it["area"])}㎡', "floor": it["floor"],
        "date": it["date"][5:].replace("-", "."),
    }


def tag_of(it):
    if it["kind"] == "presale":
        return "분양권"
    if it["delta"] is not None and it["delta"] > 0:
        return "신고가"
    return None


def build_data(judged, cancelled_count, now, notice=None):
    highs = sorted([j for j in judged if j["delta"] is not None and j["delta"] >= 0],
                   key=lambda j: -j["price"])
    n_high = sum(1 for j in judged if j["delta"] is not None and j["delta"] > 0)
    n_same = sum(1 for j in judged if j["delta"] == 0)
    sections = [{
        "title": "신고가 주요거래", "theme": "red", "type": "trades", "showDelta": True,
        "emptyText": "오늘 새로 공개된 신고가 거래가 없습니다",
        "rows": [to_row(j, "분양권" if j["kind"] == "presale" else None) for j in highs[:TOP_HIGH]],
    }]
    for title, (lo, hi) in AREA_BANDS.items():
        band = sorted([j for j in judged if lo <= j["area"] < hi], key=lambda j: -j["price"])
        sections.append({
            "title": title, "theme": "navy", "type": "trades", "showDelta": False,
            "emptyText": "오늘 새로 공개된 거래가 없습니다",
            "rows": [to_row(j, tag_of(j)) for j in band[:TOP_BAND]],
        })
    by_dong = {}
    for j in judged:
        c = by_dong.setdefault(j["dong"] or "(미상)", [0, 0])
        c[0] += 1
        c[1] += 1 if (j["delta"] or 0) > 0 else 0
    sections.append({
        "title": "법정동별 거래 현황", "theme": "blue", "type": "regions", "columns": 3,
        "rows": [[d, c[0], c[1]] for d, c in sorted(by_dong.items(), key=lambda x: (-x[1][0], x[0]))],
    })
    return {
        "region": REGION_LABEL,
        "dateLabel": f"{now.month}월 {now.day}일({WEEKDAY[now.weekday()]})",
        "summary": f"새로 공개 {len(judged)}건 · 신고가 {n_high}건 · 동일가 {n_same}건 · 해제 {cancelled_count}건",
        "sourceLines": ["국토교통부 실거래가 공개자료(공공데이터포털)",
                        f"조회 {now:%Y-%m-%d %H:%M} KST"],
        "notice": notice,
        "sections": sections,
    }


def render(data):
    t = TEMPLATE.read_text(encoding="utf-8")
    a = t.index("/*DATA_START*/") + len("/*DATA_START*/")
    b = t.index("/*DATA_END*/")
    blob = json.dumps(data, ensure_ascii=False, indent=1).replace("</", "<\\/")
    return t[:a] + blob + t[b:]


def write_report(data, judged, now):
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    html = render(data)
    stamp = now.strftime("%Y%m%d")
    (OUT_DIR / "index.html").write_text(html, encoding="utf-8")
    (OUT_DIR / "archive").mkdir(exist_ok=True)
    (OUT_DIR / "archive" / f"{stamp}.html").write_text(html, encoding="utf-8")
    cols = ["kind", "name", "dong", "area", "floor", "date", "price", "prev_max", "delta", "direct"]
    (OUT_DIR / "new_trades").mkdir(exist_ok=True)
    with (OUT_DIR / "new_trades" / f"{stamp}.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        for j in judged:
            w.writerow({**j, "kind": KIND_LABEL[j["kind"]]})


# ---------- 모드 ----------
def mode_check(key, now):
    ym = recent_months(now, 2)[0]
    ok = True
    for kind in KINDS:
        label = fetch.APIS[kind][2]
        try:
            items = fetch.fetch_month(kind, LAWD_CD, ym, key)
            fields = sorted({k for r in items for k in r})
            dongs = sorted({r.get("umdNm", "") for r in items})[:12]
            print(f"[정상] {label} {ym}: {len(items)}건\n  필드: {', '.join(fields)}\n  법정동 예: {', '.join(dongs)}")
        except fetch.ApiError as e:
            ok = False
            print(f"[실패] {e}")
    return 0 if ok else 2


def mode_backfill(key, start, now, refresh=False):
    months = month_list(start, now.strftime("%Y%m"))
    done = skipped = 0
    for kind in KINDS:
        for ym in months:
            p = raw_path(kind, ym)
            if p.exists() and not refresh:
                skipped += 1
                continue
            try:
                write_rows(p, fetch.fetch_month(kind, LAWD_CD, ym, key))
                done += 1
            except fetch.ApiError as e:
                print(f"[실패] {e} — 다시 실행하면 이어서 받습니다")
                print(f"받음 {done} · 건너뜀 {skipped}")
                return 2
    print(f"백필 완료: 받음 {done}개월 · 이미 있어 건너뜀 {skipped}개월")
    return 0


def mode_daily(key, now, fetcher=None):
    fetcher = fetcher or (lambda kind, ym: fetch.fetch_month(kind, LAWD_CD, ym, key))
    new_items, cancelled, errors, baseline = [], 0, [], []
    for kind in KINDS:
        has_history = (RAW_DIR / kind).exists()
        if not has_history:
            baseline.append(KIND_LABEL[kind])
        for ym in recent_months(now, RECENT_MONTHS):
            p = raw_path(kind, ym)
            try:
                fresh = fetcher(kind, ym)
            except fetch.ApiError as e:
                errors.append(str(e))
                continue
            old = read_rows(p)
            if old is None and has_history:
                old = []          # 이력은 있는데 이번 달 파일만 없음(새 달) → 전부 새로 공개
            newly, turned = judge.diff_month(old, fresh)
            write_rows(p, fresh)
            new_items += [n for n in (judge.normalize(kind, r) for r in newly) if n]
            cancelled += len(turned)
    all_items = [it for kind in KINDS for it in load_all(kind)]
    judged = judge.judge(new_items, all_items)
    notice = None
    if errors:
        notice = "일부 수집 실패: " + " / ".join(errors)
    elif baseline:
        notice = f"{', '.join(baseline)} 이력이 없어 오늘은 기준선만 저장했습니다. backfill 실행이 필요합니다."
    write_report(build_data(judged, cancelled, now, notice), judged, now)
    print(f"새로 공개 {len(judged)}건, 해제 {cancelled}건, 실패 {len(errors)}건")
    for e in errors:
        print(f"[실패] {e}")
    return 2 if errors else 0


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["check", "backfill", "daily"], default="daily")
    ap.add_argument("--from", dest="start", default="202101")
    ap.add_argument("--refresh", action="store_true")
    a = ap.parse_args(argv)
    now = datetime.now(KST)
    try:
        key = fetch.load_key()
    except fetch.ApiError as e:
        print(f"[실패] {e}")
        return 2
    if a.mode == "check":
        return mode_check(key, now)
    if a.mode == "backfill":
        return mode_backfill(key, a.start, now, a.refresh)
    return mode_daily(key, now)


if __name__ == "__main__":
    sys.exit(main())
