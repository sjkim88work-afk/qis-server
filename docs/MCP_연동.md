# Claude 연동 (MCP)

Claude 데스크톱 앱이 QIS 데이터를 읽게 하는 확장입니다. 주간 품질 회의 자료 페이지가 이 확장으로 QIS를 읽습니다.

- **읽기만 합니다.** [조회 API](API_v1.md)(`/api/v1`)의 GET만 부릅니다. 저장은 QIS 화면으로만 합니다.
- QIS 프로그램이 **같은 PC에서 켜져 있어야** 합니다. 꺼져 있으면 "QIS에 연결할 수 없습니다"가 나옵니다.
- 파이썬이나 Node를 따로 설치하지 않습니다. Claude 데스크톱 앱에 들어 있는 Node로 돕니다.
- 코드: `mcp/server.js` · 설정: `mcp/manifest.json` · 만들기: `scripts/build_mcpb.py` · 시험: `tests/test_mcp.py`

## 1. 설치

1. 확장 파일 `QIS.mcpb`를 받습니다. 직접 만들 때는 `python scripts/build_mcpb.py`를 실행합니다 (`dist/QIS.mcpb`).
2. Claude 데스크톱 앱을 엽니다.
3. `QIS.mcpb`를 더블클릭합니다. 또는 **설정 › 확장 프로그램(Extensions)** 화면으로 파일을 끌어다 놓습니다.
4. **설치**를 누릅니다.
5. QIS 설정에서 포트를 바꾸었으면 **QIS 주소**에 `http://127.0.0.1:<포트>`를 넣습니다. 기본값은 `http://127.0.0.1:8080`입니다.
6. 확장을 **켬**으로 둡니다.

회사 PC에서 확장 설치가 막혀 있으면 IT에 확인합니다. 이 확장은 이 PC의 QIS(127.0.0.1)만 읽고 다른 곳에 접속하지 않습니다 (`QIS_URL`이 127.0.0.1 · localhost가 아니면 거부합니다).

### 확장 없이 설정 파일로 넣기

Node가 설치된 PC에서는 `claude_desktop_config.json`에 직접 넣을 수 있습니다.

```json
{
  "mcpServers": {
    "qis": {
      "command": "node",
      "args": ["C:\\QIS\\mcp\\server.js"],
      "env": { "QIS_URL": "http://127.0.0.1:8080" }
    }
  }
}
```

## 2. 도구

| 도구 | 내용 |
|---|---|
| `qis_status` | QIS가 켜져 있는지 · 버전 |
| `qis_weekly_summary` | 주간 회의 요약. `week_start`(그 주 아무 날짜, 월요일로 맞춤), `trend_weeks`(기본 4) |
| `qis_defects` | 불량 목록 (`/api/v1/defects`와 같은 조건) |
| `qis_ncrs` | NCR 목록 (`/api/v1/ncrs`와 같은 조건) |
| `qis_ncr` | NCR 한 건 + 연결 불량 + 기록 원본 |
| `qis_supplier_ppm` | 협력사 · 월별 입고 / 불량 / PPM |
| `qis_suppliers` | 협력사 목록 |

### `qis_weekly_summary` 결과

- `defects`: 그 주(월~일) 불량 건수 · 수량, 지난주 값, 협력사 · 유형 · 출처별 묶음, 주별 추이, 불량 목록(최대 200건)
- `ppm`: 최근 3개월 전체 PPM, 그 주가 속한 달의 협력사별 PPM (높은 순 15곳). 기준은 [관계형 표 › 보기](관계형_표.md)와 같습니다.
- `ncr`: 그 주 발행 · 종결 NCR, 미종결 NCR(최대 100건)과 단계별 건수, 지연 건수

**NCR 단계** (오늘 기준)

| 단계 | 조건 | 지연 |
|---|---|---|
| 대책서 대기 | 대책서 접수일(`reply_date`)이 없음 | 회신 기한(`due_date`)이 지남 |
| 대책 검토 | 접수했지만 타당성(`validity`)이 없음 | — |
| 유효성 검증 | 타당성이 있고 유효성 결과가 '유효'가 아님 | 검증 기한(`verify_due`)이 지남 |
| 종결 | 유효성 결과가 '유효' | — |

## 3. 문제 해결

| 증상 | 확인 |
|---|---|
| QIS에 연결할 수 없습니다 | QIS 프로그램을 켭니다. 포트를 바꾸었으면 확장의 QIS 주소를 맞춥니다. |
| 페이지에 "QIS 확장 없음"이 나옴 | 페이지를 **Claude 데스크톱 앱**에서 엽니다 (웹 브라우저에서는 이 PC의 확장을 쓸 수 없습니다). 확장이 켜져 있는지 봅니다. |
| 숫자가 QIS 화면과 다름 | `python -m qis check`로 관계형 표를 점검합니다. |
