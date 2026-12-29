from fastapi import APIRouter, Depends
from typing import Annotated

from Models import User
from Services.ProfileService import ProfileService
from Dependencies import get_current_user


router = APIRouter(prefix="/my-profile",tags=["User Profile"])


@router.get("/me")
def view_profile(current_user: Annotated[User, Depends(get_current_user)]):

    return ProfileService.viewprofile(current_user)