"""라우트 공통 — 데스크톱 창 표시 쿠키. 공용 객체(cfg · db · user · store …)는 request.app.state 에서 꺼낸다."""
from __future__ import annotations

import hmac

from fastapi import Request, Response

WIN_COOKIE = "qis_win"       # 데스크톱 프로그램 창에서 온 요청 표시


def st(request: Request):
    return request.app.state


def in_window(request: Request) -> bool:
    """프로그램 창에서 온 요청인지 — 창을 열 때 받은 표시 쿠키로 구분."""
    d = st(request).desktop or {}
    k = request.cookies.get(WIN_COOKIE) or ""
    t = str(d.get("token") or "")
    return bool(t) and hmac.compare_digest(k.encode(), t.encode())


def set_win_cookie(request: Request, resp: Response) -> None:
    resp.set_cookie(WIN_COOKIE, str(st(request).desktop["token"]), httponly=True, samesite="strict", path="/")
