"""Optional plaintext staging is applied only by an atomic administrator import."""
from copy import deepcopy
import csv

import pytest
from fastapi.testclient import TestClient
import auth
import manage_users
from app import app

COLUMNS = ["username","display_name","password","password_hash","active"]
LEGACY_COLUMNS = ["username","display_name","password_hash","active"]
USERNAME = "Javier.Berlinches"
OLD_PASSWORD = "JavierDemo2026!"
PENDING_PASSWORD = "Staged replacement 2026! "

def write_registry(path,rows,columns=COLUMNS):
    with path.open("w",encoding="utf-8",newline="") as stream:
        writer = csv.DictWriter(stream,fieldnames=columns)
        writer.writeheader()
        writer.writerows({key:row.get(key,"") for key in columns} for row in rows)

def read_registry(path):
    with path.open(encoding="utf-8-sig",newline="") as stream:
        reader = csv.DictReader(stream)
        return reader.fieldnames,list(reader)

@pytest.fixture
def registry(tmp_path,monkeypatch,synthetic_user_rows):
    rows = deepcopy(synthetic_user_rows)
    for row in rows:
        row["password"] = ""
    path = tmp_path/"users.csv"
    write_registry(path,rows)
    monkeypatch.delenv("USERS_CSV_PATH",raising=False)
    monkeypatch.setattr(auth,"USERS_CSV",path)
    for name in ("_SESSIONS","_DOWNLOAD_TICKETS","_LOGIN_ATTEMPTS"):
        monkeypatch.setattr(auth,name,{})
    return path

@pytest.fixture
def client(registry):
    with TestClient(app,client=("pytest-password-column",53000)) as value:
        yield value

def sign_in(client,password=OLD_PASSWORD,username=USERNAME):
    return client.post("/auth/login",json={"username":username,"password":password})

def bearer(response):
    return {"Authorization":"Bearer "+response.json()["access_token"]}

def stage_password(path,value=PENDING_PASSWORD):
    _,rows = read_registry(path)
    rows[0]["password"] = value
    write_registry(path,rows)
    return rows

@pytest.mark.parametrize("columns",[COLUMNS,LEGACY_COLUMNS],ids=["five-column","legacy-four-column"])
def test_blank_password_or_legacy_registry_keeps_existing_hash_and_login(client,registry,columns):
    _,rows = read_registry(registry)
    write_registry(registry,rows,columns)
    snapshot = registry.read_bytes()
    hashes = {row["username"]:row["password_hash"] for row in rows}
    response = sign_in(client)
    assert response.status_code == 200,response.text
    users = auth.load_users(registry)
    assert {row["username"]:row["password_hash"] for row in users.values()} == hashes
    assert all("password" not in row for row in users.values())
    assert registry.read_bytes() == snapshot
    assert client.get("/auth/me",headers=bearer(response)).status_code == 200

def test_pending_password_is_ignored_at_runtime_and_never_exposed(client,registry):
    session = sign_in(client)
    assert session.status_code == 200,session.text
    rows = stage_password(registry)
    snapshot = registry.read_bytes()
    users = auth.load_users(registry)
    assert "password" not in users[USERNAME.casefold()]
    assert users[USERNAME.casefold()]["password_hash"] == rows[0]["password_hash"]
    assert client.get("/auth/me",headers=bearer(session)).status_code == 200
    assert sign_in(client).status_code == 200
    rejected = sign_in(client,PENDING_PASSWORD)
    assert rejected.status_code == 401,rejected.text
    for response in (session,rejected,client.get("/auth/me",headers=bearer(session))):
        assert PENDING_PASSWORD not in response.text
        assert rows[0]["password_hash"] not in response.text
        assert "password_hash" not in response.text
    assert registry.read_bytes() == snapshot

def test_import_hashes_exact_pending_value_clears_column_and_revokes_old_session(client,registry):
    session = sign_in(client)
    assert session.status_code == 200,session.text
    original = stage_password(registry)
    changed,path = manage_users.import_passwords(registry)
    assert changed == 1
    assert path == registry.resolve()
    columns,rows = read_registry(registry)
    assert columns == COLUMNS
    assert all(row["password"] == "" for row in rows)
    assert rows[0]["password_hash"] != original[0]["password_hash"]
    assert auth.verify_password(PENDING_PASSWORD,rows[0]["password_hash"])
    assert not auth.verify_password(PENDING_PASSWORD.strip(),rows[0]["password_hash"])
    assert not auth.verify_password(OLD_PASSWORD,rows[0]["password_hash"])
    assert rows[1]["password_hash"] == original[1]["password_hash"]
    assert [(row["username"],row["display_name"],row["active"]) for row in rows] == [
        (row["username"],row["display_name"],row["active"]) for row in original]
    assert client.get("/auth/me",headers=bearer(session)).status_code == 401
    assert sign_in(client).status_code == 401
    accepted = sign_in(client,PENDING_PASSWORD)
    assert accepted.status_code == 200,accepted.text
    assert PENDING_PASSWORD not in accepted.text
    assert "password_hash" not in accepted.text

def test_import_with_blank_staging_is_a_byte_preserving_noop(registry):
    snapshot = registry.read_bytes()
    changed,path = manage_users.import_passwords(registry)
    assert changed == 0
    assert path == registry.resolve()
    assert registry.read_bytes() == snapshot

@pytest.mark.parametrize("corruption",["duplicate","bad-active","blank-hash","long-password"])
def test_invalid_row_prevents_any_partial_import(registry,corruption):
    rows = stage_password(registry)
    if corruption == "duplicate":
        duplicate = deepcopy(rows[0])
        duplicate["username"] = duplicate["username"].swapcase()
        rows.append(duplicate)
    elif corruption == "bad-active":
        rows[1]["active"] = "not-a-boolean"
    elif corruption == "blank-hash":
        rows[1]["password_hash"] = ""
    else:
        rows[1]["password"] = "x"*1025
    write_registry(registry,rows)
    snapshot = registry.read_bytes()
    with pytest.raises(ValueError):
        manage_users.import_passwords(registry)
    assert registry.read_bytes() == snapshot
    assert not registry.with_name(registry.name+".lock").exists()

@pytest.mark.parametrize("command",["add","update"])
def test_normal_admin_updates_refuse_to_discard_any_pending_password(registry,monkeypatch,command):
    stage_password(registry)
    snapshot = registry.read_bytes()
    def no_prompt(*args,**kwargs):
        raise AssertionError("Pending data must be detected before requesting another password")
    monkeypatch.setattr(manage_users.getpass,"getpass",no_prompt)
    with pytest.raises(ValueError):
        manage_users.update_user("New.User" if command=="add" else "Fernando",
            command=command,keep_password=command=="update",path=registry)
    assert registry.read_bytes() == snapshot

@pytest.mark.parametrize("command",["add","update"])
def test_normal_admin_cli_upgrades_legacy_format_without_rehashing_unmodified_users(registry,monkeypatch,command):
    _,rows = read_registry(registry)
    write_registry(registry,rows,LEGACY_COLUMNS)
    original_hashes = {row["username"]:row["password_hash"] for row in rows}
    if command == "add":
        values = iter(["Added fixture 2026!","Added fixture 2026!"])
        monkeypatch.setattr(manage_users.getpass,"getpass",lambda *args,**kwargs:next(values))
    username,path = manage_users.update_user("New.User" if command=="add" else "Fernando",
        command=command,display_name="New fixture display",keep_password=command=="update",path=registry)
    assert path == registry.resolve()
    columns,updated = read_registry(registry)
    assert columns == COLUMNS
    assert all(row["password"] == "" for row in updated)
    for row in updated:
        if row["username"] in original_hashes:
            assert row["password_hash"] == original_hashes[row["username"]]
    if command == "add":
        created = next(row for row in updated if row["username"]==username)
        assert auth.verify_password("Added fixture 2026!",created["password_hash"])
    else:
        assert next(row for row in updated if row["username"]=="Fernando")["display_name"] == "New fixture display"

def test_import_can_create_hash_for_a_new_staged_user(registry):
    _,rows = read_registry(registry)
    original_hashes = {row["username"]:row["password_hash"] for row in rows}
    rows.append({"username":"New.User","display_name":"New User","password":PENDING_PASSWORD,
                 "password_hash":"","active":"true"})
    write_registry(registry,rows)
    changed,_ = manage_users.import_passwords(registry)
    assert changed == 1
    users = auth.load_users(registry)
    assert auth.verify_password(PENDING_PASSWORD,users["new.user"]["password_hash"])
    assert all("password" not in row for row in users.values())
    _,updated = read_registry(registry)
    assert all(row["password"] == "" for row in updated)
    for row in updated:
        if row["username"] in original_hashes:
            assert row["password_hash"] == original_hashes[row["username"]]

def test_unknown_columns_still_fail_closed(client,registry):
    _,rows = read_registry(registry)
    write_registry(registry,rows,COLUMNS+["unexpected"])
    with pytest.raises(auth.AuthConfigurationError):
        auth.load_users(registry)
    response = sign_in(client)
    assert response.status_code == 503,response.text

def test_cli_import_command_applies_staging_without_echoing_password(registry,capsys):
    stage_password(registry)
    assert manage_users.main(["import-passwords","--file",str(registry)]) == 0
    captured = capsys.readouterr()
    assert PENDING_PASSWORD not in captured.out+captured.err
    _,rows = read_registry(registry)
    assert all(row["password"] == "" for row in rows)
    assert auth.verify_password(PENDING_PASSWORD,rows[0]["password_hash"])
