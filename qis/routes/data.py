"""/api/boot · sync · files/* · history."""
from __future__ import annotations

from fastapi import APIRouter, Request

from .deps import st

router = APIRouter(prefix="/api")


@router.get("/boot")
def boot(request: Request):
    return st(request).store.boot()


@router.post("/sync")
async def sync(request: Request):
    b = await request.json()
    ch = b.get("changes") or []
    if not isinstance(ch, list) or len(ch) > 20000:
        raise ValueError("요청 형식이 올바르지 않습니다")
    since = b.get("since")
    try:
        since = int(since) if since is not None else None
    except (TypeError, ValueError):
        raise ValueError("요청 형식이 올바르지 않습니다") from None
    s = st(request)
    return s.store.sync(s.user, since, ch)


@router.post("/files/get")
async def files_get(request: Request):
    b = await request.json()
    return {"files": st(request).files.get_many(b.get("ids") or [])}


@router.get("/files/ids")
def files_ids(request: Request):
    return {"ids": st(request).files.all_ids()}


@router.post("/files/put")
async def files_put(request: Request):
    b = await request.json()
    s = st(request)
    return {"saved": s.files.put_many(s.user, b.get("files") or [])}


@router.post("/files/delete")
async def files_del(request: Request):
    b = await request.json()
    s = st(request)
    return {"deleted": s.files.delete_many(s.user, b.get("ids") or [])}


@router.get("/history")
def history(request: Request):
    """기록 한 건의 변경 이력 (화면의 '변경 이력' 버튼)."""
    p = request.query_params
    if not p.get("coll") or not p.get("id"):
        raise ValueError("기록을 지정하세요")
    return {"items": st(request).store.audit_list(coll=p.get("coll"), rec_id=p.get("id"), limit=300)}
