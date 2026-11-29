from fastapi import APIRouter, Depends

from services.auth_service import current_user_id
from services.similarity_service import compute_hobby_map

router = APIRouter()


@router.get("/me/hobbies")
def get_my_hobbies(me: str = Depends(current_user_id)):
    return {"hobbies": compute_hobby_map(me)}