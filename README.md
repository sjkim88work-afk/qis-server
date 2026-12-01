# QIS 서버 — 사내 품질정보시스템

개인 PC에서 쓰던 QIS(HTML) 화면을 그대로 쓰면서, 데이터를 **사내 서버 한 곳**에 두고 품질팀이 함께 쓰는 버전입니다.

> 📘 **[설치 가이드](docs/설치_가이드.md)** — 서버 PC 설치 · 기존 데이터 가져오기 · 계정 · 방화벽 · HTTPS · 백업 · 복원 · 문제 해결 (관리자용)
> 📗 **[사용 가이드](docs/사용_가이드.md)** — 접속 · 로그인 · 권한 · 동시 작업 · 연결 끊김 · 첨부 · 출력 (팀원용)
> 📱 **[Tailscale로 나만 쓰기](docs/Tailscale_개인사용.md)** — 회사 PC 서버를 내 휴대폰 · 노트북에서만 접속 (개인 사용)
> 🏢 **[사내 설치 안내](docs/사내_설치_안내.md)** — 데스크톱 프로그램 설치 · 첫 실행 · 백업 위치 · 여러 명이 쓸 때 · 문제 해결
> 🗄 **[PostgreSQL로 운영하기](docs/PostgreSQL_사내서버.md)** — 사내 IT 서버 정식 설치 · SQLite에서 옮기기(`copydb`) · 백업 · 복원
> ✅ **[업무 규칙](docs/업무_규칙.md)** — 서버가 저장 전에 확인하는 규칙 목록 · 알림만(`warn`) / 거부(`enforce`) 설정
> 📊 **[관계형 표](docs/관계형_표.md)** — 협력사 · 부품 · 불량 · NCR · 입고 표와 PPM 보기(SQL 집계 · 연동용) · `python -m qis check`
> 🔌 **[조회 API](docs/API_v1.md)** — `/api/v1` 로 다른 시스템(Power BI · 엑셀 · 사내 프로그램)이 읽기 · 연동용 열쇠(`python -m qis apikey`)
> 🖥 **[데스크톱 프로그램 (맥 QIS.app · 윈도우 QIS.exe)](docs/데스크톱_프로그램.md)** — 파이썬 설치 없이 더블클릭으로 실행 · 이 PC만 / 사내망 / Tailscale (Releases에서 받기)

- **사내망 전용**: 데이터는 서버 PC의 DB 파일 하나(`data/qis.db`)와 첨부 폴더에만 있고, 외부 인터넷 서비스와 연결하지 않습니다.
- **로그인 · 권한**: 사용자마다 계정이 있고 역할은 세 가지입니다.

  | 역할 | 할 수 있는 일 |
  |---|---|
  | 조회 | 보기 · 검색 · 출력 |
  | 작성 | 불량 · NCR · 귀책 · RCA · 신속대응 · 입고 등록 · 수정, 협력사 · 부품 추가 · 수정 |
  | 관리자 | 작성 + 기준정보 삭제, BOM 교체, 설정, 사용자 · 변경 이력 · 백업 관리 |

- **신속대응 (QRQC 추적표)**: 공정품질 신속대응회의 건을 Exit Criteria 9개 항목(24HR 봉쇄조치 … 14D 교훈 반영)의 R/Y/G 로 추적합니다. 항목별 완료일자 · 확인자 · 상세내용 · 첨부, 조치 · 진행 기록, 회의록 복사. → [사용 가이드 2-1](docs/사용_가이드.md)
- **변경 이력(감사 추적)**: 모든 등록 · 수정 · 삭제 · 첨부 · 로그인을 "누가 · 언제 · 무엇을 · 이전 값 → 새 값"으로 남깁니다.
  - 이력은 DB에서도 고치거나 지울 수 없습니다(트리거로 차단).
  - 기록을 고치면 바로 앞 내용이 이전 버전으로 보관됩니다.
- **동시 작업**: 같은 기록을 두 사람이 고치면 서버가 항목별로 합칩니다.
  - 서로 다른 항목을 고쳤으면 둘 다 남습니다.
  - 같은 항목을 고쳤으면 나중에 저장한 값이 남고, 화면 안내와 함께 이력에 '동시 수정'으로 기록됩니다.
  - 다른 사람의 변경은 15초 안에 화면에 반영됩니다.
- **자동 백업**: 매일 새벽 DB 사본 · 기록 JSON · 첨부 사본을 백업 폴더에 저장합니다. 백업 폴더는 네트워크 드라이브를 권장합니다.
- **데이터 유실 방지**
  - 서버 연결이 끊기거나 로그인이 만료돼도, 고친 내용은 창에 남아 있다가 다시 연결되면 저장됩니다.
  - 지운 첨부는 휴지통 폴더로 옮겨집니다.

## 가장 쉬운 시작 (더블클릭 한 번)

Python 3.11 이상만 설치돼 있으면, 폴더 맨 위의 파일 하나로 설치부터 실행까지 됩니다.

| PC | 실행할 파일 |
|---|---|
| Windows | `start-windows.bat` |
| Mac | `start-mac.command` |

- **처음 실행할 때**
  - 필요한 프로그램을 설치하고 관리자 계정(아이디·이름·비밀번호)을 묻습니다.
  - 서버를 켜고 브라우저를 엽니다.
- **다음부터:** 바로 서버가 켜지고 브라우저가 열립니다. 이미 켜져 있으면 브라우저만 엽니다.
- **접속 주소:** 창에 휴대폰·다른 PC용 주소가 표시됩니다. 창을 닫거나 `Ctrl+C`를 누르면 서버가 멈춥니다.
- **Mac에서 "열지 않음" 경고가 나올 때** (인터넷에서 받은 파일이라 막힘. **휴지통으로 이동은 누르지 말고 완료**를 누릅니다). 아래 중 하나로 엽니다.
  1. **시스템 설정 › 개인정보 보호 및 보안**을 엽니다. 아래쪽 보안 항목에서 `start-mac.command`의 **그래도 열기**를 누르고 다시 더블클릭합니다.
  2. 터미널에서 한 번만 실행합니다. 그다음부터는 더블클릭으로 열립니다.
     ```
     xattr -dr com.apple.quarantine ~/Downloads/qis-server
     ```
     (경로는 압축을 푼 폴더)
  3. 터미널에서 `bash ~/Downloads/qis-server/start-mac.command`로 바로 실행합니다.

아래의 `scripts/windows/` 방법도 그대로 쓸 수 있습니다. 자동 시작 등록(`register_startup.bat`)은 그쪽 파일을 씁니다.

## 설치 (Windows 서버 PC)

1. **Python 3.11 이상**을 설치합니다([python.org](https://www.python.org)). 설치할 때 *Add python.exe to PATH*를 체크하세요.
2. 이 폴더(`qis-server`)를 서버 PC에 복사합니다. 예: `D:\QIS\qis-server`
3. `scripts\windows\install.bat`을 실행합니다. 프로그램을 설치하고 첫 관리자 계정을 만듭니다.
   - 서버 PC에서 인터넷이 안 되면, 인터넷 되는 PC에서 다음 명령으로 받은 `wheels` 폴더를 함께 복사합니다.
     ```
     pip download -r requirements.txt -d wheels
     ```
4. `scripts\windows\run.bat`으로 실행한 뒤, 브라우저에서 `http://서버PC이름:8080` 으로 접속합니다.
5. 다른 PC에서 접속하려면 서버 PC 방화벽을 엽니다. 관리자 권한 명령 창에서 실행합니다.
   ```
   netsh advfirewall firewall add rule name="QIS" dir=in action=allow protocol=TCP localport=8080
   ```
6. PC가 켜질 때 자동으로 실행하려면 `scripts\windows\register_startup.bat`을 관리자 권한으로 실행합니다.

## 처음 설정

| 할 일 | 방법 |
|---|---|
| 기존 QIS 데이터 가져오기 | 개인 QIS에서 **설정 › 데이터 · 백업 › 지금 백업**으로 받은 JSON(사진 포함)을 준비합니다. 관리 화면 › 백업 · 데이터 › **기존 QIS 데이터 가져오기**에서 선택하거나, 명령 `python -m qis import 백업파일.json`을 씁니다. **빈 서버에 한 번만** 가져올 수 있습니다. 사진 정보만 든 파일(`QMS_data.json`)로 가져와 사진이 비었다면 관리 화면 › 백업 · 데이터 › **빠진 사진 채우기**로 나중에 채웁니다. |
| 사용자 추가 | QIS 상단 **관리** › 사용자에서 아이디 · 이름 · 역할 · 임시 비밀번호를 넣습니다. 처음 로그인하면 본인 비밀번호로 바꾸게 됩니다. |
| 회사 정보 · 기준값 | 관리자가 QIS **설정**에서 바꿉니다 (작성 권한은 설정 탭이 보이지 않음). |

## 설정 파일 (`data/qis.json`)

| 항목 | 기본값 | 설명 |
|---|---|---|
| `port` | 8080 | 접속 포트 |
| `db_url` | (비움) | 비우면 SQLite(`data/qis.db`). `sqlite:///경로/qis.db`로 다른 파일 지정 가능. `postgresql://…`이면 PostgreSQL ([안내](docs/PostgreSQL_사내서버.md)) |
| `rules_mode` | `warn` | 업무 규칙 확인 방식 — `warn`(저장하고 알림) · `enforce`(거부) · `off` ([안내](docs/업무_규칙.md)) |
| `ssl_certfile` · `ssl_keyfile` | (비움) | 사내 인증서 파일 경로. 둘 다 넣으면 HTTPS로 실행됩니다 |
| `backup_dir` | `data/backup` | 백업 폴더. 다른 PC · 네트워크 드라이브 권장 (예: `\\\\fileserver\\QIS백업`) |
| `backup_keep` | 30 | 날짜별 DB 사본 보관 개수 |
| `backup_hour` | 2 | 매일 이 시각 이후 첫 확인 때 백업 |
| `session_hours` | 12 | 마지막 사용 후 로그인 유지 시간 |
| `login_max_fail` · `login_lock_minutes` | 5 · 10 | 연속 실패 시 잠금 |
| `max_file_mb` | 30 | 첨부 1개 최대 크기 |
| `max_request_mb` | 100 | 요청 1건 최대 크기 (관리자 가져오기는 제한 없음) |

설정을 바꾼 뒤에는 서버를 다시 시작합니다.

## 백업 · 복원

백업 폴더에는 세 가지가 쌓입니다.

| 폴더 | 내용 | 쓰임 |
|---|---|---|
| `db/qis_YYYYMMDD_HHMM.sqlite` | DB 전체 사본 | 복원용 |
| `json/QIS_서버백업_YYYYMMDD.json` | 기록 전체 | 서버를 쓸 수 없을 때 개인 QIS 화면에서 *백업으로 교체*로 열어 조회 |
| `files/` | 첨부 사본 | 새 파일만 복사하고, 지우지 않음 |

**복원 순서**

1. 서버를 멈춥니다(서버 창을 닫거나 `Ctrl+C`).
2. 아래 명령을 실행합니다. 백업 파일을 검사하고 건수를 보여 준 뒤, 확인하면 복원합니다.
   ```
   python -m qis restore 백업폴더/db/qis_YYYYMMDD_HHMM.sqlite
   ```
   - 지금 DB(`qis.db` · `qis.db-wal` · `qis.db-shm`)는 지우지 않고 `data/restore_before_시각/`에 보관합니다.
   - 백업 폴더의 `files/`에서 지금 없는 첨부만 채웁니다(있는 첨부는 덮어쓰지 않음).
3. 서버를 다시 시작하고, 열려 있던 사용자 화면은 모두 새로고침(F5)합니다.

> `qis.db`만 손으로 바꾸면 안 됩니다. 서버가 강제 종료된 뒤에는 `qis.db-wal`에 최근 변경이 남아 있어, 그 내용이 복원한 파일 위에 다시 적용됩니다.

관리 화면 › 백업 · 데이터에서 **지금 백업**, **내보내기(JSON)**를 할 수 있습니다.

## 명령

```
python -m qis init                      처음 설치 (설정 파일 · 첫 관리자)
python -m qis serve                     서버 실행
python -m qis import 백업.json           기존 QIS 백업 가져오기 (빈 서버)
python -m qis backup                    지금 백업
python -m qis restore 백업.sqlite         백업으로 복원 (서버를 멈춘 뒤 · 지금 DB는 보관)
python -m qis adduser 아이디 --name 이름 --role editor|viewer|admin
python -m qis resetpw 아이디             비밀번호 초기화 (관리자 비밀번호 분실 시)
python -m qis set host 127.0.0.1         설정 바꾸기 (이 예: 이 PC 안에서만 받기)
```

## 보안 요약

- **비밀번호**
  - scrypt 해시로만 저장합니다.
  - 8자 이상 · 영문+숫자여야 하고, 아이디를 포함할 수 없습니다.
  - 5회 실패하면 10분 동안 잠깁니다.
- **세션**
  - 쿠키는 HttpOnly · SameSite=Strict입니다.
  - DB에는 토큰 해시만 저장합니다.
  - 권한이 바뀌거나 사용이 중지되면 즉시 로그아웃됩니다.
- **위조 요청 차단**: 변경 요청은 전용 헤더가 있어야 처리합니다.
- **화면 보안 정책(CSP)**
  - 외부 사이트로 데이터를 보내거나 외부 스크립트를 불러올 수 없습니다.
  - 화면은 문자열 코드 실행(eval)을 쓰지 않습니다.
- **권한은 서버에서 검사**: 화면을 조작해도 권한 밖의 저장은 거부됩니다.
- **이력**: 변경 이력은 추가만 가능합니다(수정 · 삭제 불가). 내보내기 · 백업도 기록됩니다.

## 다음 단계 (2차)

- 회사 계정 로그인(Active Directory / Microsoft Entra ID) 연동
- 승인 흐름: 귀책 판정 · NCR 발행 · 종결 시 팀장 승인, 종결 기록 잠금
- 회신 기한 임박 · 초과 메일 알림 (텔레그램 아침 요약은 1.3.0에서 제공 — 관리 › 알림)
- 단가 · COPQ 금액 조회 권한 분리
- ~~사용자 증가 시 PostgreSQL로 이전~~ → 지원함: `qis/db/postgres.py` + `python -m qis copydb` ([안내](docs/PostgreSQL_사내서버.md))

## DB 구조

- DB 관련 코드는 `qis/db/`에만 있습니다.
  - `base.py`: 공통 기능과 SQL 작성 규칙
  - `sqlite.py`: SQLite 구현 (기본) · `postgres.py`: PostgreSQL 구현
  - `schema2.py`: 관계형 표 정의 (두 DB 공통) — 갱신은 `qis/relational.py`
  - `__init__.py`: `db_url` 설정으로 구현을 고르는 `open_db`
- 다른 모듈(store · auth · files · backup · app)은 `open_db(cfg)`로 받은 DB의 공통 기능만 씁니다.
- `tests/test_db.py`가 `qis/db/` 밖에 SQLite 전용 문법(`INSERT OR REPLACE`, `json_extract`, `lastrowid`, `PRAGMA` 등)이 들어오면 실패시킵니다. 그래서 PostgreSQL 구현을 추가할 때 다른 파일은 고칠 필요가 없습니다.
- 테이블을 바꿀 때는 각 구현의 `MIGRATIONS`에 같은 번호로 추가합니다. 서버를 시작하면 아직 적용하지 않은 번호만 적용됩니다.

## 개발 · 시험

```
pip install -r requirements.txt pytest httpx playwright
python -m pytest -q                         # API 시험
python tests/e2e_browser.py tests/sample_backup.json       # 화면 시험 (두 사람 동시 작업 · 권한 · 끊김 · 만료 · 관리 화면)
python tests/e2e_browser.py tests/sample_backup.json --only issue,ncr   # 화면 시험 일부만 (이름은 --list · 내용은 tests/e2e_parts/)
```

화면(`qis/web/index.html`)은 **서버판 전용**입니다 (v2.0.0 부터). 서버 없이 이 파일을 직접 열면 안내만 나옵니다 — 혼자 쓰는 경우에는 데스크톱 프로그램의 ‘이 PC 혼자 쓰기’ 를 씁니다. 예전 단일 파일판과 같은 소스에서 나왔습니다. 서버에서 열리면 서버 모드로 동작합니다.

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
