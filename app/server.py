import asyncio
import functools
import json
import os

import bcrypt
from aiohttp import web
from dotenv import load_dotenv
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import selectinload

import app.db as db
from app.errors import HttpError
from app.schema import (
    CreateAnnouncement,
    CreateUser,
    LoginUser,
    UpdateAnnouncement,
    UpdateUser,
    validate,
)

load_dotenv()

_json_dumps = functools.partial(json.dumps, ensure_ascii=False)


def json_response(data, status: int = 200) -> web.Response:
    return web.json_response(data, status=status, dumps=_json_dumps)


async def parse_json(request: web.Request) -> dict | None:
    try:
        return await request.json()
    except (json.JSONDecodeError, UnicodeDecodeError, ValueError):
        return None


def _hash_password_sync(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def _check_password_sync(password: str, password_hash: str) -> bool:
    return bcrypt.checkpw(password.encode(), password_hash.encode())


async def hash_password(password: str) -> str:
    return await asyncio.to_thread(_hash_password_sync, password)


async def check_password(password: str, password_hash: str) -> bool:
    return await asyncio.to_thread(_check_password_sync, password, password_hash)


def get_token_serializer(app: web.Application) -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(app['SECRET_KEY'], salt='auth-token')


def create_token(app: web.Application, user_id: int) -> str:
    return get_token_serializer(app).dumps({'user_id': user_id})


def verify_token(app: web.Application, token: str) -> int:
    try:
        data = get_token_serializer(app).loads(token, max_age=app['TOKEN_MAX_AGE'])
    except SignatureExpired:
        raise HttpError('token expired', 401)
    except BadSignature:
        raise HttpError('invalid token', 401)
    user_id = data.get('user_id') if isinstance(data, dict) else None
    if not isinstance(user_id, int):
        raise HttpError('invalid token', 401)
    return user_id


# ---- Middlewares ----

@web.middleware
async def error_middleware(request: web.Request, handler):
    try:
        return await handler(request)
    except HttpError as err:
        return json_response({'error': err.message}, status=err.status_code)


@web.middleware
async def session_middleware(request: web.Request, handler):
    async with request.app['db_session']() as session:
        request['session'] = session
        return await handler(request)


# ---- DB helpers ----

async def get_user(request: web.Request, user_id: int) -> db.User:
    user = await request['session'].get(db.User, user_id)
    if user is None:
        raise HttpError('user not found', 404)
    return user


async def get_user_by_email(request: web.Request, email: str) -> db.User | None:
    stmt = select(db.User).where(db.User.email == email)
    result = await request['session'].execute(stmt)
    return result.scalar_one_or_none()


async def get_current_user_id(request: web.Request) -> int:
    auth_header = request.headers.get('Authorization', '')
    scheme, _, token = auth_header.partition(' ')
    if scheme.lower() != 'bearer' or not token.strip():
        raise HttpError('authorization required', 401)
    user_id = verify_token(request.app, token.strip())
    await get_user(request, user_id)
    return user_id


async def get_announcement(request: web.Request, announcement_id: int) -> db.Announcement:
    stmt = (
        select(db.Announcement)
        .options(selectinload(db.Announcement.owner))
        .where(db.Announcement.id == announcement_id)
    )
    result = await request['session'].execute(stmt)
    announcement = result.scalar_one_or_none()
    if announcement is None:
        raise HttpError('announcement not found', 404)
    return announcement


async def add_user(request: web.Request, user: db.User) -> None:
    session = request['session']
    session.add(user)
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise HttpError('user already exists', 400)


async def add_announcement(request: web.Request, announcement: db.Announcement) -> None:
    session = request['session']
    session.add(announcement)
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise HttpError('failed to create announcement', 400)


# ---- Auth ----

class LoginView(web.View):
    async def post(self):
        json_data = validate(await parse_json(self.request), LoginUser)
        user = await get_user_by_email(self.request, json_data['email'])
        if user is None or not await check_password(json_data['password'], user.password_hash):
            raise HttpError('invalid email or password', 401)
        token = create_token(self.request.app, user.id)
        return json_response({'token': token}, status=200)


class UserView(web.View):
    @property
    def user_id(self) -> int:
        return int(self.request.match_info['user_id'])

    async def get(self):
        user = await get_user(self.request, self.user_id)
        return json_response(user.dict)

    async def post(self):
        json_data = validate(await parse_json(self.request), CreateUser)
        password_hash = await hash_password(json_data['password'])
        user = db.User(email=json_data['email'], password_hash=password_hash)
        await add_user(self.request, user)
        return json_response(user.dict, status=201)

    async def patch(self):
        current_user_id = await get_current_user_id(self.request)
        if current_user_id != self.user_id:
            raise HttpError('only the owner can edit this user', 403)
        json_data = validate(await parse_json(self.request), UpdateUser)
        user = await get_user(self.request, self.user_id)
        if json_data.get('email') is not None:
            user.email = json_data['email']
        if json_data.get('password') is not None:
            user.password_hash = await hash_password(json_data['password'])
        await add_user(self.request, user)
        return json_response(user.dict)

    async def delete(self):
        current_user_id = await get_current_user_id(self.request)
        if current_user_id != self.user_id:
            raise HttpError('only the owner can delete this user', 403)
        user = await get_user(self.request, self.user_id)
        await self.request['session'].delete(user)
        await self.request['session'].commit()
        return json_response({'message': 'deleted'})


# ---- Announcements ----

class AnnouncementView(web.View):
    @property
    def announcement_id(self) -> int:
        return int(self.request.match_info['announcement_id'])

    async def post(self):
        user_id = await get_current_user_id(self.request)
        json_data = validate(await parse_json(self.request), CreateAnnouncement)

        announcement = db.Announcement(
            title=json_data['title'],
            description=json_data['description'],
            owner_id=user_id,
        )
        await add_announcement(self.request, announcement)
        await self.request['session'].refresh(announcement, attribute_names=['owner'])
        return json_response(announcement.dict, status=201)

    async def get(self):
        announcement = await get_announcement(self.request, self.announcement_id)
        return json_response(announcement.dict)

    async def patch(self):
        user_id = await get_current_user_id(self.request)
        announcement = await get_announcement(self.request, self.announcement_id)
        if announcement.owner_id != user_id:
            raise HttpError('only the owner can edit this announcement', 403)

        json_data = validate(await parse_json(self.request), UpdateAnnouncement)
        if json_data.get('title') is not None:
            announcement.title = json_data['title']
        if json_data.get('description') is not None:
            announcement.description = json_data['description']
        await add_announcement(self.request, announcement)
        return json_response(announcement.dict)

    async def delete(self):
        user_id = await get_current_user_id(self.request)
        announcement = await get_announcement(self.request, self.announcement_id)
        if announcement.owner_id != user_id:
            raise HttpError('only the owner can delete this announcement', 403)
        await self.request['session'].delete(announcement)
        await self.request['session'].commit()
        return json_response({'message': 'deleted'})


# ---- App factory ----

def make_orm_context(db_url: str):
    async def orm_context(app: web.Application):
        engine, session_factory = await db.init_db(db_url)
        app['db_engine'] = engine
        app['db_session'] = session_factory
        try:
            yield
        finally:
            await engine.dispose()

    return orm_context


def create_app(
    db_url: str | None = None,
    secret_key: str | None = None,
    token_max_age: int | None = None,
) -> web.Application:
    app = web.Application(middlewares=[error_middleware, session_middleware])
    app['SECRET_KEY'] = secret_key if secret_key is not None else os.getenv('SECRET_KEY', 'dev-secret-key')
    app['TOKEN_MAX_AGE'] = (
        token_max_age if token_max_age is not None else int(os.getenv('TOKEN_MAX_AGE', '3600'))
    )
    resolved_db_url = db_url or os.getenv('DATABASE_URL', 'sqlite+aiosqlite:///app.db')
    app.cleanup_ctx.append(make_orm_context(resolved_db_url))

    app.add_routes([
        web.post('/login', LoginView),
        web.post('/users', UserView),
        web.get(r'/users/{user_id:\d+}', UserView),
        web.patch(r'/users/{user_id:\d+}', UserView),
        web.delete(r'/users/{user_id:\d+}', UserView),
        web.post('/announcements', AnnouncementView),
        web.get(r'/announcements/{announcement_id:\d+}', AnnouncementView),
        web.patch(r'/announcements/{announcement_id:\d+}', AnnouncementView),
        web.delete(r'/announcements/{announcement_id:\d+}', AnnouncementView),
    ])
    return app


if __name__ == '__main__':
    web.run_app(
        create_app(),
        host=os.getenv('HOST', '0.0.0.0'),
        port=int(os.getenv('PORT', '8080')),
    )
