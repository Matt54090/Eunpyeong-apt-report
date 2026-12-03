"""새로 공개된 거래 찾기 + 신고가 판정.

정의(plan.md 2절):
- 같은 상품 = 같은 종류(매매/분양권) + 같은 단지 + 같은 전용면적(소수 첫째 자리)
- 신고가   = 이전 정상 거래 최고가보다 높음, 같으면 동일가
- 새로 공개 = 저장해 둔 같은 달 자료에 없던 행(행 개수까지 비교)
"""
from collections import Counter, defaultdict

# 등기 후 채워지거나 바뀌는 필드(aptDong, rgstDate, cdealType 등)는 키에서 뺀다.
KEY_FIELDS = ("aptSeq", "aptNm", "umdNm", "jibun", "excluUseAr", "floor",
              "dealYear", "dealMonth", "dealDay", "dealAmount")


def row_key(raw):
    return tuple(raw.get(f, "") for f in KEY_FIELDS)


def is_cancelled(raw):
    return raw.get("cdealType", "").strip().upper() == "O"


def normalize(kind, raw):
    try:
        price = int(raw["dealAmount"].replace(",", "").strip())
        area = float(raw["excluUseAr"])
        y, m, d = int(raw["dealYear"]), int(raw["dealMonth"]), int(raw["dealDay"])
    except (KeyError, ValueError):
        return None
    complex_key = raw.get("aptSeq") or f'{raw.get("aptNm", "")}|{raw.get("umdNm", "")}|{raw.get("jibun", "")}'
    return {
        "kind": kind,
        "key": row_key(raw),
        "product": (kind, complex_key, round(area, 1)),
        "name": raw.get("aptNm", ""),
        "dong": raw.get("umdNm", ""),
        "price": price,
        "area": area,
        "floor": raw.get("floor", ""),
        "date": f"{y:04d}-{m:02d}-{d:02d}",
        "cancelled": is_cancelled(raw),
        "direct": "직거래" in raw.get("dealingGbn", ""),
    }


def diff_month(old_rows, new_rows):
    """(새로 공개된 행, 해제로 바뀐 행). old_rows 가 None 이면 첫 수집이라 새 행 없음으로 본다."""
    if old_rows is None:
        return [], []
    left = Counter(row_key(r) for r in old_rows)
    newly = []
    for r in new_rows:
        k = row_key(r)
        if left[k] > 0:
            left[k] -= 1
        else:
            newly.append(r)
    was_cancelled = Counter(row_key(r) for r in old_rows if is_cancelled(r))
    turned = []
    for r in new_rows:
        k = row_key(r)
        if is_cancelled(r):
            if was_cancelled[k] > 0:
                was_cancelled[k] -= 1
            elif r not in newly:
                turned.append(r)
    return newly, turned


def judge(new_items, all_items):
    """new_items 각각에 prev_max, delta 를 붙여 돌려준다(해제 건 제외).
    delta: None=비교할 이전 거래 없음, 0=동일가, 양수=신고가, 음수=이전 최고가보다 낮음."""
    by_product = defaultdict(list)
    for it in all_items:
        if not it["cancelled"]:
            by_product[it["product"]].append(it)
    out = []
    for it in new_items:
        if it["cancelled"]:
            continue
        prior = [p for p in by_product[it["product"]] if p["date"] <= it["date"]]
        # 자기 자신 한 건은 비교 대상에서 뺀다
        for i, p in enumerate(prior):
            if p["key"] == it["key"]:
                del prior[i]
                break
        prev_max = max((p["price"] for p in prior), default=None)
        delta = None if prev_max is None else it["price"] - prev_max
        out.append({**it, "prev_max": prev_max, "delta": delta})
    return out
