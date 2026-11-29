"""스키마 2 — 관계형 표 (SQLite · PostgreSQL 공통 SQL).

records(JSON)는 그대로 원본이다 (화면과의 동기화 · 버전 · 동시 수정 합치기).
아래 표는 같은 저장 묶음 안에서 함께 갱신되는 '정리된 사본'이다 (qis/relational.py):
  · 항목마다 열이 있어 SQL 로 집계 · 다른 시스템 연동(읽기)에 쓴다
  · 표 사이 관계(FK)가 있다 — 연결 대상이 실제로 있을 때만 *_id 가 채워진다

열 이름 규칙
  *_ref  기록에 적힌 값 그대로 (협력사 id · 품번 · NCR id)
  *_id   그 값이 가리키는 줄이 실제로 있을 때만 채움 (FK). 없으면 NULL → python -m qis check 가 찾아 줌
  deleted=1  지운 기록 (과거 불량이 가리키는 협력사가 사라지지 않게 줄은 남김)
날짜는 YYYY-MM-DD 문자열(형식이 틀리면 NULL), 수량은 숫자(숫자가 아니면 NULL).
"""

SCHEMA_2 = """
CREATE TABLE IF NOT EXISTS suppliers (
  id TEXT PRIMARY KEY, code TEXT, name TEXT, items TEXT,
  deleted INTEGER NOT NULL DEFAULT 0, rev INTEGER NOT NULL, updated_at TEXT
);
CREATE INDEX IF NOT EXISTS ix_suppliers_name ON suppliers(name);

CREATE TABLE IF NOT EXISTS parts (
  id TEXT PRIMARY KEY, part_no TEXT, name TEXT, model TEXT,
  supplier_ref TEXT, supplier_id TEXT REFERENCES suppliers(id),
  deleted INTEGER NOT NULL DEFAULT 0, rev INTEGER NOT NULL, updated_at TEXT
);
CREATE INDEX IF NOT EXISTS ix_parts_no ON parts(part_no);
CREATE INDEX IF NOT EXISTS ix_parts_sref ON parts(supplier_ref);

CREATE TABLE IF NOT EXISTS ncrs (
  id TEXT PRIMARY KEY, no TEXT, title TEXT, basis TEXT, req_type TEXT, owner TEXT,
  supplier_ref TEXT, supplier_id TEXT REFERENCES suppliers(id),
  part_no TEXT, part_name TEXT, part_id TEXT REFERENCES parts(id),
  issue_date TEXT, notify_date TEXT, request_date TEXT, due_date TEXT, d3_due TEXT, d3_date TEXT,
  reply_date TEXT, verify_due TEXT, verify_date TEXT,
  validity TEXT, verify_result TEXT, concession TEXT, repeat_of TEXT,
  deleted INTEGER NOT NULL DEFAULT 0, rev INTEGER NOT NULL, updated_at TEXT
);
CREATE INDEX IF NOT EXISTS ix_ncrs_no ON ncrs(no);
CREATE INDEX IF NOT EXISTS ix_ncrs_sup ON ncrs(supplier_id, issue_date);
CREATE INDEX IF NOT EXISTS ix_ncrs_sref ON ncrs(supplier_ref);
CREATE INDEX IF NOT EXISTS ix_ncrs_pno ON ncrs(part_no);

CREATE TABLE IF NOT EXISTS defects (
  id TEXT PRIMARY KEY, date TEXT, source TEXT, type TEXT, model TEXT, lot TEXT,
  part_no TEXT, part_name TEXT, part_id TEXT REFERENCES parts(id),
  supplier_ref TEXT, supplier_id TEXT REFERENCES suppliers(id),
  qty DOUBLE PRECISION, insp_qty DOUBLE PRECISION, fg_qty DOUBLE PRECISION,
  disposition TEXT, resp TEXT, share DOUBLE PRECISION, owner TEXT,
  ncr_ref TEXT, ncr_id TEXT REFERENCES ncrs(id),
  deleted INTEGER NOT NULL DEFAULT 0, rev INTEGER NOT NULL, updated_at TEXT
);
CREATE INDEX IF NOT EXISTS ix_defects_sup ON defects(supplier_id, date);
CREATE INDEX IF NOT EXISTS ix_defects_sref ON defects(supplier_ref);
CREATE INDEX IF NOT EXISTS ix_defects_pno ON defects(part_no);
CREATE INDEX IF NOT EXISTS ix_defects_nref ON defects(ncr_ref);
CREATE INDEX IF NOT EXISTS ix_defects_date ON defects(date);

-- NCR 에 연결한 불량 (NCR 기록의 defectIds)
CREATE TABLE IF NOT EXISTS ncr_defects (
  ncr_id TEXT NOT NULL REFERENCES ncrs(id), defect_ref TEXT NOT NULL,
  defect_id TEXT REFERENCES defects(id),
  PRIMARY KEY (ncr_id, defect_ref)
);
CREATE INDEX IF NOT EXISTS ix_ncr_defects_ref ON ncr_defects(defect_ref);

-- 입고: kind='line' 은 입고 내역 줄(MES), 그 밖은 월 합계
CREATE TABLE IF NOT EXISTS receipts (
  id TEXT PRIMARY KEY, kind TEXT, month TEXT, date TEXT, qty DOUBLE PRECISION, src TEXT,
  supplier_ref TEXT, supplier_id TEXT REFERENCES suppliers(id),
  part_no TEXT, part_id TEXT REFERENCES parts(id),
  deleted INTEGER NOT NULL DEFAULT 0, rev INTEGER NOT NULL, updated_at TEXT
);
CREATE INDEX IF NOT EXISTS ix_receipts_sup ON receipts(supplier_id, month);
CREATE INDEX IF NOT EXISTS ix_receipts_sref ON receipts(supplier_ref);
CREATE INDEX IF NOT EXISTS ix_receipts_pno ON receipts(part_no);

-- 협력사 · 월별 입고수량 / 불량 / PPM — 화면의 협력사 품질 표와 같은 기준 (03-judgement.js rcvSum · supMonthPpm)
--   입고수량: 그 달에 입고 내역 줄이 있으면 줄의 합계, 없으면 월 합계
--   PPM 불량수량: 귀책이 협력사 · 공동 · 비어 있음인 불량. 공동은 분담 비율(share %)만큼
--   (설정 ppmJoint=0 '공동 귀책도 전량'은 반영하지 않음 → ppm_defect_qty 대신 defect_qty 로 직접 계산)
CREATE VIEW v_supplier_month AS
SELECT s.id AS supplier_id, s.code AS supplier_code, s.name AS supplier_name, m.month AS month,
       COALESCE(r.qty, 0) AS receipt_qty,
       COALESCE(d.n, 0) AS defect_count, COALESCE(d.qty, 0) AS defect_qty, COALESCE(d.ppm_qty, 0) AS ppm_defect_qty,
       CASE WHEN COALESCE(r.qty, 0) > 0 THEN COALESCE(d.ppm_qty, 0) * 1000000.0 / r.qty END AS ppm
FROM (SELECT supplier_id, month FROM receipts WHERE deleted = 0 AND supplier_id IS NOT NULL AND month IS NOT NULL
      UNION
      SELECT supplier_id, substr(date, 1, 7) FROM defects WHERE deleted = 0 AND supplier_id IS NOT NULL AND date IS NOT NULL) m
JOIN suppliers s ON s.id = m.supplier_id
LEFT JOIN (SELECT supplier_id, month,
                  CASE WHEN SUM(CASE WHEN kind = 'line' THEN 1 ELSE 0 END) > 0
                       THEN SUM(CASE WHEN kind = 'line' THEN COALESCE(qty, 0) ELSE 0 END)
                       ELSE SUM(COALESCE(qty, 0)) END AS qty
           FROM receipts WHERE deleted = 0 GROUP BY supplier_id, month) r
       ON r.supplier_id = m.supplier_id AND r.month = m.month
LEFT JOIN (SELECT supplier_id, substr(date, 1, 7) AS month, COUNT(*) AS n, SUM(COALESCE(qty, 0)) AS qty,
                  SUM(CASE WHEN resp IS NULL OR resp = '' OR resp = '협력사' THEN COALESCE(qty, 0)
                           WHEN resp = '공동' THEN COALESCE(qty, 0) * CASE WHEN share IS NULL THEN 1.0 WHEN share < 0 THEN 0.0
                                                                          WHEN share > 100 THEN 1.0 ELSE share / 100.0 END
                           ELSE 0 END) AS ppm_qty
           FROM defects WHERE deleted = 0 AND date IS NOT NULL GROUP BY supplier_id, substr(date, 1, 7)) d
       ON d.supplier_id = m.supplier_id AND d.month = m.month;

-- NCR 목록 + 협력사 이름 + 연결 불량 건수
CREATE VIEW v_ncr AS
SELECT n.*, s.code AS supplier_code, s.name AS supplier_name,
       (SELECT COUNT(*) FROM ncr_defects x WHERE x.ncr_id = n.id) AS defect_links
FROM ncrs n LEFT JOIN suppliers s ON s.id = n.supplier_id;
"""
