"""Runs the whole app with a fake model, database and Gemini client."""

from io import BytesIO
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
import streamlit as st
from google.genai.errors import ClientError
from PIL import Image
from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).parent.parent / "app.py")


class FakeModel:
    names = {0: "Can", 1: "Broken glass"}

    def __call__(self, image, verbose):
        result = SimpleNamespace(boxes=SimpleNamespace(cls=[0, 0, 1]), plot=lambda: np.zeros((8, 8, 3), np.uint8))
        return [result]


class FakeDatabase:
    def __init__(self):
        self.rows = []
        self.signed_in = False
        self.auth = SimpleNamespace(sign_in_with_password=self.sign_in, sign_out=lambda: None)

    def sign_in(self, credentials):
        if credentials["password"] != "right":
            raise ValueError("Invalid login credentials")
        self.signed_in = True
        return SimpleNamespace(user=SimpleNamespace(id="user-1", email=credentials["email"]))

    def table(self, _name):
        assert self.signed_in, "the database client lost the login"
        return self

    def insert(self, row):
        self.rows.append({**row, "created_at": f"2026-01-0{len(self.rows) + 1}T10:00:00+00:00"})
        return self

    def select(self, *_):
        return self

    eq = order = select

    def execute(self):
        return SimpleNamespace(data=list(self.rows))


@pytest.fixture
def clients(monkeypatch):
    st.cache_resource.clear()
    monkeypatch.setattr("ultralytics.YOLO", lambda _path: FakeModel())
    created = []
    monkeypatch.setattr("supabase.create_client", lambda *_: created.append(FakeDatabase()) or created[-1])
    return created


def start(**secrets):
    app = AppTest.from_file(APP, default_timeout=30)
    for name, value in secrets.items():
        app.secrets[name] = value
    return app.run()


def photo():
    data = BytesIO()
    Image.new("RGB", (8, 8)).save(data, "PNG")
    return ("waste.png", data.getvalue(), "image/png")


def button(app, label):
    return next(b for b in app.button if b.label == label)


def scan(app, file=None):
    app.file_uploader[0].set_value([file or photo()]).run()
    return button(app, "Scan").click().run()


def text(app):
    return " ".join(e.value for kind in (app.markdown, app.caption, app.error, app.warning, app.info) for e in kind)


def test_works_without_any_secrets(clients):
    app = scan(start())
    assert not app.exception
    assert app.metric[0].value == "300"
    assert "Can × 2" in text(app)
    assert "Rinse lightly" in text(app)
    assert any("DANGER" in e.value for e in app.error)
    assert clients == []


def test_unreadable_file_is_skipped(clients):
    app = scan(start(), ("broken.png", b"nope", "image/png"))
    assert not app.exception
    assert "broken.png could not be read" in text(app)


def test_signed_in_scan_is_saved_once_and_stays_on_screen(clients):
    app = start(SUPABASE_URL="https://example.test", SUPABASE_KEY="key")
    app.text_input[0].set_value("a@example.test")
    app.text_input[1].set_value("wrong")
    button(app, "Sign in").click().run()
    assert "Invalid login credentials" in text(app)
    app.text_input[1].set_value("right")
    button(app, "Sign in").click().run()
    app = scan(app).run()
    assert not app.exception
    assert len(clients) == 1
    assert [row["rri_score"] for row in clients[0].rows] == [300]
    assert {m.label: m.value for m in app.metric} == {"Points for this scan": "300", "Total points": "300", "Saved scans": "1"}
    button(app, "Sign out").click().run()
    assert not app.exception and len(app.metric) == 0


def test_gemini_answer_and_failure(clients, monkeypatch):
    replies = [SimpleNamespace(text="Use a refillable bottle."), ClientError(400, {"error": {"message": "bad key"}})]

    def generate_content(**_):
        reply = replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply

    models = SimpleNamespace(generate_content=generate_content)
    monkeypatch.setattr("google.genai.Client", lambda **_: SimpleNamespace(models=models))
    app = scan(start(GEMINI_API_KEY="key"))
    app.text_area[0].set_value("Any ideas?")
    button(app, "Ask").click().run()
    assert "Use a refillable bottle." in text(app)
    button(app, "Ask").click().run()
    assert "Gemini did not answer (error 400)" in text(app)
    assert not app.exception
