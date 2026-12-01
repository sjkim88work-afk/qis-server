"""DB 옮기기 — 지금 DB의 내용을 다른 (빈) DB로 그대로 복사.  python -m qis copydb <대상 db_url>

  SQLite(qis.db) → PostgreSQL : DB 를 별도 PostgreSQL 에 둘 때
  PostgreSQL → SQLite         : 되돌리거나 PC로 가져올 때

· 원본은 바꾸지 않는다. 대상은 비어 있어야 한다 (사용자 · 기록 · 변경 이력이 하나도 없어야 함)
· 기록 · 이전 버전 · 변경 이력 · 사용자(비밀번호 포함) · 첨부 목록 · 연동용 열쇠 · 변경 순번을 번호까지 그대로 옮긴다
· 로그인 세션은 옮기지 않는다 (옮긴 뒤 모두 다시 로그인)
· 첨부 파일 내용은 DB가 아니라 data/files 폴더에 있으므로 옮길 것이 없다 (같은 데이터 폴더를 계속 씀)
· 관계형 표(협력사 · 부품 · 불량 · NCR · 입고)는 옮기지 않는다 — 대상 DB에서 기록으로부터 다시 만든다
· 전부 옮기거나 하나도 옮기지 않는다 (한 묶음). 끝나면 표마다 건수를 원본과 비교한다
"""
from __future__ import annotations

from .base import Database

# 옮기는 순서대로 (표, 열 목록, 정렬 기준)
TABLES = (
    ("users", "id,username,name,role,pw_hash,active,must_change,created_at,last_login,fail_count,locked_until", "id"),
    ("records", "coll,id,rev,seq,data,deleted,updated_at,updated_by", "coll,id"),
    ("record_versions", "coll,id,rev,data,saved_at,saved_by", "coll,id,rev"),
    ("audit", "id,ts,user_id,username,name,action,coll,rec_id,label,detail,ip", "id"),
    ("files", "id,name,mime,size,kind,created_at,created_by,deleted,deleted_at,deleted_by", "id"),
    ("api_keys", "id,name,key_hash,created_at,created_by,last_used,revoked_at", "id"),
)
MUST_BE_EMPTY = ("users", "records", "record_versions", "audit", "files", "api_keys")
SKIP_META = {"schema", "rel"}   # 스키마 번호는 대상 DB 것 유지. 관계형 표는 옮기지 않고 대상에서 다시 만듦
BATCH = 500


class CopyError(Exception):
    pass


def counts(db: Database) -> dict:
    return {t: db.q1(f"SELECT COUNT(*) n FROM {t}")["n"] for t, _, _ in TABLES}


def copy_db(src: Database, dst: Database, progress=None) -> dict:
    """src 의 내용을 dst 로 복사하고 {표: 건수} 를 돌려준다. 건수가 다르면 CopyError (대상은 그대로 빈 상태)."""
    if src.schema_version() != dst.schema_version():
        raise CopyError(f"스키마 번호가 다릅니다 (원본 {src.schema_version()} · 대상 {dst.schema_version()}) — "
                        "두 쪽 모두 같은 QIS 버전으로 한 번 실행한 뒤 다시 하세요")
    busy = [t for t in MUST_BE_EMPTY if dst.q1(f"SELECT COUNT(*) n FROM {t}")["n"]]
    if busy:
        raise CopyError("대상 DB가 비어 있지 않습니다 (" + ", ".join(busy) + ") — 새로 만든 빈 DB로만 옮길 수 있습니다")
    want = counts(src)
    with dst.tx() as c:
        for table, cols, order in TABLES:
            names = cols.split(",")
            sql = f"INSERT INTO {table}({cols}) VALUES({','.join('?' * len(names))})"
            done, last = 0, None
            while True:   # 원본을 조금씩 읽어 옮김 (큰 DB에서도 메모리를 많이 쓰지 않게)
                rows = _page(src, table, cols, order, last)
                if not rows:
                    break
                for r in rows:
                    c.execute(sql, tuple(r[k] for k in names))
                done += len(rows)
                last = tuple(rows[-1][k] for k in order.split(","))
                if progress:
                    progress(table, done, want[table])
        for r in src.q("SELECT k,v FROM meta"):
            if r["k"] not in SKIP_META:
                c.execute("INSERT INTO meta(k,v) VALUES(?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v", (r["k"], r["v"]))
        # 관계형 표(협력사 · 부품 · 불량 …)는 records 에서 다시 만들면 되므로 옮기지 않음 → 다음에 켤 때 다시 만들게 표시
        c.execute("INSERT INTO meta(k,v) VALUES('rel','') ON CONFLICT(k) DO UPDATE SET v=excluded.v")
        got = {t: c.execute(f"SELECT COUNT(*) n FROM {t}").fetchone()["n"] for t, _, _ in TABLES}
        if got != want:   # 예외 → 묶음 전체 취소
            raise CopyError(f"옮긴 건수가 원본과 다릅니다 — 원본 {want} · 대상 {got}. 옮기는 동안 원본 서버를 멈췄는지 확인하세요")
    dst.after_copy()
    return got


def _page(src: Database, table: str, cols: str, order: str, last):
    """order(기본 키) 순서로 last 다음 BATCH 줄."""
    keys = order.split(",")
    if last is None:
        return src.q(f"SELECT {cols} FROM {table} ORDER BY {order} LIMIT ?", (BATCH,))
    # (a,b,c) > (?,?,?) 를 두 DB에서 똑같이 동작하는 풀어 쓴 조건으로
    conds, args = [], []
    for i in range(len(keys)):
        conds.append("(" + " AND ".join([f"{k}=?" for k in keys[:i]] + [f"{keys[i]}>?"]) + ")")
        args += list(last[:i]) + [last[i]]
    return src.q(f"SELECT {cols} FROM {table} WHERE {' OR '.join(conds)} ORDER BY {order} LIMIT ?", (*args, BATCH))
