"""로컬 사용자 — 혼자 쓰는 프로그램이라 로그인이 없다.

변경 이력의 '누가'에 쓸 사용자 한 명을 users 표에 둔다 (아이디 local · 역할 admin).
이름은 PC 계정 이름이 기본이고 프로그램 설정 › 접속에서 바꾼다.
"""
from __future__ import annotations

import getpass

from .db import DB, now

SOLO_USER = "local"


def _pc_name() -> str:
    try:
        return getpass.getuser() or "사용자"
    except Exception:
        return "사용자"


def public_user(u) -> dict:
    return {"id": u["id"], "username": u["username"], "name": u["name"], "role": "admin"}


def ensure_local_user(db: DB, name: str | None = None) -> dict:
    """로컬 사용자 행을 돌려준다. 없으면 만들고, name 이 주어지면 이름을 바꾼다."""
    name = (name or "").strip()
    u = db.q1("SELECT * FROM users WHERE lower(username)=lower(?)", (SOLO_USER,))
    if not u:
        with db.tx() as c:
            c.execute("INSERT INTO users(username,name,role,pw_hash,active,must_change,created_at) VALUES(?,?,'admin','',1,0,?)",
                      (SOLO_USER, name or _pc_name(), now()))
    elif name and name != u["name"]:
        with db.tx() as c:
            c.execute("UPDATE users SET name=? WHERE id=?", (name, u["id"]))
            db.audit(c, user=u, action="user.update", coll="users", rec_id=str(u["id"]), label=f"{name} ({SOLO_USER})",
                     detail={"name": [u["name"], name]})
    return dict(db.q1("SELECT * FROM users WHERE lower(username)=lower(?)", (SOLO_USER,)))
