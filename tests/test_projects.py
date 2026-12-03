import os, json, pytest
from fastapi.testclient import TestClient
from backend.app.main import app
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

def test_list_projects(monkeypatch, token):
    monkeypatch.setattr('backend.app.routers.projects.select_projects', lambda token: [{"id":"uuid-1","name":"P","owner_id":"user-123"}])
    r = client.get('/api/projects', headers={'Authorization': f'Bearer {token}'})
    assert r.status_code == 200
    assert r.json()[0]['id'] == 'uuid-1'

def test_create_project(monkeypatch, token):
    monkeypatch.setattr('backend.app.routers.projects.insert_project', lambda payload, token: {"id":"uuid-2","name":payload["name"],"owner_id":"user-123"})
    r = client.post('/api/projects', json={'name':'New'}, headers={'Authorization': f'Bearer {token}'})
    assert r.status_code == 201
    assert r.json()['id'] == 'uuid-2'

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
