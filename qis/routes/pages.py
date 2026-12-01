"""화면 · 정적 파일 · 데스크톱 창 입장."""
from __future__ import annotations

import hmac
import json
import re
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse

from .. import __version__
from .deps import in_window, set_win_cookie

WEB = Path(__file__).parent.parent / "web"
_idx = {"mtime": 0, "html": ""}


def index_html() -> str:
    f = WEB / "index.html"
    m = f.stat().st_mtime
    if m != _idx["mtime"]:
        h = f.read_text(encoding="utf-8")
        # 외부(인터넷) 글꼴 연결 제거 — 글꼴은 PC의 맑은 고딕 사용
        h = re.sub(r'<link[^>]+fonts\.(googleapis|gstatic)\.com[^>]*>\s*', "", h)
        _idx.update(mtime=m, html=h)
    return _idx["html"]


def static_page(name: str, request: Request | None = None):
    """관리 화면. 데스크톱 프로그램 창이면 창 보조 (desktop.js) 를 붙임 —
    프로그램 창은 파일 내려받기를 스스로 못 해서, 보조가 프로그램의 저장 창으로 넘김."""
    h = (WEB / name).read_text(encoding="utf-8")
    if request is not None and request.app.state.desktop and in_window(request):
        h = h.replace("</head>", '<script src="/desktop.js"></script>\n</head>', 1)
    return HTMLResponse(h)


def _static(folder: str, name: str, media_type: str | None = None):
    f = WEB / folder / name
    if not re.match(r"^[\w.-]+$", name) or not f.is_file():
        raise HTTPException(404, "없음")
    return FileResponse(f, media_type=media_type)


def _check_token(request: Request, k: str) -> dict:
    d = request.app.state.desktop or {}
    if not d.get("token") or not hmac.compare_digest(k.encode(), str(d["token"]).encode()):
        raise HTTPException(403, "잘못된 요청입니다")
    return d


def mount(app: FastAPI) -> None:
    """화면 라우트. 데스크톱 전용 경로는 그 모드로 띄울 때만 생긴다 (app.state.desktop)."""
    desktop = app.state.desktop

    @app.get("/", response_class=HTMLResponse)
    def home(request: Request):
        u = request.app.state.user
        info = {"user": u["username"], "name": u["name"], "role": "admin", "server": __version__}
        tag = '<script id="qisServer" type="application/json">' + \
              json.dumps(info, ensure_ascii=False).replace("</", "<\\/") + "</script>"
        if desktop and in_window(request):   # 데스크톱 창 보조 (새 창 · 보고서 창 · 파일 저장) — 화면 파일은 그대로
            tag += '\n<script src="/desktop.js"></script>'
        return HTMLResponse(index_html().replace("<head>", "<head>\n" + tag, 1))

    if desktop:
        @app.get("/desktop.js")
        def desktop_js():
            return FileResponse(WEB / "desktop.js", media_type="text/javascript")

        @app.get("/desktop/window")
        def desktop_window(request: Request, k: str = ""):
            """프로그램 창 표시 쿠키만 붙이고 QIS 로."""
            _check_token(request, k)
            resp = RedirectResponse("/", status_code=303)
            set_win_cookie(request, resp)
            return resp

    @app.get("/admin", response_class=HTMLResponse)
    def admin_page(request: Request):
        return static_page("admin.html", request)

    @app.get("/manifest.webmanifest")
    def manifest():
        return FileResponse(WEB / "manifest.webmanifest", media_type="application/manifest+json")

    @app.get("/lib/{name}")
    def lib(name: str):
        return _static("lib", name, "application/wasm" if name.endswith(".wasm") else None)

    @app.get("/icons/{name}")
    def icons(name: str):
        return _static("icons", name)

    @app.get("/assets/{name}")
    def assets(name: str):
        return _static("assets", name)

    @app.get("/healthz")
    def health():
        return {"ok": True, "version": __version__}
