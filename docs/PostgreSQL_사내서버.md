# PostgreSQL로 운영하기 (사내 IT 서버 정식 설치)

기본 DB는 파일 하나(`data/qis.db`, SQLite)입니다. 부서 전체가 쓰고 IT 부서가 DB를 관리하는 환경이면 PostgreSQL로 옮길 수 있습니다.
화면과 사용 방법은 같습니다. 바뀌는 것은 데이터를 두는 곳뿐입니다.

| | SQLite (기본) | PostgreSQL |
|---|---|---|
| 데이터 위치 | 서버 PC의 `data/qis.db` | 사내 DB 서버 |
| 맞는 규모 | 팀 단위 (수십 명) | 부서 · 공장 단위, IT 부서가 DB를 백업 · 점검 |
| 설치 | 추가 설치 없음 | PostgreSQL 14 이상 + `requirements-postgres.txt` |
| DB 백업 파일 | `backup/db/qis_….sqlite` | `backup/db/qis_….dump` (pg_dump) |
| 데스크톱 프로그램 | 사용 | 사용하지 않음 (서버판 전용) |

첨부 파일(사진 · 문서)은 두 경우 모두 `data/files` 폴더에 있습니다. DB를 옮겨도 이 폴더는 그대로 씁니다.

## 1. IT 부서에 요청할 것

- PostgreSQL 14 이상의 **빈 DB 하나**와 **QIS 전용 계정 하나** (그 DB의 소유자). 예: DB `qis`, 계정 `qis_app`
  ```sql
  CREATE ROLE qis_app LOGIN PASSWORD '…';
  CREATE DATABASE qis OWNER qis_app ENCODING 'UTF8';
  ```
- QIS 서버 PC에서 DB 서버 5432 포트로 접속 허용
- QIS 서버 PC에 PostgreSQL 클라이언트 도구(`pg_dump` · `pg_restore`) 설치. DB 서버와 같거나 높은 버전

## 2. 옮기는 순서 (SQLite → PostgreSQL)

1. 서버를 멈춥니다. 먼저 `python -m qis backup`으로 백업합니다.
2. 패키지를 설치합니다.
   ```
   .venv\Scripts\pip install -r requirements-postgres.txt
   ```
3. 데이터를 옮깁니다. 기록 · 이전 버전 · 변경 이력 · 사용자(비밀번호 포함) · 변경 순번을 그대로 복사하고, 표마다 건수를 원본과 비교합니다.
   ```
   .venv\Scripts\python -m qis copydb "postgresql://qis_app:비밀번호@DB서버:5432/qis" --switch
   ```
   - 대상 DB는 비어 있어야 합니다. 건수가 다르면 아무것도 옮기지 않습니다.
   - `--switch`를 주면 `data\qis.json`의 `db_url`을 새 주소로 바꿉니다.
   - 비밀번호를 설정 파일에 두지 않으려면 `--switch`를 빼고, 서버를 시작할 때 환경변수 `QIS_DB_URL`로 주소를 넘깁니다.
4. 서버를 시작합니다. 모든 사용자는 다시 로그인합니다.
5. 확인이 끝날 때까지 원래 `data\qis.db`는 지우지 않습니다.

**되돌리기:** 서버를 멈추고 `python -m qis set db_url ""`을 실행하면 원래 `qis.db`를 다시 씁니다. 옮긴 뒤에 입력한 내용까지 가져오려면 `qis.db`를 다른 이름으로 바꾼 다음 `python -m qis copydb sqlite:///qis.db --switch`를 실행합니다.

## 3. 백업 · 복원

- 자동 백업 · **지금 백업**은 전과 같습니다. DB 사본은 `pg_dump`로 만듭니다. `pg_dump`가 PATH에 없으면 환경변수 `QIS_PG_DUMP`에 경로를 넣습니다.
- IT 부서의 DB 서버 백업과 별도로, QIS 백업 폴더(네트워크 드라이브 권장)에도 사본이 남습니다.
- 복원은 서버를 멈춘 뒤 실행합니다. `python -m qis restore`는 SQLite 전용입니다.
  ```
  pg_restore --clean --if-exists --no-owner -d "postgresql://qis_app:비밀번호@DB서버:5432/qis" "백업폴더\db\qis_YYYYMMDD_HHMM.dump"
  ```
  변경 이력은 지우거나 고칠 수 없게 DB가 막고 있습니다. 그래서 복원은 표를 새로 만드는 `--clean` 방식으로만 됩니다.

## 4. 알아둘 것

- 암호화 접속이 필요하면 주소 뒤에 `?sslmode=verify-full&sslrootcert=인증서경로`를 붙입니다.
- DB 서버가 다시 시작되면 QIS 서버는 다음 요청 때 자동으로 다시 연결합니다. 그 순간 저장하던 한 건은 화면에 남아 있다가 다시 저장됩니다.
- 변경 이력 보호: 수정 · 삭제 · 비우기(TRUNCATE)를 DB 트리거가 막습니다. DB 관리자 계정은 트리거를 끌 수 있으므로, 심사 대응용으로는 QIS 계정(`qis_app`)에 관리자 권한을 주지 않습니다.
- 시험: `QIS_TEST_PG_URL=postgresql://… python -m pytest -q tests/test_postgres.py` (자세한 것은 `tests/conftest.py`)
