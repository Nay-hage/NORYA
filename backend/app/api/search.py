from fastapi import APIRouter

from backend.app.database.repository import find_frames

router = APIRouter()


@router.get("/search")
def search_frames(q: str):
    return find_frames(q)
