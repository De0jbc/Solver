"""Authentication guards use synthetic CSV credentials and real API sessions."""
from copy import deepcopy
from datetime import datetime,timezone
from pathlib import Path
from urllib.parse import urlsplit,parse_qs
import csv
import time

import pytest
from fastapi.testclient import TestClient
import auth
from app import app

DEMO = {"Javier.Berlinches":"JavierDemo2026!","Fernando":"FernandoDemo2026!"}
ROOT = Path(__file__).resolve().parent.parent

def write_rows(path,rows):
    with path.open("w",encoding="utf-8",newline="") as stream:
        writer = csv.DictWriter(stream,fieldnames=["username","display_name","password_hash","active"])
        writer.writeheader()
        writer.writerows(rows)

def change_user(path,username,**changes):
    with path.open(encoding="utf-8-sig",newline="") as stream:
        rows = list(csv.DictReader(stream))
    for row in rows:
        if row["username"].casefold() == username.casefold():
            row.update(changes)
    write_rows(path,rows)

@pytest.fixture(scope="module")
def seed_rows(synthetic_user_rows):
    # Synthetic accounts are independent of administrator-maintained credentials.
    return deepcopy(synthetic_user_rows)

@pytest.fixture(autouse=True)
def isolated_auth(tmp_path,monkeypatch,seed_rows):
    """Replace test stores, then restore business sessions rather than clearing them."""
    path = tmp_path/"users.csv"
    write_rows(path,deepcopy(seed_rows))
    monkeypatch.delenv("USERS_CSV_PATH",raising=False)
    monkeypatch.setattr(auth,"USERS_CSV",path)
    for name in ("_SESSIONS","_DOWNLOAD_TICKETS","_LOGIN_ATTEMPTS"):
        monkeypatch.setattr(auth,name,{})
    yield path

@pytest.fixture
def client():
    with TestClient(app,client=("pytest-auth",52000)) as value:
        yield value

def login(client,username="Javier.Berlinches",password=None):
    canonical = next((name for name in DEMO if name.casefold()==username.casefold()),None)
    response = client.post("/auth/login",json={
        "username":username,"password":password if password is not None else DEMO[canonical]})
    assert response.status_code == 200,response.text
    return response.json()

def bearer(session):
    return {"Authorization":"Bearer "+session["access_token"]}

def ticket(client,session,path="/datasets/enterprise/skus.csv"):
    response = client.post("/auth/download-ticket",headers=bearer(session),json={"path":path})
    assert response.status_code == 200,response.text
    return response.json()["url"]

def test_fixture_credentials_are_hashes_and_private_files_are_not_served(client,seed_rows):
    for row in seed_rows:
        assert row["password_hash"].startswith("pbkdf2_sha256$")
        assert all(password not in row["password_hash"] for password in DEMO.values())
        assert auth.verify_password(DEMO[row["username"]],row["password_hash"])
        assert not auth.verify_password("incorrect",row["password_hash"])
    session = login(client)
    assert client.get("/data/users.csv").status_code == 401
    assert client.get("/data/users.csv",headers=bearer(session)).status_code == 404
    for path in ("/ui/users.csv","/ui/%2e%2e/data/users.csv"):
        response = client.get(path,headers=bearer(session))
        assert response.status_code == 404
        assert "pbkdf2_sha256$" not in response.text


def test_planning_catalogues_and_readiness_require_authenticated_session(client):
    assert client.get('/planning/catalogues').status_code == 401
    assert client.get('/implementation/readiness').status_code == 401
    session = login(client)
    headers = bearer(session)
    catalogues = client.get('/planning/catalogues', headers=headers)
    readiness = client.get('/implementation/readiness', headers=headers)
    assert catalogues.status_code == 200
    assert len(catalogues.json()['decisions']) == 57
    assert readiness.status_code == 200
    assert readiness.json()['summary']['total'] == 30


def test_initial_admin_is_created_from_environment_without_storing_plaintext(client,isolated_auth,monkeypatch):
    isolated_auth.unlink()
    monkeypatch.setenv("INITIAL_ADMIN_USERNAME","Render.Admin")
    monkeypatch.setenv("INITIAL_ADMIN_PASSWORD","RenderSecret2026!")

    response = client.post("/auth/login",json={
        "username":"render.admin","password":"RenderSecret2026!"})

    assert response.status_code == 200,response.text
    users = auth.load_users(isolated_auth)
    user = users["render.admin"]
    assert user["display_name"] == "Render.Admin"
    assert auth.verify_password("RenderSecret2026!",user["password_hash"])
    assert b"RenderSecret2026!" not in isolated_auth.read_bytes()


def test_partial_initial_admin_configuration_fails_closed(client,isolated_auth,monkeypatch):
    isolated_auth.unlink()
    monkeypatch.setenv("INITIAL_ADMIN_USERNAME","Render.Admin")
    monkeypatch.delenv("INITIAL_ADMIN_PASSWORD",raising=False)

    response = client.post("/auth/login",json={"username":"Render.Admin","password":"x"})

    assert response.status_code == 503
    assert not isolated_auth.exists()


@pytest.mark.parametrize("username",["Javier.Berlinches","javier.berlinches","JAVIER.BERLINCHES","Fernando","fernando"])
def test_login_is_case_insensitive_and_returns_canonical_identity(client,username):
    session = login(client,username)
    expected = next(name for name in DEMO if name.casefold()==username.casefold())
    assert session["token_type"].lower() == "bearer"
    assert len(session["access_token"]) >= 32
    assert session["user"]["username"] == expected
    assert session["user"]["display_name"]
    assert datetime.fromisoformat(session["expires_at"]) > datetime.now(timezone.utc)
    me = client.get("/auth/me",headers=bearer(session))
    assert me.status_code == 200,me.text
    assert me.json()["user"]["username"] == expected
    assert client.get("/scenario",headers=bearer(session)).status_code == 200
    assert "password_hash" not in me.text

def test_invalid_credentials_do_not_disclose_username_existence(client):
    responses = [client.post("/auth/login",json={"username":username,"password":"incorrect"})
                 for username in ("Javier.Berlinches","NoSuchUser")]
    assert [response.status_code for response in responses] == [401,401]
    assert responses[0].json() == responses[1].json()
    assert responses[0].json()["detail"] == "Invalid username or password"

PROTECTED = [
    ("GET","/scenario"),("GET","/scenarios"),("GET","/plans"),("GET","/events"),
    ("GET","/decision-options"),("GET","/agent/providers"),("GET","/planner/capabilities"),
    ("GET","/datasets/schema"),("GET","/datasets/enterprise"),("GET","/datasets/fmcg1000"),
    ("GET","/datasets/enterprise/skus.csv"),("GET","/datasets/fmcg1000/skus.csv"),
    ("GET","/auth/me"),("POST","/auth/logout"),("POST","/auth/download-ticket"),
    ("POST","/solve"),("POST","/compare"),("POST","/scenarios/validate"),
    ("POST","/planner/recommendations"),("POST","/planner/validate"),("POST","/planner/simulate"),
    ("POST","/planner/runs/missing/report"),("POST","/reports/scenario"),("POST","/datasets/stage"),
    ("POST","/plans/missing/approve"),("POST","/plans/missing/publish"),
]
@pytest.mark.parametrize("method,path",PROTECTED)
def test_business_endpoints_are_protected_by_default(client,method,path):
    response = client.request(method,path,headers={"x-demo-role":"publisher"},json={} if method=="POST" else None)
    assert response.status_code == 401,response.text
    assert response.json()["detail"] == "Authentication required"

@pytest.mark.parametrize("header",["Basic dXNlcjpwYXNz","Bearer not-a-session","Bearer","Token example"])
def test_invalid_authorization_cannot_access_scenario(client,header):
    assert client.get("/scenario",headers={"Authorization":header}).status_code == 401

def test_health_login_shell_docs_and_preflight_remain_public(client):
    for path in ("/health","/","/ui/index.html","/ui/style.css","/docs","/openapi.json"):
        response = client.get(path)
        # A nonexistent static stylesheet can be 404, never an authentication gate.
        assert response.status_code in (200,404), (path,response.text)
    response = client.options("/planner/simulate",headers={
        "Origin":"http://localhost:5173","Access-Control-Request-Method":"POST",
        "Access-Control-Request-Headers":"authorization,content-type"})
    assert response.status_code == 200,response.text
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"

def test_sessions_are_distinct_and_logout_revokes_only_that_session(client):
    first,second = login(client),login(client)
    assert first["access_token"] != second["access_token"]
    assert client.post("/auth/logout",headers=bearer(first)).status_code == 204
    assert client.get("/auth/me",headers=bearer(first)).status_code == 401
    assert client.get("/auth/me",headers=bearer(second)).status_code == 200

def test_expired_session_is_rejected(client):
    session = login(client)
    next(iter(auth._SESSIONS.values()))["expires_at"] = time.time()-1
    assert client.get("/scenario",headers=bearer(session)).status_code == 401

@pytest.mark.parametrize("mutation",["disable","password"])
def test_csv_account_changes_revoke_existing_session_and_tickets(client,isolated_auth,seed_rows,mutation):
    session = login(client)
    url = ticket(client,session)
    if mutation == "disable":
        change_user(isolated_auth,"Javier.Berlinches",active="false")
    else:
        replacement = next(row["password_hash"] for row in seed_rows if row["username"]=="Fernando")
        change_user(isolated_auth,"Javier.Berlinches",password_hash=replacement)
    assert client.get("/auth/me",headers=bearer(session)).status_code == 401
    assert client.get(url).status_code == 401
    assert client.post("/auth/login",json={
        "username":"Javier.Berlinches","password":DEMO["Javier.Berlinches"]}).status_code == 401
    if mutation == "password":
        assert login(client,"Javier.Berlinches",DEMO["Fernando"])["user"]["username"] == "Javier.Berlinches"

def test_login_attempt_limit_is_case_insensitive(client):
    for index in range(auth.LOGIN_RATE_LIMIT):
        response = client.post("/auth/login",json={
            "username":"JAVIER.BERLINCHES" if index%2 else "javier.berlinches","password":"incorrect"})
        assert response.status_code == 401,response.text
    response = client.post("/auth/login",json={
        "username":"Javier.Berlinches","password":DEMO["Javier.Berlinches"]})
    assert response.status_code == 429,response.text
    assert int(response.headers["retry-after"]) >= 1

def test_download_ticket_is_short_lived_exact_path_get_only_and_single_use(client):
    session = login(client)
    url = ticket(client,session)
    parsed = urlsplit(url)
    assert parsed.path == "/datasets/enterprise/skus.csv"
    query = parse_qs(parsed.query)
    assert set(query) == {"download_ticket"}
    assert session["access_token"] not in url
    stored = next(iter(auth._DOWNLOAD_TICKETS.values()))
    assert 28 <= stored["expires_at"]-time.time() <= 31
    downloaded = client.get(url)
    assert downloaded.status_code == 200,downloaded.text
    assert "sku" in downloaded.text.lower()
    assert client.get(url).status_code == 401
    another = ticket(client,session)
    assert client.post(another,json={}).status_code == 401
    wrong = another.replace("/skus.csv","/plants.csv")
    assert client.get(wrong).status_code == 401

@pytest.mark.parametrize("bad_path",[
    "/data/users.csv","/ui/index.html","https://example.com/data.csv","//example.com/file.csv",
    "/datasets/enterprise/../users.csv","/datasets/enterprise/%2e%2e/users.csv",
    "/datasets/enterprise/skus.csv?x=1","/datasets/enterprise/skus.csv#part",
    "/datasets/enterprise\\..\\users.csv",
])
def test_download_ticket_rejects_traversal_and_non_dataset_paths(client,bad_path):
    session = login(client)
    response = client.post("/auth/download-ticket",headers=bearer(session),json={"path":bad_path})
    assert response.status_code in (400,422),response.text

def test_ticket_expires_and_logout_also_revokes_download(client):
    session = login(client)
    url = ticket(client,session)
    next(iter(auth._DOWNLOAD_TICKETS.values()))["expires_at"] = time.time()-1
    assert client.get(url).status_code == 401
    fresh = ticket(client,session)
    assert client.post("/auth/logout",headers=bearer(session)).status_code == 204
    assert client.get(fresh).status_code == 401

def test_missing_user_registry_fails_closed(client,isolated_auth):
    session = login(client)
    isolated_auth.unlink()
    response = client.get("/scenario",headers=bearer(session))
    assert response.status_code == 503,response.text
    assert response.json()["detail"] == "User authentication is unavailable"
    response = client.post("/auth/login",json={
        "username":"Javier.Berlinches","password":DEMO["Javier.Berlinches"]})
    assert response.status_code == 503,response.text
    assert str(isolated_auth) not in response.text

@pytest.mark.parametrize("corruption",["duplicate_casefold_user","plaintext_hash"])
def test_malformed_user_registry_fails_closed(client,isolated_auth,seed_rows,corruption):
    session = login(client)
    rows = deepcopy(seed_rows)
    if corruption == "duplicate_casefold_user":
        duplicate = deepcopy(rows[0])
        duplicate["username"] = duplicate["username"].swapcase()
        rows.append(duplicate)
    else:
        rows[0]["password_hash"] = "plaintext-password"
    write_rows(isolated_auth,rows)
    response = client.get("/scenario",headers=bearer(session))
    assert response.status_code == 503,response.text
    assert response.json()["detail"] == "User authentication is unavailable"
    response = client.post("/auth/login",json={
        "username":"Javier.Berlinches","password":DEMO["Javier.Berlinches"]})
    assert response.status_code == 503,response.text
    assert "plaintext-password" not in response.text


def test_project_user_registry_schema_without_fixed_credentials():
    # Read the real project file explicitly, without prescribing its account names,
    # active flags or passwords. Auth/session tests use temporary registries.
    users = auth.load_users(ROOT/"data"/"users.csv")
    assert isinstance(users,dict)
    for key,user in users.items():
        assert key == auth.normalize_username(user["username"])
        assert isinstance(user["display_name"],str) and user["display_name"]
        assert isinstance(user["active"],bool)
        assert user["password_hash"].startswith("pbkdf2_sha256$")
