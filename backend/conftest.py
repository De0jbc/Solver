"""Authenticate business API tests against a private, synthetic CSV registry."""
import csv

import pytest
from fastapi.testclient import TestClient

@pytest.fixture(scope="session")
def synthetic_user_rows():
    from auth import hash_password
    accounts = {"Javier.Berlinches":"JavierDemo2026!","Fernando":"FernandoDemo2026!"}
    return [{"username":name,"display_name":name,
             "password_hash":hash_password(password),"active":"true"}
            for name,password in accounts.items()]

@pytest.fixture(scope="session")
def business_auth_registry(tmp_path_factory,synthetic_user_rows):
    import auth
    path = tmp_path_factory.mktemp("business-auth")/"users.csv"
    with path.open("w",encoding="utf-8",newline="") as stream:
        writer = csv.DictWriter(stream,fieldnames=auth.USER_COLUMNS)
        writer.writeheader()
        writer.writerows(synthetic_user_rows)
    # Keep real middleware and CSV password verification enabled. A private test
    # registry prevents changes to administrator credentials breaking the suite.
    with pytest.MonkeyPatch.context() as registry_patch:
        registry_patch.setattr(auth,"USERS_CSV",path)
        registry_patch.delenv("USERS_CSV_PATH",raising=False)
        yield path

@pytest.fixture(scope="session")
def business_access_token(business_auth_registry):
    from app import app
    with TestClient(app,client=("pytest-business",51000)) as auth_client:
        response = auth_client.post("/auth/login",json={
            "username":"Javier.Berlinches","password":"JavierDemo2026!"})
        assert response.status_code == 200,response.text
        token = response.json()["access_token"]
        assert auth_client.get("/auth/me",headers={"Authorization":"Bearer "+token}).status_code == 200
        yield token
        auth_client.post("/auth/logout",headers={"Authorization":"Bearer "+token})

@pytest.fixture(scope="module",autouse=True)
def authenticate_module_clients(request):
    # Module autouse runs before module-scoped solver/PPTX fixtures. Authentication
    # tests create their own isolated clients and deliberately exercise 401s.
    if request.module.__name__.rsplit(".",1)[-1] == "test_auth":
        yield
        return
    clients = [value for value in vars(request.module).values()
               if isinstance(value,TestClient)]
    if not clients:
        yield
        return
    token = request.getfixturevalue("business_access_token")
    previous = [(client,client.headers.get("Authorization")) for client in clients]
    for client,_ in previous:
        client.headers["Authorization"] = "Bearer "+token
    yield
    for client,header in previous:
        if header is None:
            client.headers.pop("Authorization",None)
        else:
            client.headers["Authorization"] = header

@pytest.fixture
def authenticated_client(business_access_token):
    from app import app
    with TestClient(app,headers={"Authorization":"Bearer "+business_access_token},
                    client=("pytest-authenticated",51001)) as client:
        yield client
