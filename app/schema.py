from pydantic import BaseModel, ValidationError, field_validator

from app.errors import HttpError


class CreateUser(BaseModel):
    email: str
    password: str

    @field_validator('email')
    @classmethod
    def email_not_empty(cls, v):
        if not v or not v.strip():
            raise ValueError('email is required')
        return v.strip()

    @field_validator('password')
    @classmethod
    def password_not_empty(cls, v):
        if not v:
            raise ValueError('password is required')
        return v


class LoginUser(BaseModel):
    email: str
    password: str

    @field_validator('email')
    @classmethod
    def email_not_empty(cls, v):
        if not v or not v.strip():
            raise ValueError('email is required')
        return v.strip()

    @field_validator('password')
    @classmethod
    def password_not_empty(cls, v):
        if not v:
            raise ValueError('password is required')
        return v


class UpdateUser(BaseModel):
    email: str | None = None
    password: str | None = None

    @field_validator('email')
    @classmethod
    def email_not_empty(cls, v):
        if v is None:
            return v
        if not v.strip():
            raise ValueError('email is required')
        return v.strip()

    @field_validator('password')
    @classmethod
    def password_not_empty(cls, v):
        if v is None:
            return v
        if not v:
            raise ValueError('password is required')
        return v


class CreateAnnouncement(BaseModel):
    title: str
    description: str

    @field_validator('title')
    @classmethod
    def title_not_empty(cls, v):
        if not v or not v.strip():
            raise ValueError('title is required')
        return v.strip()

    @field_validator('description')
    @classmethod
    def description_not_empty(cls, v):
        if not v or not v.strip():
            raise ValueError('description is required')
        return v.strip()


class UpdateAnnouncement(BaseModel):
    title: str | None = None
    description: str | None = None

    @field_validator('title')
    @classmethod
    def title_not_empty(cls, v):
        if v is None:
            return v
        if not v.strip():
            raise ValueError('title is required')
        return v.strip()

    @field_validator('description')
    @classmethod
    def description_not_empty(cls, v):
        if v is None:
            return v
        if not v.strip():
            raise ValueError('description is required')
        return v.strip()


def validate(json_data: dict | None, schema_cls: type[BaseModel]) -> dict:
    if not isinstance(json_data, dict):
        raise HttpError('invalid json body', 400)
    try:
        return schema_cls(**json_data).model_dump()
    except ValidationError as err:
        errors = err.errors()
        for e in errors:
            e.pop('ctx', None)
        raise HttpError(errors, 400)
