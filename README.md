# 은평구 아파트 신고가 리포트

매일 07:37 KST(GitHub Actions)에 서울 은평구 아파트 **매매·분양권** 실거래 중 새로 공개된 거래를 모아 신고가를 판정하고, HTML 리포트를 GitHub Pages에 게시합니다.

- 데이터: 국토교통부 아파트 매매 상세(`RTMSDataSvcAptTradeDev`), 아파트 분양권전매(`RTMSDataSvcSilvTrade`) — 공공데이터포털
- 인증: 공공데이터포털 일반 인증키(Decoding) 1개 → 저장소 Secret `DATA_GO_KR_KEY`
- 외부 패키지 없음(Python 3.10+ 표준 라이브러리)

## 폴더
| 경로 | 내용 |
|---|---|
| `report/` | 코드(`fetch` 호출 · `judge` 판정 · `daily` 실행 · `template.html` 화면) |
| `수집/apt/`, `수집/presale/` | 계약월별 원자료 CSV(API 응답 그대로, UTF-8 BOM) |
| `산출/index.html` | 최신 리포트(Pages 첫 화면) |
| `산출/archive/YYYYMMDD.html` | 날짜별 리포트 |
| `산출/new_trades/YYYYMMDD.csv` | 그날 새로 공개된 거래와 판정값(이전 최고가·차이) |

## 처음 설정
1. Secret 등록(키는 화면에 보이지 않게 입력): `gh secret set DATA_GO_KR_KEY --repo <소유자>/<저장소>`
2. Settings → Pages → Source: **GitHub Actions**
3. Actions → 「은평구 신고가 리포트」 → Run workflow
   1. `check` — 접속·활용신청 점검. 로그에 `[정상]` 두 줄이 나와야 함
   2. `backfill` (start `202101`) — 이력 채우기, 약 144회 호출. 신고가는 2021-01 이후 이력 안에서의 최고가 기준
   3. `daily` — 첫 리포트 생성. 이후는 매일 자동

## 로컬에서 시험
```powershell
$env:PYTHONUTF8=1
python -m unittest discover -s tests      # 오프라인 테스트
python -m report.daily --mode check        # 키: 환경변수 또는 ~/.kr-realestate-data/key.env
```

## 판정 규칙
- 같은 상품 = 종류(매매/분양권) + 단지(`aptSeq`) + 전용면적(소수 첫째 자리)
- 신고가 = 계약일 기준 이전 정상 거래 최고가보다 높음 / 같으면 동일가 / 이전 거래 없으면 판정 안 함
- 해제(`cdealType=O`) 거래는 비교와 집계에서 제외
- 새로 공개 = 저장된 같은 달 CSV에 없던 행. 등기 후 바뀌는 필드(동·등기일)는 비교 키에서 제외
- 59㎡ = 전용 50 이상 65 미만, 84㎡ = 75 이상 90 미만

출처: 국토교통부 실거래가 공개자료(공공데이터포털)
