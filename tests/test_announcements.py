from tests.conftest import (
    auth_headers,
    create_announcement,
    delete_announcement,
    get_announcement,
    login_user,
    register_user,
)


async def test_create_announcement_success(client):
    await register_user(client, 'creator@example.com', 'pass123')
    token = await login_user(client, 'creator@example.com', 'pass123')
    response = await create_announcement(client, 'Test ad', 'Test description', token)
    assert response.status == 201
    data = await response.json()
    assert data['title'] == 'Test ad'
    assert data['description'] == 'Test description'
    assert data['owner']['email'] == 'creator@example.com'


async def test_create_announcement_without_auth(client):
    await register_user(client, 'nobody@example.com', 'pass123')
    response = await client.post('/announcements', json={
        'title': 'Test ad',
        'description': 'Test description',
    })
    assert response.status == 401


async def test_create_announcement_rejects_x_user_id_header(client):
    user_id = await register_user(client, 'spoof@example.com', 'pass123')
    response = await client.post(
        '/announcements',
        json={'title': 'Spoofed', 'description': 'Should fail'},
        headers={'X-User-Id': str(user_id)},
    )
    assert response.status == 401


async def test_create_announcement_invalid_token(client):
    response = await client.post(
        '/announcements',
        json={'title': 'Bad token', 'description': 'Should fail'},
        headers=auth_headers('not-a-valid-token'),
    )
    assert response.status == 401


async def test_create_announcement_missing_fields(client):
    await register_user(client, 'missing@example.com', 'pass123')
    token = await login_user(client, 'missing@example.com', 'pass123')
    response = await create_announcement(client, 'Only title', '', token)
    assert response.status == 400


async def test_get_announcement_success(client):
    await register_user(client, 'getuser@example.com', 'pass123')
    token = await login_user(client, 'getuser@example.com', 'pass123')
    created = await (await create_announcement(client, 'Get me', 'Find me', token)).json()
    response = await get_announcement(client, created['id'])
    assert response.status == 200
    assert (await response.json())['title'] == 'Get me'


async def test_get_announcement_not_found(client):
    response = await get_announcement(client, 9999)
    assert response.status == 404


async def test_delete_announcement_as_owner(client):
    await register_user(client, 'owner@example.com', 'pass123')
    token = await login_user(client, 'owner@example.com', 'pass123')
    created = await (await create_announcement(client, 'Delete me', 'Please delete', token)).json()
    response = await delete_announcement(client, created['id'], token)
    assert response.status == 200
    assert (await get_announcement(client, created['id'])).status == 404


async def test_delete_announcement_as_non_owner(client):
    await register_user(client, 'owner2@example.com', 'pass123')
    owner_token = await login_user(client, 'owner2@example.com', 'pass123')
    await register_user(client, 'other@example.com', 'pass456')
    other_token = await login_user(client, 'other@example.com', 'pass456')
    created = await (await create_announcement(client, 'Not yours', 'Cannot delete', owner_token)).json()
    response = await delete_announcement(client, created['id'], other_token)
    assert response.status == 403
    assert 'owner' in (await response.json())['error'].lower()


async def test_delete_announcement_not_found(client):
    await register_user(client, 'nobody2@example.com', 'pass123')
    token = await login_user(client, 'nobody2@example.com', 'pass123')
    response = await delete_announcement(client, 9999, token)
    assert response.status == 404


async def test_patch_announcement_as_owner(client):
    await register_user(client, 'patchowner@example.com', 'pass123')
    token = await login_user(client, 'patchowner@example.com', 'pass123')
    created = await (await create_announcement(client, 'Old title', 'Old description', token)).json()

    response = await client.patch(
        f"/announcements/{created['id']}",
        json={'title': 'New title'},
        headers=auth_headers(token),
    )
    assert response.status == 200
    data = await response.json()
    assert data['title'] == 'New title'
    assert data['description'] == 'Old description'


async def test_patch_announcement_as_non_owner(client):
    await register_user(client, 'patchowner2@example.com', 'pass123')
    owner_token = await login_user(client, 'patchowner2@example.com', 'pass123')
    await register_user(client, 'patchother@example.com', 'pass456')
    other_token = await login_user(client, 'patchother@example.com', 'pass456')
    created = await (await create_announcement(client, 'Owner title', 'Owner description', owner_token)).json()

    response = await client.patch(
        f"/announcements/{created['id']}",
        json={'title': 'Hacked'},
        headers=auth_headers(other_token),
    )
    assert response.status == 403
    assert 'owner' in (await response.json())['error'].lower()


async def test_patch_announcement_without_auth(client):
    await register_user(client, 'patchowner3@example.com', 'pass123')
    token = await login_user(client, 'patchowner3@example.com', 'pass123')
    created = await (await create_announcement(client, 'Title', 'Description', token)).json()

    response = await client.patch(
        f"/announcements/{created['id']}",
        json={'title': 'No auth'},
    )
    assert response.status == 401


async def test_patch_announcement_not_found(client):
    await register_user(client, 'patchnobody@example.com', 'pass123')
    token = await login_user(client, 'patchnobody@example.com', 'pass123')
    response = await client.patch(
        '/announcements/9999',
        json={'title': 'Missing'},
        headers=auth_headers(token),
    )
    assert response.status == 404


async def test_patch_announcement_empty_title(client):
    await register_user(client, 'patchempty@example.com', 'pass123')
    token = await login_user(client, 'patchempty@example.com', 'pass123')
    created = await (await create_announcement(client, 'Valid', 'Description', token)).json()

    response = await client.patch(
        f"/announcements/{created['id']}",
        json={'title': '   '},
        headers=auth_headers(token),
    )
    assert response.status == 400


async def test_cyrillic_json_response_not_escaped(client):
    await register_user(client, 'cyrillic@example.com', 'pass123')
    token = await login_user(client, 'cyrillic@example.com', 'pass123')
    response = await create_announcement(client, 'Продам велосипед', 'Почти новый', token)
    assert response.status == 201
    raw_body = await response.text()
    assert 'Продам велосипед' in raw_body
    assert 'Почти новый' in raw_body
    assert '\\u04' not in raw_body


async def test_post_on_announcement_item_not_allowed(client):
    response = await client.post('/announcements/1', json={'title': 'A', 'description': 'B'})
    assert response.status == 405
