from pydantic import BaseModel, Field


class Credentials(BaseModel):
    username: str = Field(min_length=3, max_length=64, pattern=r"^[A-Za-z0-9_.-]+$")
    password: str = Field(min_length=10, max_length=200)


class LoginRequest(BaseModel):
    username: str = Field(max_length=254)   # username or e-mail address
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
    workspace_name: str | None = None
    is_platform_admin: bool = False
    has_access: bool = True
    signup_enabled: bool = False
    two_step_enabled: bool = False      # two-step verification (authenticator code) is on
    needs_terms: bool = False          # must agree to the (new) terms before using the app
    terms_version: str | None = None
    support_email: str | None = None    # address behind the Contact button; none = no button


EMAIL = r"^[^@\s]{1,64}@[^@\s]+\.[^@\s]{2,}$"


class SignupRequest(BaseModel):
    business_name: str = Field(min_length=2, max_length=120)
    email: str = Field(max_length=254, pattern=EMAIL)
    password: str = Field(min_length=10, max_length=200)
    accept_terms: bool
    business_use: bool   # "I use the app for my business"


class AcceptTermsRequest(BaseModel):
    version: str = Field(max_length=20)   # the version the person had on screen
    accept: bool


class ForgotPasswordRequest(BaseModel):
    email: str = Field(max_length=254)


class UseLinkRequest(BaseModel):
    token: str = Field(min_length=10, max_length=200)
    new_password: str = Field(min_length=10, max_length=200)


class OwnerResetRequest(BaseModel):
    code: str = Field(max_length=200)
    new_password: str = Field(min_length=10, max_length=200)


class TwoStepLogin(BaseModel):
    ticket: str = Field(max_length=500)   # from the password step
    code: str = Field(max_length=40)      # 6-digit authenticator code or a recovery code


class PasswordConfirm(BaseModel):
    password: str = Field(max_length=200)


class CodeConfirm(BaseModel):
    code: str = Field(max_length=40)


class PasswordAndCode(BaseModel):
    password: str = Field(max_length=200)
    code: str = Field(max_length=40)
