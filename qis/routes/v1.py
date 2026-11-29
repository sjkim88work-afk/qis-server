"""/api/v1 — 조회 전용 API (다른 시스템 연동 · 집계용). 자세한 설명: docs/API_v1.md

· 인증: 연동용 열쇠(Authorization: Bearer qis_…) 또는 로그인 세션(브라우저)
· 읽기만 한다. 저장은 화면(/api/sync)으로만 — 규칙 확인 · 변경 이력 · 동시 수정 처리가 거기에 있음
· 응답은 관계형 표의 열 이름 그대로 (snake_case). 목록은 {items, total, limit, offset}
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request

from .. import __version__
from .deps import COOKIE, st

router = APIRouter(prefix="/api/v1")

ENDPOINTS = {
    "/api/v1/suppliers": "협력사 목록 — q",
    "/api/v1/suppliers/ppm": "협력사 · 월별 입고수량 / 불량 / PPM — supplier_id, from, to (YYYY-MM)",
    "/api/v1/suppliers/{id}": "협력사 한 건 + 부품 · 불량 · NCR 건수",
    "/api/v1/parts": "부품 목록 — supplier_id, part_no, q",
    "/api/v1/defects": "불량 목록 — from, to (YYYY-MM-DD), supplier_id, part_no, ncr_id, resp, source, type, q",
    "/api/v1/defects/{id}": "불량 한 건 + 기록 원본(record)",
    "/api/v1/ncrs": "NCR 목록 — from, to (발행일), supplier_id, part_no, no, basis, req_type, validity, verify_result, q",
    "/api/v1/ncrs/{id}": "NCR 한 건 + 연결 불량(defects) + 기록 원본(record)",
    "/api/v1/receipts": "입고 목록 — from, to (YYYY-MM), supplier_id, part_no, kind",
}


def reader(request: Request):
    """연동용 열쇠 또는 로그인 세션. 누가 읽는지 {kind, name} 을 돌려준다."""
    h = request.headers.get("authorization") or ""
    if h[:7].lower() == "bearer ":
        k = st(request).apikeys.verify(h[7:].strip())
        if not k:
            raise HTTPException(401, "열쇠가 맞지 않거나 폐기됐습니다")
        return {"kind": "apikey", "name": k["name"]}
    s = st(request).auth.session_user(request.cookies.get(COOKIE))
    if not s:
        raise HTTPException(401, "연동용 열쇠(Authorization: Bearer …) 또는 로그인이 필요합니다")
    if s[0]["must_change"]:
        raise HTTPException(403, "비밀번호를 먼저 바꿔 주세요")
    return {"kind": "user", "name": s[0]["name"]}


def _q(request: Request):
    return st(request).query, dict(request.query_params)


@router.get("")
def index(who=Depends(reader)):
    return {"name": "QIS", "version": __version__, "api": "v1", "reader": who, "endpoints": ENDPOINTS,
            "paging": "limit (기본 100, 최대 1000) · offset"}


@router.get("/suppliers")
def suppliers(request: Request, who=Depends(reader)):
    q, p = _q(request)
    return q.suppliers(p)


@router.get("/suppliers/ppm")
def supplier_ppm(request: Request, who=Depends(reader)):
    q, p = _q(request)
    return q.supplier_ppm(p)


@router.get("/suppliers/{rid}")
def supplier(rid: str, request: Request, who=Depends(reader)):
    return st(request).query.supplier(rid)


@router.get("/parts")
def parts(request: Request, who=Depends(reader)):
    q, p = _q(request)
    return q.parts(p)


@router.get("/defects")
def defects(request: Request, who=Depends(reader)):
    q, p = _q(request)
    return q.defects(p)


@router.get("/defects/{rid}")
def defect(rid: str, request: Request, who=Depends(reader)):
    return st(request).query.defect(rid)


@router.get("/ncrs")
def ncrs(request: Request, who=Depends(reader)):
    q, p = _q(request)
    return q.ncrs(p)


@router.get("/ncrs/{rid}")
def ncr(rid: str, request: Request, who=Depends(reader)):
    return st(request).query.ncr(rid)


@router.get("/receipts")
def receipts(request: Request, who=Depends(reader)):
    q, p = _q(request)
    return q.receipts(p)
