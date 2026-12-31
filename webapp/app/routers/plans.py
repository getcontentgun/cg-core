from fastapi import APIRouter, Depends

from app.access import Admin, OpenStore, never_stored
from app.store import Plan

router = APIRouter(prefix="/api", dependencies=[Depends(never_stored)])


@router.get("/plans")
def list_plans(admin: Admin, store: OpenStore) -> list[Plan]:
    return store.plans()
