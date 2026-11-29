# 조회 API (`/api/v1`)

다른 시스템(Power BI, 엑셀, 사내 프로그램)이 QIS 데이터를 읽는 주소입니다. [관계형 표](관계형_표.md)를 읽습니다.

- **읽기 전용입니다.** 저장은 QIS 화면으로만 합니다. 규칙 확인, 변경 이력, 동시 수정 처리가 화면의 저장 경로에 있기 때문입니다.
- 지운 기록은 나오지 않습니다.
- 코드: `qis/routes/v1.py`(주소) · `qis/query.py`(조회) · `qis/apikeys.py`(열쇠) · 시험: `tests/test_v1.py`

## 1. 연동용 열쇠

서버 PC에서 만듭니다.

```
python -m qis apikey add "Power BI"     열쇠 만들기 — 열쇠는 이때 한 번만 보입니다
python -m qis apikey list               목록 (이름표 · 이름 · 마지막 사용 · 상태)
python -m qis apikey revoke 이름표      폐기 — 그 열쇠로는 바로 읽을 수 없게 됩니다
```

- 요청 헤더에 넣습니다: `Authorization: Bearer qis_…`
- 열쇠로는 `/api/v1` 조회만 됩니다. 화면용 API, 저장, 관리 기능은 안 됩니다.
- 서버에는 열쇠의 해시(SHA-256)만 남습니다. 열쇠를 잃어버리면 폐기하고 새로 만듭니다.
- 쓰는 곳마다 열쇠를 따로 만드세요. 한 곳만 폐기할 수 있습니다.
- 만들기와 폐기는 변경 이력에 남습니다.
- 사내망 밖으로 나가는 연동이면 HTTPS를 켠 뒤에 쓰세요. HTTP에서는 열쇠가 그대로 보입니다.

브라우저로 QIS에 로그인한 상태에서도 같은 주소를 열 수 있습니다 (모든 권한).

## 2. 주소

| 주소 | 내용 | 조건 |
|---|---|---|
| `GET /api/v1` | API 정보 · 주소 목록 | |
| `GET /api/v1/suppliers` | 협력사 목록 | `q` |
| `GET /api/v1/suppliers/ppm` | 협력사 · 월별 입고수량 / 불량 / PPM | `supplier_id`, `from`, `to` (YYYY-MM) |
| `GET /api/v1/suppliers/{id}` | 협력사 한 건 + 부품 · 불량 · NCR 건수 | |
| `GET /api/v1/parts` | 부품 목록 | `supplier_id`, `part_no`, `q` |
| `GET /api/v1/defects` | 불량 목록 (최근 발생일부터) | `from`, `to` (YYYY-MM-DD), `supplier_id`, `part_no`, `ncr_id`, `resp`, `source`, `type`, `q` |
| `GET /api/v1/defects/{id}` | 불량 한 건 + 기록 원본(`record`) | |
| `GET /api/v1/ncrs` | NCR 목록 (최근 발행일부터) | `from`, `to` (발행일), `supplier_id`, `part_no`, `no`, `basis`, `req_type`, `validity`, `verify_result`, `q` |
| `GET /api/v1/ncrs/{id}` | NCR 한 건 + 연결 불량(`defects`) + 기록 원본(`record`) | |
| `GET /api/v1/receipts` | 입고 목록 | `from`, `to` (YYYY-MM), `supplier_id`, `part_no`, `kind` |

- **목록 응답:** `{"items": [...], "total": 전체 건수, "limit": 100, "offset": 0}`
- **쪽 나누기:** `limit`(기본 100, 최대 1000), `offset`. 전체를 받으려면 `offset`을 `limit`만큼 올리며 `total`까지 반복합니다.
- **`q`:** 이름 · 번호 · 품번 등에서 찾습니다 (영문 대소문자 무시).
- **항목 이름:** 관계형 표의 열 이름과 같습니다 (`part_no`, `supplier_id`, `issue_date` …). 목록에는 `supplier_code`, `supplier_name`이 함께 나옵니다.
- **`record`:** 한 건 조회에만 있습니다. 화면이 저장한 원본 그대로이며, 표에 없는 상세 항목(대책서 평가, 비용, 진행 기록)이 들어 있습니다. 항목 이름은 화면 쪽 이름(`partNo`, `issueDate` …)입니다.
- **PPM 기준:** [관계형 표 › 보기](관계형_표.md)와 같습니다 (화면의 협력사 품질 표와 같은 계산).

## 3. 오류

| 상태 | 뜻 | 응답 |
|---|---|---|
| 400 | 조건 형식이 틀림 (날짜, `limit` 등) | `{"error": "invalid", "message": "…"}` |
| 401 | 열쇠가 없음 · 틀림 · 폐기됨 | `{"error": "http", "message": "…"}` |
| 404 | 없는 기록 (지운 기록 포함) | `{"error": "not_found", "message": "…"}` |

모르는 조건 이름은 무시합니다.

## 4. 예

```
curl -H "Authorization: Bearer qis_…" "http://서버:8080/api/v1/suppliers/ppm?from=2026-10&to=2026-12"
curl -H "Authorization: Bearer qis_…" "http://서버:8080/api/v1/defects?supplier_id=s1&from=2026-11-01&limit=500"
```

**엑셀 · Power BI (파워 쿼리)**

```
let
  Source = Json.Document(Web.Contents("http://서버:8080/api/v1/suppliers/ppm",
             [Query = [from = "2026-07", limit = "1000"], Headers = [Authorization = "Bearer qis_…"]])),
  Rows = Table.FromRecords(Source[items])
in
  Rows
```

**Python**

```python
import requests
r = requests.get("http://서버:8080/api/v1/ncrs", params={"verify_result": "유효", "from": "2026-01-01"},
                 headers={"Authorization": "Bearer qis_…"}, timeout=30)
for n in r.json()["items"]:
    print(n["no"], n["supplier_name"], n["issue_date"])
```

## 5. 아직 없는 것

- 저장용 API (불량 등록 · NCR 발행을 다른 시스템에서 하는 것). 만들려면 화면의 저장 경로와 같은 규칙 확인 · 이력 · 번호 매기기를 거치게 해야 합니다.
- 월간 검토, RCA, 이슈, 신속대응, BOM 조회 (관계형 표가 아직 없음).
- 열쇠별 권한 구분 · 요청 횟수 제한. 지금은 모든 열쇠가 `/api/v1` 전체를 읽습니다.
- 열쇠 관리 화면. 지금은 서버 PC의 명령으로만 관리합니다.
