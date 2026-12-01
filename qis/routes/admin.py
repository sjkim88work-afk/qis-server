"""/api/admin/* — 변경 이력 · 백업 · 내보내기 · 가져오기 · 비우기."""
from __future__ import annotations

import json

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from .deps import st

router = APIRouter(prefix="/api/admin")


@router.get("/audit")
def audit(request: Request):
    p = request.query_params
    return {"items": st(request).store.audit_list(
        coll=p.get("coll"), rec_id=p.get("id"), user=p.get("user"), action=p.get("action"), q=p.get("q"),
        frm=p.get("from"), to=p.get("to"), before_id=p.get("before"), limit=p.get("limit") or 200)}


@router.get("/versions")
def versions(request: Request):
    p = request.query_params
    return {"versions": st(request).store.versions(p.get("coll"), p.get("id"))}


@router.get("/backup")
def backup_info(request: Request):
    s = st(request)
    err = s.db.get_meta("last_backup_error")
    return {"last": s.backup.last(), "error": json.loads(err) if err else None, "list": s.backup.list(),
            "dir": str(s.backup.root), "keep": s.cfg.backup_keep, "hour": s.cfg.backup_hour}


@router.post("/backup")
def backup_now(request: Request):
    s = st(request)
    return {"info": s.backup.run("manual", user=s.user)}


@router.get("/export")
def export(request: Request):
    s = st(request)
    data = s.store.export()
    if request.query_params.get("photos") == "1":
        data["photos"] = s.files.get_many(s.files.all_ids(), limit=None)
    with s.db.tx() as c:
        s.db.audit(c, user=s.user, action="export", label="QIS 백업 내려받기", detail={"photos": "photos" in data})
    return JSONResponse(data, headers={"Content-Disposition": "attachment; filename=\"QIS_backup.json\""})


def reset_all(request: Request, reason: str) -> dict:
    """비우기 전 DB 백업 → 기록 · 첨부 비우기. 되돌리려면 그 백업으로 복원."""
    s = st(request)
    info = s.backup.run(reason, user=s.user)
    cnt = s.store.clear_all(s.user)
    cnt["files"] = s.files.clear_all(s.user)
    return {"cleared": cnt, "backup": info["db"]}


@router.get("/photos/missing")
def photos_missing(request: Request):
    """기록이 가리키는데 내용이 없는 첨부 목록 — 관리 화면 '빠진 사진 채우기'."""
    return st(request).files.missing()


@router.post("/reset")
async def reset(request: Request):
    b = await request.json()
    if b.get("confirm") != "비우기":
        raise ValueError("확인 문구가 맞지 않습니다")
    return reset_all(request, "before_reset")


@router.post("/import")
async def import_(request: Request):
    s = st(request)
    b = await request.json()
    replace = bool(b.pop("_replace", False))
    if s.store.has_records():
        if not replace:
            return JSONResponse({"error": "has_records", "message": "이미 기록이 있습니다"}, status_code=409)
        reset_all(request, "before_import")
    return {"imported": s.store.import_with_photos(s.files, s.user, b)}
