from pydantic import BaseModel, Field


class Credentials(BaseModel):
    username: str = Field(min_length=3, max_length=64, pattern=r"^[A-Za-z0-9_.-]+$")
    password: str = Field(min_length=10, max_length=200)


class LoginRequest(BaseModel):
    username: str = Field(max_length=64)
    password: str = Field(max_length=200)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(max_length=200)
    new_password: str = Field(min_length=10, max_length=200)


class AuthStatus(BaseModel):
    setup_required: bool
    authenticated: bool
    username: str | None = None
    is_owner: bool = False
    simple_mode: bool = False


class UseLinkRequest(BaseModel):
    token: str = Field(min_length=10, max_length=200)
    new_password: str = Field(min_length=10, max_length=200)


class OwnerResetRequest(BaseModel):
    code: str = Field(max_length=200)
    new_password: str = Field(min_length=10, max_length=200)
