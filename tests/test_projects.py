import os, json, logging, pytest
from fastapi.testclient import TestClient
from backend.app.main import app
from backend.app.supabase_client import SupabaseError
from tests.test_jwt_verification import create_token

client = TestClient(app)

@pytest.fixture(autouse=True)
def env(monkeypatch):
    monkeypatch.setenv('SUPABASE_URL', 'https://example.supabase.co')
    monkeypatch.setenv('SUPABASE_ANON_KEY', 'example-anon-key')
    monkeypatch.setenv('SUPABASE_JWKS', json.dumps({"keys":[{"kty":"oct","k":"dGVzdC1zZWNyZXQta2V5","alg":"HS256","kid":"test-key"}]}))

@pytest.fixture
def token():
    return create_token()

def _auth(token):
    return {'Authorization': f'Bearer {token}'}

def test_list_projects(monkeypatch, token):
    monkeypatch.setattr('backend.app.routers.projects.select_projects', lambda token: [{"id":"uuid-1","name":"P","owner_id":"user-123"}])
    r = client.get('/api/projects', headers={'Authorization': f'Bearer {token}'}, follow_redirects=False)
    assert r.status_code == 200
    assert r.json()[0]['id'] == 'uuid-1'

def test_create_project(monkeypatch, token):
    monkeypatch.setattr('backend.app.routers.projects.insert_project', lambda payload, token: {"id":"uuid-2","name":payload["name"],"owner_id":"user-123"})
    r = client.post('/api/projects', json={'name':'New'}, headers={'Authorization': f'Bearer {token}'}, follow_redirects=False)
    assert r.status_code == 201
    assert r.json()['id'] == 'uuid-2'

def test_projects_answer_with_the_trailing_slash_too(monkeypatch, token):
    monkeypatch.setattr('backend.app.routers.projects.select_projects', lambda token: [{"id":"uuid-1","name":"P","owner_id":"user-123"}])
    monkeypatch.setattr('backend.app.routers.projects.insert_project', lambda payload, token: {"id":"uuid-2","name":payload["name"],"owner_id":"user-123"})
    listed = client.get('/api/projects/', headers={'Authorization': f'Bearer {token}'}, follow_redirects=False)
    created = client.post('/api/projects/', json={'name':'New'}, headers={'Authorization': f'Bearer {token}'}, follow_redirects=False)
    assert listed.status_code == 200
    assert listed.json()[0]['id'] == 'uuid-1'
    assert created.status_code == 201
    assert created.json()['id'] == 'uuid-2'

def test_get_project(monkeypatch, token):
    monkeypatch.setattr('backend.app.routers.projects.select_project', lambda pid, token: {"id":pid,"name":"P","owner_id":"user-123"})
    r = client.get('/api/projects/uuid-1', headers={'Authorization': f'Bearer {token}'})
    assert r.status_code == 200
    assert r.json()['id'] == 'uuid-1'

def test_update_project(monkeypatch, token):
    monkeypatch.setattr('backend.app.routers.projects.select_project', lambda pid, token: {"id":pid,"name":"P","owner_id":"user-123"})
    monkeypatch.setattr('backend.app.routers.projects.update_project', lambda pid, payload, token: {"id":pid,"name":payload["name"],"owner_id":"user-123"})
    r = client.patch('/api/projects/uuid-1', json={'name':'Updated'}, headers={'Authorization': f'Bearer {token}'})
    assert r.status_code == 200
    assert r.json()['name'] == 'Updated'

def test_delete_project(monkeypatch, token):
    monkeypatch.setattr('backend.app.routers.projects.select_project', lambda pid, token: {"id":pid,"name":"P","owner_id":"user-123"})
    monkeypatch.setattr('backend.app.routers.projects.delete_project', lambda pid, token: None)
    r = client.delete('/api/projects/uuid-1', headers={'Authorization': f'Bearer {token}'})
    assert r.status_code == 204

def test_unauthenticated():
    r = client.get('/api/projects')
    assert r.status_code == 401

def test_missing_project(monkeypatch, token):
    def raise_not_found(pid, token):
        raise RuntimeError('Project not found')
    monkeypatch.setattr('backend.app.routers.projects.select_project', raise_not_found)
    r = client.get('/api/projects/missing', headers={'Authorization': f'Bearer {token}'})
    assert r.status_code in (404, 500)

def test_invalid_payload(monkeypatch, token):
    monkeypatch.setattr('backend.app.routers.projects.insert_project', lambda payload, token: (_ for _ in ()).throw(ValueError('bad')))
    r = client.post('/api/projects', json={}, headers={'Authorization': f'Bearer {token}'})
    assert r.status_code in (400, 422, 500)


def test_project_name_is_required(token):
    r = client.post('/api/projects', json={}, headers={'Authorization': f'Bearer {token}'})
    assert r.status_code == 422


def test_blank_project_name_is_rejected(token):
    r = client.post('/api/projects', json={'name': '   '}, headers={'Authorization': f'Bearer {token}'})
    assert r.status_code == 422


def test_only_the_name_is_sent_to_supabase(monkeypatch, token):
    sent = {}

    def fake_insert(payload, token):
        sent.update(payload)
        return {"id": "uuid-3", "owner_id": "user-123", **payload}

    monkeypatch.setattr('backend.app.routers.projects.insert_project', fake_insert)
    r = client.post(
        '/api/projects',
        json={'name': '  Lab  ', 'owner_id': 'attacker'},
        headers={'Authorization': f'Bearer {token}'},
    )

    assert r.status_code == 201
    assert sent == {'name': 'Lab'}


def test_project_write_failure_hides_database_details(monkeypatch, token, caplog):
    def duplicate(payload, token):
        raise SupabaseError(
            'duplicate key value violates unique constraint "projects_pkey" (23505)',
            status_code=409,
        )

    monkeypatch.setattr('backend.app.routers.projects.insert_project', duplicate)

    with caplog.at_level(logging.WARNING, logger='backend.app.errors'):
        r = client.post('/api/projects', json={'name': 'New'}, headers=_auth(token), follow_redirects=False)

    assert r.status_code == 409
    assert r.json() == {'detail': 'The request could not be processed. Please try again.'}
    assert 'projects_pkey' not in r.text
    # The cause is kept in the server log.
    assert 'projects_pkey' in caplog.text


def test_unexpected_project_write_failure_is_generic_and_logged(monkeypatch, token, caplog):
    def broken(payload, token):
        raise RuntimeError('connection to db user=admin password=hunter2 failed')

    monkeypatch.setattr('backend.app.routers.projects.insert_project', broken)

    with caplog.at_level(logging.ERROR, logger='backend.app.routers.projects'):
        r = client.post('/api/projects', json={'name': 'New'}, headers=_auth(token), follow_redirects=False)

    assert r.status_code == 400
    assert r.json() == {'detail': 'Could not create the project. Please try again.'}
    for leaked in ('hunter2', 'admin', 'Traceback', 'RuntimeError'):
        assert leaked not in r.text
    assert 'hunter2' in caplog.text
    assert 'Traceback' in caplog.text


def test_project_listing_failure_is_generic(monkeypatch, token):
    def unreachable(token):
        raise SupabaseError('Unable to reach Supabase.', status_code=502)

    monkeypatch.setattr('backend.app.routers.projects.select_projects', unreachable)

    r = client.get('/api/projects', headers=_auth(token), follow_redirects=False)

    assert r.status_code == 502
    assert r.json() == {'detail': 'The service is temporarily unavailable. Please try again.'}


def test_project_lookup_failure_hides_database_details(monkeypatch, token):
    def missing_column(project_id, token):
        raise SupabaseError(
            "Could not find the 'name' column of 'projects' in the schema cache (PGRST204)",
            status_code=400,
        )

    monkeypatch.setattr('backend.app.routers.projects.select_project', missing_column)

    r = client.get('/api/projects/uuid-1', headers=_auth(token))

    assert r.status_code == 400
    assert r.json() == {'detail': 'The request could not be processed. Please try again.'}
    assert 'projects' not in r.text


def test_missing_project_is_reported_without_the_exception_text(monkeypatch, token):
    def raise_not_found(project_id, token):
        raise RuntimeError('Project not found in table public.projects at /srv/app')

    monkeypatch.setattr('backend.app.routers.projects.select_project', raise_not_found)

    r = client.get('/api/projects/missing', headers=_auth(token))

    assert r.status_code == 404
    assert r.json() == {'detail': 'Project not found.'}
