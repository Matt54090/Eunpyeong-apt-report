"""국토교통부 실거래가 API 호출 (표준 라이브러리만 사용).

인증키는 환경변수 DATA_GO_KR_KEY(Decoding 키)에서 읽는다.
키 값은 로그·예외 메시지·파일 어디에도 쓰지 않는다.
"""
import os
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

BASE = "https://apis.data.go.kr/1613000"
APIS = {
    # kind: (서비스, 오퍼레이션, 설명)
    "apt": ("RTMSDataSvcAptTradeDev", "getRTMSDataSvcAptTradeDev", "아파트 매매 상세"),
    "presale": ("RTMSDataSvcSilvTrade", "getRTMSDataSvcSilvTrade", "아파트 분양권전매"),
}
OK_CODES = {"00", "000"}
HINTS = {
    "30": "등록되지 않은 키이거나 이 API 활용신청이 안 됨 → 공공데이터포털에서 활용신청 확인",
    "22": "일일 호출 한도 초과 → 내일 다시 실행",
    "04": "제공기관(국토부) 응답 실패 → 시간을 두고 다시 실행",
    "05": "응답 시간 초과 → 다시 실행",
}


class ApiError(Exception):
    pass


def load_key():
    key = os.environ.get("DATA_GO_KR_KEY", "").strip()
    if key:
        return key
    # 로컬 시험용: ~/.kr-realestate-data/key.env 에서 KEY 가 들어간 첫 항목
    path = Path.home() / ".kr-realestate-data" / "key.env"
    if path.exists():
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            name, sep, value = line.partition("=")
            if sep and "KEY" in name.upper() and value.strip():
                return value.strip().strip('"')
    raise ApiError("인증키 없음: 환경변수 DATA_GO_KR_KEY 또는 ~/.kr-realestate-data/key.env 필요")


def parse_xml(text):
    """(코드, 메시지, 전체건수, item 목록) 반환. item 은 {태그: 값} dict."""
    try:
        root = ET.fromstring(text)
    except ET.ParseError:
        raise ApiError(f"XML 아님(응답 앞부분: {text[:60]!r})")
    code = (root.findtext(".//resultCode") or root.findtext(".//returnReasonCode") or "").strip()
    msg = (root.findtext(".//resultMsg") or root.findtext(".//returnAuthMsg") or "").strip()
    total = int((root.findtext(".//totalCount") or "0").strip() or 0)
    items = [{c.tag: (c.text or "").strip() for c in it} for it in root.iter("item")]
    return code, msg, total, items


def _get(url, tries=3):
    req = urllib.request.Request(url, headers={"User-Agent": "eunpyeong-apt-report/1.0"})
    last = ""
    for i in range(tries):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.read().decode("utf-8")
        except urllib.error.HTTPError as e:
            last = f"HTTP {e.code}"  # URL(키 포함)은 남기지 않음
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            last = type(e).__name__
        time.sleep(2 * (i + 1))
    raise ApiError(f"접속 실패({last})")


def fetch_month(kind, lawd, ym, key, rows=1000):
    svc, op, label = APIS[kind]
    out, page = [], 1
    while True:
        q = urllib.parse.urlencode({
            "serviceKey": key, "LAWD_CD": lawd, "DEAL_YMD": ym,
            "pageNo": page, "numOfRows": rows,
        })
        code, msg, total, items = parse_xml(_get(f"{BASE}/{svc}/{op}?{q}"))
        if code not in OK_CODES:
            hint = HINTS.get(code.lstrip("0").zfill(2), "")
            raise ApiError(f"{label} {ym}: 오류 {code} {msg} {hint}".strip())
        out += items
        if not items or page * rows >= total:
            return out
        page += 1
        time.sleep(0.2)
