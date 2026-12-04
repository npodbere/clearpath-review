"""FastAPI serves the built React app; unknown API paths must still be errors, not the app."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.main import mount_frontend


@pytest.fixture
def client(tmp_path):
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("<!doctype html><title>ClearPath Review</title>")
    (tmp_path / "favicon.svg").write_text("<svg/>")

    app = FastAPI()

    @app.get("/api/known")
    def known() -> dict:
        return {"ok": True}

    mount_frontend(app, tmp_path)
    return TestClient(app)


@pytest.mark.parametrize("path", ["/api", "/api/", "/api/does-not-exist", "/api/submissions/42/nope"])
def test_unknown_api_paths_return_404(client, path):
    response = client.get(path)
    assert response.status_code == 404
    assert "ClearPath Review" not in response.text


def test_known_api_path_still_works(client):
    assert client.get("/api/known").json() == {"ok": True}


@pytest.mark.parametrize("path", ["/", "/queue", "/submissions/42", "/apiary"])
def test_client_routes_fall_back_to_the_app(client, path):
    response = client.get(path)
    assert response.status_code == 200
    assert "ClearPath Review" in response.text


def test_real_files_are_served(client):
    assert client.get("/favicon.svg").text == "<svg/>"
