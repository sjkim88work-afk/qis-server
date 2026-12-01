"""/api/boot · sync · files/* · history."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request

from ..auth import public_user
from .deps import current, ip_of, st

router = APIRouter(prefix="/api")


@router.get("/boot")
def boot(request: Request, user=Depends(current)):
    return {**st(request).store.boot(), "user": public_user(user)}


@router.post("/sync")
async def sync(request: Request, user=Depends(current)):
    b = await request.json()
    ch = b.get("changes") or []
    if not isinstance(ch, list) or len(ch) > 20000:
        raise ValueError("요청 형식이 올바르지 않습니다")
    since = b.get("since")
    try:
        since = int(since) if since is not None else None
    except (TypeError, ValueError):
        raise ValueError("요청 형식이 올바르지 않습니다") from None
    return st(request).store.sync(user, since, ch, ip=ip_of(request))


@router.post("/files/get")
async def files_get(request: Request, user=Depends(current)):
    b = await request.json()
    return {"files": st(request).files.get_many(b.get("ids") or [])}


@router.get("/files/ids")
def files_ids(request: Request, user=Depends(current)):
    return {"ids": st(request).files.all_ids()}


@router.post("/files/put")
async def files_put(request: Request, user=Depends(current)):
    b = await request.json()
    return {"saved": st(request).files.put_many(user, b.get("files") or [], ip=ip_of(request))}


@router.post("/files/delete")
async def files_del(request: Request, user=Depends(current)):
    b = await request.json()
    return {"deleted": st(request).files.delete_many(user, b.get("ids") or [], ip=ip_of(request))}


@router.get("/history")
def history(request: Request, user=Depends(current)):
    """기록 한 건의 변경 이력 (화면의 '변경 이력' 버튼)."""
    p = request.query_params
    if not p.get("coll") or not p.get("id"):
        raise ValueError("기록을 지정하세요")
    return {"items": st(request).store.audit_list(coll=p.get("coll"), rec_id=p.get("id"), limit=300)}
