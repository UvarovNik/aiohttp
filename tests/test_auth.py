from app.server import create_app, create_token
from tests.conftest import auth_headers, login_user, register_user


async def test_register_success(client):
    response = await client.post('/users', json={
        'email': 'new@example.com',
        'password': 'securepass',
    })
    assert response.status == 201
    data = await response.json()
    assert data['email'] == 'new@example.com'
    assert isinstance(data['id'], int)
    assert 'password_hash' not in data


async def test_register_duplicate_email(client):
    await register_user(client, 'dup@example.com', 'pass123')
    response = await client.post('/users', json={
        'email': 'dup@example.com',
        'password': 'pass456',
    })
    assert response.status == 400
    assert 'error' in await response.json()


async def test_register_missing_fields(client):
    response = await client.post('/users', json={'email': 'test@example.com'})
    assert response.status == 400


async def test_register_invalid_json_body(client):
    response = await client.post(
        '/users',
        data='not json',
        headers={'Content-Type': 'text/plain'},
    )
    assert response.status == 400
    assert 'error' in await response.json()


async def test_login_success(client):
    await register_user(client, 'login@example.com', 'correctpass')
    response = await client.post('/login', json={
        'email': 'login@example.com',
        'password': 'correctpass',
    })
    assert response.status == 200
    assert 'token' in await response.json()


async def test_login_wrong_password(client):
    await register_user(client, 'wrong@example.com', 'correctpass')
    response = await client.post('/login', json={
        'email': 'wrong@example.com',
        'password': 'wrongpass',
    })
    assert response.status == 401


async def test_login_user_not_found(client):
    response = await client.post('/login', json={
        'email': 'nobody@example.com',
        'password': 'pass',
    })
    assert response.status == 401


async def test_login_missing_fields(client):
    response = await client.post('/login', json={'email': 'login@example.com'})
    assert response.status == 400


async def test_get_user_success(client):
    user_id = await register_user(client, 'getuser@example.com', 'correctpass')
    response = await client.get(f'/users/{user_id}')
    assert response.status == 200
    data = await response.json()
    assert data['email'] == 'getuser@example.com'
    assert 'password_hash' not in data


async def test_get_user_not_found(client):
    response = await client.get('/users/9999')
    assert response.status == 404


async def test_patch_user_as_owner(client):
    user_id = await register_user(client, 'patchuser@example.com', 'oldpass')
    token = await login_user(client, 'patchuser@example.com', 'oldpass')
    response = await client.patch(
        f'/users/{user_id}',
        json={'email': 'new@example.com'},
        headers=auth_headers(token),
    )
    assert response.status == 200
    assert (await response.json())['email'] == 'new@example.com'


async def test_patch_user_without_auth(client):
    user_id = await register_user(client, 'patchnoauth@example.com', 'pass123')
    response = await client.patch(f'/users/{user_id}', json={'email': 'x@example.com'})
    assert response.status == 401


async def test_patch_user_as_other_user(client):
    owner_id = await register_user(client, 'owner@example.com', 'pass123')
    await register_user(client, 'other@example.com', 'pass456')
    other_token = await login_user(client, 'other@example.com', 'pass456')
    response = await client.patch(
        f'/users/{owner_id}',
        json={'email': 'hacked@example.com'},
        headers=auth_headers(other_token),
    )
    assert response.status == 403


async def test_patch_user_empty_email(client):
    user_id = await register_user(client, 'patchempty@example.com', 'pass123')
    token = await login_user(client, 'patchempty@example.com', 'pass123')
    response = await client.patch(
        f'/users/{user_id}',
        json={'email': '   '},
        headers=auth_headers(token),
    )
    assert response.status == 400


async def test_delete_user_as_owner(client):
    user_id = await register_user(client, 'deleteuser@example.com', 'pass123')
    token = await login_user(client, 'deleteuser@example.com', 'pass123')
    response = await client.delete(f'/users/{user_id}', headers=auth_headers(token))
    assert response.status == 200
    assert (await client.get(f'/users/{user_id}')).status == 404


async def test_delete_user_as_other_user(client):
    owner_id = await register_user(client, 'delowner@example.com', 'pass123')
    await register_user(client, 'delother@example.com', 'pass456')
    other_token = await login_user(client, 'delother@example.com', 'pass456')
    response = await client.delete(f'/users/{owner_id}', headers=auth_headers(other_token))
    assert response.status == 403


async def test_expired_token(aiohttp_client):
    app = create_app(
        db_url='sqlite+aiosqlite:///:memory:',
        secret_key='test-secret-key',
        token_max_age=-1,
    )
    client = await aiohttp_client(app)
    user_id = await register_user(client, 'expired@example.com', 'pass123')
    token = create_token(app, user_id)
    response = await client.delete(f'/users/{user_id}', headers=auth_headers(token))
    assert response.status == 401
    assert 'expired' in (await response.json())['error'].lower()


async def test_post_on_user_item_not_allowed(client):
    response = await client.post('/users/1', json={'email': 'a@b.com', 'password': '123'})
    assert response.status == 405
