from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm

from .. import database
from ..security import create_token, current_user, verify_password

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/login")
def login(form: OAuth2PasswordRequestForm = Depends()):
    acct = database.get_account(form.username)
    if acct is None or not verify_password(form.password, acct["password_hash"]):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Incorrect username or password")
    token = create_token(acct["username"], acct["role"])
    return {"access_token": token, "token_type": "bearer",
            "user": {"username": acct["username"], "role": acct["role"], "full_name": acct["full_name"]}}


@router.get("/me")
def me(user: dict = Depends(current_user)):
    acct = database.get_account(user["username"])
    if acct is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Account no longer exists")
    return {"username": acct["username"], "role": acct["role"], "full_name": acct["full_name"]}
