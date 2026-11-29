"""연동용 열쇠(API 키) — 다른 시스템(BI 도구 · 사내 프로그램)이 /api/v1 을 읽을 때 쓴다.

· 읽기 전용: 열쇠로는 /api/v1 조회만 된다 (저장 · 관리 · 화면용 API는 안 됨)
· 열쇠는 만들 때 한 번만 보여 준다. 서버에는 SHA-256 값만 남는다 (DB가 새도 열쇠를 알 수 없음)
· 만들기 · 폐기는 변경 이력에 남는다
· 명령: python -m qis apikey add 이름 | list | revoke 이름표

열쇠 모양: qis_<이름표 8자>_<비밀 43자>   → 요청 헤더  Authorization: Bearer qis_…
"""
from __future__ import annotations

import hashlib
import secrets

from .db import DB, now

PREFIX = "qis_"


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class ApiKeys:
    def __init__(self, db: DB):
        self.db = db

    def create(self, name: str, by=None, ip=None) -> dict:
        name = (name or "").strip()
        if not name or len(name) > 60:
            raise ValueError("열쇠 이름을 1~60자로 입력하세요 (예: Power BI)")
        kid = secrets.token_hex(4)
        token = f"{PREFIX}{kid}_{secrets.token_urlsafe(32)}"
        with self.db.tx() as c:
            c.execute("INSERT INTO api_keys(id,name,key_hash,created_at,created_by) VALUES(?,?,?,?,?)",
                      (kid, name, _hash(token), now(), by["name"] if by else None))
            self.db.audit(c, user=by, action="apikey_create", coll="api_keys", rec_id=kid, label=name, ip=ip)
        return {"id": kid, "name": name, "token": token}

    def list(self) -> list[dict]:
        return [dict(r) for r in self.db.q(
            "SELECT id,name,created_at,created_by,last_used,revoked_at FROM api_keys ORDER BY created_at, id")]

    def revoke(self, kid: str, by=None, ip=None) -> bool:
        with self.db.tx() as c:
            r = c.execute("SELECT name, revoked_at FROM api_keys WHERE id=?", (kid,)).fetchone()
            if not r or r["revoked_at"]:
                return False
            c.execute("UPDATE api_keys SET revoked_at=? WHERE id=?", (now(), kid))
            self.db.audit(c, user=by, action="apikey_revoke", coll="api_keys", rec_id=kid, label=r["name"], ip=ip)
        return True

    def verify(self, token: str | None):
        """맞는 열쇠면 {id, name}, 아니면 None. 마지막 사용 시각은 분 단위로만 고친다 (요청마다 쓰지 않게)."""
        if not token or not token.startswith(PREFIX) or len(token) > 200:
            return None
        r = self.db.q1("SELECT id,name,last_used,revoked_at FROM api_keys WHERE key_hash=?", (_hash(token),))
        if not r or r["revoked_at"]:
            return None
        t = now()
        if (r["last_used"] or "")[:16] != t[:16]:
            self.db.x("UPDATE api_keys SET last_used=? WHERE id=?", (t, r["id"]))
        return {"id": r["id"], "name": r["name"]}
