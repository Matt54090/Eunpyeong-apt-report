# CLAUDE.md

서울 은평구 아파트 **매매·분양권** 실거래를 매일 수집해 신고가를 판정하고, HTML 리포트를 GitHub Pages에 게시하는 저장소다. 실행은 GitHub Actions가 맡는다. 코드는 Python 3.10+ 표준 라이브러리만 쓴다(외부 패키지 없음).

- 리포트: https://matt54090.github.io/Eunpyeong-apt-report/
- 계획·결정 기록: `plan.md` / 사용법: `README.md`
- 데이터 출처: 국토교통부 실거래가 공개자료(공공데이터포털)

## 명령
```bash
python -m unittest discover -s tests          # 오프라인 테스트(키·네트워크 불필요)
python -m report.daily --mode check            # API 접속·활용신청·응답 필드 점검(1개월)
python -m report.daily --mode backfill --from 202101   # 이력 채우기, 이미 있는 달은 건너뜀(--refresh로 다시 받기)
python -m report.daily --mode daily            # 최근 3개월 재수집 → 판정 → 산출/ 에 HTML
```
- 인증키: 환경변수 `DATA_GO_KR_KEY`(공공데이터포털 Decoding 키). Actions에서는 저장소 Secret에서 읽는다. 로컬에서는 `~/.kr-realestate-data/key.env`(kr-realestate-data 스킬과 같은 위치)를 쓴다.
- Windows에서는 `$env:PYTHONUTF8=1`을 먼저 설정한다.
- 종료 코드: 0 정상, 2 수집 실패. 실패해도 daily는 알림 띠를 붙인 HTML을 만든다.

## 구조
| 경로 | 역할 |
|---|---|
| `report/fetch.py` | API 호출(`fetch_month`), XML 파싱, 오류코드 안내. 키를 로그·예외에 남기지 않는다 |
| `report/judge.py` | `diff_month`(새로 공개된 행), `judge`(이전 최고가·차이), `normalize` |
| `report/daily.py` | 설정 상수, 모드별 실행, `build_data`(화면 데이터), `render` |
| `report/template.html` | 디자인. `/*DATA_START*/ … /*DATA_END*/` 사이를 JSON으로 바꿔 넣는다 |
| `.github/workflows/daily.yml` | cron `37 22 * * *`(07:37 KST), 수동 실행 모드 check/backfill/daily, 데이터 커밋 후 Pages 배포 |
| `수집/apt/`, `수집/presale/` | 계약월별 원자료 CSV(API 필드 그대로, UTF-8 BOM). 판정 이력의 원본 |
| `산출/` | `index.html`(최신), `archive/YYYYMMDD.html`, `new_trades/YYYYMMDD.csv`(그날 판정값) |

API: 아파트 매매 상세 `RTMSDataSvcAptTradeDev`, 분양권전매 `RTMSDataSvcSilvTrade`(`apis.data.go.kr/1613000`). 은평구 `LAWD_CD=11380`. 개발계정 한도는 API당 하루 1만 회다.

## 판정 규칙 (바꾸면 plan.md도 고칠 것)
- 같은 상품: 종류(매매/분양권) + 단지(`aptSeq`) + 전용면적(소수 1자리). 분양권 응답에는 `aptSeq`가 없어서 `단지명|법정동|지번`을 쓴다.
- 신고가: 계약일 기준으로 이전 정상 거래 최고가보다 높으면 신고가, 같으면 동일가(신고가 표에 함께 표시). 이전 거래가 없으면 판정하지 않는다.
- 해제(`cdealType=O`)는 비교와 집계 모두에서 뺀다.
- 새로 공개: 저장된 같은 달 CSV에 없던 행이다. API에 신고일 필드가 없어서 이렇게 판정한다. 비교 키(`judge.KEY_FIELDS`)에서는 등기 후 바뀌는 필드(`aptDong`, `rgstDate`, `cdealType`)를 뺀다.
- 이력 시작은 2021-01(사용자 결정)이다. 2021-01 이전 최고가는 비교하지 않는다.
- 면적은 전용㎡ 정수로 버려서 표시한다(59.97→59㎡). 평은 쓰지 않는다(공급면적이라 계산 불가).
- 59㎡ 표 = 전용 50 이상 65 미만, 84㎡ 표 = 75 이상 90 미만(`daily.AREA_BANDS`, 조정 검토 중).

## 주의 (실제로 겪은 문제)
- 워크플로에서 경로가 없을 수 있는 `git add`에 `|| true`를 붙이지 말 것. 경로 하나가 없으면 git add 전체가 실패하고, 오류가 가려져 데이터가 커밋되지 않는다. 지금은 있는 폴더만 add한다.
- 워크플로는 `concurrency`로 한 번에 하나만 돈다. backfill은 이미 있는 달을 건너뛰므로, 시작월을 바꾸려면 진행 중인 실행을 취소한 뒤 다시 실행한다.
- 워크플로가 돌고 있을 때 코드를 push하지 말 것. 커밋 단계에 `git pull --rebase`가 있지만, push 전에 실행 중인 워크플로가 없는지 먼저 확인한다.
- 저장소 이름은 대문자로 시작하는 `Matt54090/Eunpyeong-apt-report`다.
- 판정 로직을 고친 뒤에는 `수집/` 실데이터로 신고가 2~3건을 골라, 판정 코드를 쓰지 않은 별도 계산으로 이전 최고가를 대조한다.
- 키 값은 어디에도 출력하거나 저장하지 않는다. URL에 키가 들어가므로 요청 URL을 로그에 남기지 말 것.

## 작업 방식
- 답변은 한국어로 쓰고, 결론에는 근거를 [검증]/[추론]/[미확인]으로 구분해 표시한다.
- 구현 전에 `plan.md`를 고치고, 계획과 달라지면 그 단계에서 함께 고친다.
- push 등 외부 반영은 사용자 확인 후에 한다.
- 다른 AI로 넘길 때는 `.handoff/HANDOFF.md`를 쓴다(session-handoff 스킬).
