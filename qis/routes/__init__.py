"""서버 라우트 — 역할별 모듈.

  deps     공통: 로컬 사용자(current) · 데스크톱 창 표시 쿠키 · 요청 IP
  pages    화면: / · /admin · 정적 파일 · /healthz · 데스크톱 창 입장
  data     /api/boot · sync · files/* · history
  admin    /api/admin/audit · versions · backup · export · import · reset · photos/missing
  v1       /api/v1/* — 조회 전용 API (같은 PC 의 엑셀 · Power BI). 관계형 표를 읽음

모든 라우트는 request.app.state 의 cfg · db · user · store · files · backup · desktop 을 쓴다.
"""
from __future__ import annotations

from fastapi import FastAPI

from . import admin, data, pages, v1


def mount(app: FastAPI) -> None:
    pages.mount(app)
    app.include_router(data.router)
    app.include_router(admin.router)
    app.include_router(v1.router)
