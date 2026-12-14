# QIS — 혼자 쓰는 품질정보시스템

이슈 · 불량 · NCR · 귀책 · RCA · 신속대응(QRQC) · 정기검사 · 입고 · 협력사 · 부품을 관리하는 데스크톱 프로그램입니다. 메인화면의 대분류(이슈 관리 · 부적합 관리 · 정기검사 관리)에서 시작합니다.
데이터는 내 PC에만 저장하고, 프로그램은 이 PC(`127.0.0.1`)에서만 열립니다. 모든 수정은 변경 이력에 남습니다.

## 설치

GitHub 저장소의 **Releases**에서 내 PC에 맞는 파일을 받습니다. 파이썬은 설치하지 않아도 됩니다.

| PC | 받을 파일 |
|---|---|
| 맥 (Apple Silicon) | `QIS-mac.zip` |
| 윈도우 10 · 11 | `QIS-windows.zip` |

압축 풀기 · 처음 열 때의 경고 · 업데이트는 [데스크톱 프로그램 안내](docs/데스크톱_프로그램.md)를 보세요.

## 첫 실행

설정 없이 바로 QIS 화면이 열립니다. 변경 이력에는 PC 계정 이름이 남습니다. 담당자 이름과 포트는 메뉴 **설정 › 프로그램 설정**의 **접속**에서 바꿉니다.

| PC | 데이터 폴더 |
|---|---|
| 맥 | `~/Library/Application Support/QIS` |
| 윈도우 | `%LOCALAPPDATA%\QIS` |

## 백업 · 복원 · 가져오기

- **자동 백업:** 하루 한 번, 새벽 2시 이후 처음 켜져 있을 때 백업 폴더에 저장합니다. 메뉴 **파일 › 지금 백업**으로 바로 할 수도 있습니다.

  | 백업 폴더 안 | 내용 | 쓰임 |
  |---|---|---|
  | `db/qis_YYYYMMDD_HHMM.sqlite` | DB 전체 사본 (PostgreSQL은 `.dump`) | 복원용 |
  | `json/QIS_서버백업_YYYYMMDD.json` | 기록 전체 | QIS를 쓸 수 없을 때 개인판 HTML에서 *백업으로 교체*로 열어 조회 |
  | `files/` | 첨부 사본 | 새 파일만 복사하고, 삭제하지 않음 |

- **복원:** 메뉴 **파일 › 백업에서 복원**을 누르고 `db/` 안의 파일을 고릅니다. 지금 DB는 데이터 폴더의 `restore_before_날짜` 폴더에 보관합니다.
  - 명령으로 복원할 때는 QIS를 닫은 뒤 `python -m qis restore 백업.sqlite`를 실행합니다.
  - `qis.db`만 손으로 바꾸면 안 됩니다. `qis.db-wal`에 남은 최근 변경이 복원한 파일 위에 다시 적용될 수 있습니다.
- **가져오기:** 메뉴 **파일**에서 개인판 HTML 백업(JSON)이나 서버판 `data` 폴더를 가져옵니다. 자세한 것은 [데스크톱 프로그램 안내](docs/데스크톱_프로그램.md)를 보세요.

## 설정 파일 (`qis.json`)

데이터 폴더에 있습니다. 바꾼 뒤에는 QIS를 다시 시작합니다.

| 항목 | 기본값 | 설명 |
|---|---|---|
| `port` | 8080 | 접속 포트 |
| `db_url` | (비움) | 비우면 SQLite(데이터 폴더의 `qis.db`). `sqlite:///경로/qis.db`로 다른 파일 지정. `postgresql://…`이면 PostgreSQL ([안내](docs/PostgreSQL_사내서버.md)) |
| `backup_dir` | (비움) | 백업 폴더. 비우면 데이터 폴더의 `backup` |
| `backup_keep` | 30 | 날짜별 DB 사본 보관 개수 |
| `backup_hour` | 2 | 매일 이 시각 이후 첫 확인 때 백업 |
| `max_record_mb` | 5 | 기록 1건 최대 크기 (BOM은 별도) |
| `max_bom_mb` | 60 | BOM 최대 크기 |
| `max_file_mb` | 30 | 첨부 1개 최대 크기 |
| `max_request_mb` | 100 | 요청 1건 최대 크기 (가져오기는 제한 없음) |
| `company` | (비움) | 회사 이름 |
| `rules_mode` | `warn` | 업무 규칙 확인 방식: `warn`(저장하고 알림) · `enforce`(거부) · `off` ([안내](docs/업무_규칙.md)) |

## 명령

소스에서 실행할 때 씁니다 (Python 3.11 이상, `pip install -r requirements.txt`). 데이터 폴더는 `--data` 또는 환경변수 `QIS_DATA_DIR`로 정하고, 기본은 실행 위치의 `data`입니다.

```
python -m qis init                      처음 설치 (데이터 폴더 · 설정 파일)
python -m qis serve                     QIS 실행 (이 PC에서만 접속)
python -m qis import 백업.json           기존 QIS 백업 가져오기 (빈 DB)
python -m qis backup                    지금 백업
python -m qis restore 백업.sqlite         백업으로 복원 (QIS를 닫은 뒤 · 지금 DB는 보관)
python -m qis copydb 대상_db_url         지금 DB를 다른 빈 DB로 옮기기 (QIS를 닫은 뒤)
python -m qis check                     관계형 표 점검 (--rebuild 로 다시 만들기)
python -m qis set 항목 값                 설정 바꾸기 (예: set port 8090)
```

## 문서

- [데스크톱 프로그램](docs/데스크톱_프로그램.md): 설치 · 데이터 위치 · 백업 · 가져오기 · 업데이트
- [업무 규칙](docs/업무_규칙.md): 저장 전에 확인하는 규칙
- [관계형 표](docs/관계형_표.md): 협력사 · 부품 · 불량 · NCR · 입고 표와 PPM 보기
- [조회 API](docs/API_v1.md): 같은 PC의 엑셀 · Power BI가 읽는 `/api/v1`
- [Claude 연동 (MCP)](docs/MCP_연동.md): Claude 데스크톱 앱이 QIS를 읽는 확장 `QIS.mcpb`
- [PostgreSQL](docs/PostgreSQL_사내서버.md): SQLite에서 옮기기 · 백업 · 복원

## 개발 · 시험

```
pip install -r requirements.txt pytest httpx playwright
python -m pytest -q                         # API 시험
python tests/e2e_browser.py tests/sample_backup.json       # 화면 시험
python tests/e2e_browser.py tests/sample_backup.json --only issue,ncr   # 화면 시험 일부만 (이름은 --list · 내용은 tests/e2e_parts/)
```

화면(`qis/web/index.html`)은 **프로그램 전용**입니다 (v2.0.0 부터). QIS를 켜지 않고 이 파일을 직접 열면 안내만 나옵니다. 예전 단일 파일판과 같은 소스에서 나왔습니다.

## 화면 소스 고치기 (개발)

QIS 화면은 `qis/web/index.html` **한 파일**로 동작합니다(서버 없이 열기 · 공유 파일 만들기 때문). 소스는 `qis/web/src/`에 나뉘어 있습니다.

```
qis/web/src/head.html      <head> 안 (메타 · 아이콘)
qis/web/src/css/NN-*.css   스타일 (번호 순서로 합침)
qis/web/src/body.html      화면 뼈대 HTML
qis/web/src/js/NN-*.js     스크립트 (번호 순서로 한 <script> 안에 합침 — 전역 범위 공유)
```

고친 뒤 `python scripts/build_web.py`로 합치고 **src/ 와 index.html 을 함께 커밋**합니다. 둘이 다르면 시험(`tests/test_web_build.py`)이 실패합니다.
JS 원본은 포매터로 줄을 맞춥니다: `npx prettier@3 --write "qis/web/src/js/*.js"` (설정 `.prettierrc`). 화면 조각(템플릿)은 한 줄에 몰아 쓰지 않습니다 — 큰 `${ 식 }` 은 줄을 바꿔 씁니다. 리팩토링 전후의 화면 비교는 `python tests/layout_snapshot.py`.

## 저작권

© 2026 김선중. All rights reserved. QIS는 저작자가 개인적으로 만든 소프트웨어이며, 재직 중인 회사와 임직원의 사내 품질 업무 사용을 허락합니다. 자세한 조건은 [LICENSE](LICENSE), 사용한 오픈소스 구성요소는 [NOTICE](NOTICE)를 보세요.
