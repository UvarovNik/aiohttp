import pytest

from app.server import create_app


@pytest.fixture
async def client(aiohttp_client):
    app = create_app(
        db_url='sqlite+aiosqlite:///:memory:',
        secret_key='test-secret-key',
        token_max_age=3600,
    )
    return await aiohttp_client(app)


async def register_user(client, email, password):
    response = await client.post('/users', json={'email': email, 'password': password})
    assert response.status == 201
    data = await response.json()
    return data['id']


async def login_user(client, email, password):
    response = await client.post('/login', json={'email': email, 'password': password})
    assert response.status == 200
    data = await response.json()
    return data['token']


def auth_headers(token):
    return {'Authorization': f'Bearer {token}'}


async def create_announcement(client, title, description, token):
    return await client.post(
        '/announcements',
        json={'title': title, 'description': description},
        headers=auth_headers(token),
    )


async def get_announcement(client, announcement_id):
    return await client.get(f'/announcements/{announcement_id}')


async def delete_announcement(client, announcement_id, token=None):
    headers = auth_headers(token) if token else {}
    return await client.delete(f'/announcements/{announcement_id}', headers=headers)
