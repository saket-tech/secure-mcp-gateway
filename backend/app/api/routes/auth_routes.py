"""Authentication routes: /auth/token and /auth/register."""

from fastapi import APIRouter, HTTPException, status

from ...core.security import create_access_token
from ...repositories.users_repo import create_user, get_by_username_ci, verify_user_credentials
from ...schemas.auth_schemas import RegisterRequest, TokenRequest

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/token")
async def issue_token(req: TokenRequest) -> dict[str, str]:
    user = verify_user_credentials(req.username, req.password)
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid username or password")
    token = create_access_token(user["username"], user["role"])
    return {"access_token": token, "token_type": "bearer", "role": user["role"], "username": user["username"]}


@router.post("/register", status_code=status.HTTP_201_CREATED)
async def register_user(req: RegisterRequest) -> dict[str, str]:
    username = req.username.strip()
    if len(username) < 3:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Username must be at least 3 characters",
        )
    if get_by_username_ci(username):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Username already exists")

    user = create_user(username=username, password=req.password, role=req.role)
    token = create_access_token(user["username"], user["role"])
    return {"access_token": token, "token_type": "bearer", "role": user["role"], "username": user["username"]}
