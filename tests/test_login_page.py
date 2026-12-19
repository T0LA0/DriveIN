"""Clicks through the real login page. Widgets are in page order: login name/password, then sign up name/password/repeat."""
import sys
from pathlib import Path

import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

from models import User
from storage import StorageUnavailable

MAIN = str(Path(__file__).parents[1] / "src" / "main.py")


def use_fake_storage(monkeypatch, tables):
    """main.py always opens the real database, so swap it here: these tests must never reach it."""
    import fake_storage
    from services import db, sql_storage

    def fake(conn):
        storage = fake_storage.FakeStorage()
        storage.tables = tables
        return storage

    monkeypatch.setattr(db, "connect", lambda: None)
    monkeypatch.setattr(sql_storage, "SqlStorage", fake)


@pytest.fixture
def tables():
    return {}


@pytest.fixture
def app(monkeypatch, tables):
    monkeypatch.setenv("DATABASE_URL", "")  # if the swap ever fails, there is still no real address to connect to
    use_fake_storage(monkeypatch, tables)
    monkeypatch.setattr(type(st.context), "cookies", {})  # AppTest fakes every cookie
    st.cache_resource.clear()
    return AppTest.from_file(MAIN).run()


def submit(app, button, first_input, *values):
    for i, value in enumerate(values):
        app.text_input[first_input + i].set_value(value)
    app.button[button].click().run()
    assert not app.exception


def click(app, label):
    next(b for b in app.button if b.label == label).click().run()
    assert not app.exception


def login(app, *values):
    submit(app, 0, 0, *values)


def sign_up(app, *values):
    submit(app, 1, 2, *values)


def test_sign_up_log_out_log_in(app):
    sign_up(app, "Bob", "password1", "password1")
    assert app.caption[0].value == "Welcome, Bob"
    assert app.session_state["user"].last_login is not None
    click(app, "Log out")
    assert "user" not in app.session_state
    login(app, "bob", "password1")
    assert app.caption[0].value == "Welcome, Bob"


def test_wrong_login_stays_out(app):
    login(app, "Nobody", "password1")
    assert app.error[0].value == "Wrong name or password."
    assert "user" not in app.session_state


@pytest.mark.parametrize("values", [
    ("Bob", "password1", "password2"),
    ("Bob", "short", "short"),
    ("", "password1", "password1"),
])
def test_bad_sign_up_stays_out(app, values):
    sign_up(app, *values)
    assert len(app.error) == 1
    assert "user" not in app.session_state


def test_works_after_code_reload(app, monkeypatch, tables):
    """Saving a file makes Streamlit import our modules again, so every class is a new one. Accounts must survive."""
    sign_up(app, "Bob", "password1", "password1")
    click(app, "Log out")
    for name in list(sys.modules):
        if name.startswith(("models", "storage", "services", "streamlit_assets", "fake_storage")):
            monkeypatch.delitem(sys.modules, name)
    use_fake_storage(monkeypatch, tables)
    app.run()
    sign_up(app, "Eve", "short", "short")
    assert app.error[0].value == "Password must be at least 8 characters."
    sign_up(app, "Bob", "password1", "password1")
    assert app.error[0].value == "The name 'Bob' is taken."
    login(app, "Bob", "password1")
    assert app.caption[0].value == "Welcome, Bob"


def test_refresh_keeps_login_until_log_out(app, monkeypatch):
    sign_up(app, "Bob", "password1", "password1")
    monkeypatch.setattr(type(st.context), "cookies", {"token": app.session_state["token"]})  # the browser now holds the cookie
    refreshed = AppTest.from_file(MAIN).run()
    assert refreshed.caption[0].value == "Welcome, Bob"
    click(refreshed, "Log out")
    assert "user" not in refreshed.session_state
    assert "user" not in AppTest.from_file(MAIN).run().session_state


def test_only_first_sign_up_becomes_admin(app):
    levels = []
    for name in ("Boss", "Bob"):
        sign_up(app, name, "password1", "password1")
        levels.append(app.session_state["user"].lvl)
        click(app, "Log out")
    assert levels == [User.Level.ADMIN, User.Level.USER]


def first_admin(app):
    sign_up(app, "Boss", "password1", "password1")
    return app.session_state["user"].id, app.session_state["parking"], app.session_state["users"]


def test_dashboard_marks_spots(app):
    me, parking, _ = first_admin(app)
    section = parking.add_section(me, "Ground", "A-", spots=2)
    app.run()
    click(app, "Mark as occupied")
    assert [s.occupied for s in parking.list_spots(section.id)] == [True, False]


def test_dashboard_stays_on_the_chosen_section(app):
    me, parking, _ = first_admin(app)
    parking.add_section(me, "Ground", "A-", spots=1)
    roof = parking.add_section(me, "Roof", "R-", spots=1)
    app.run()
    app.selectbox[0].select(roof.id).run()
    click(app, "Mark as occupied")
    assert app.selectbox[0].value == roof.id
    assert parking.list_spots(roof.id)[0].occupied


def test_settings_tabs_are_for_admins(app):
    _, _, users = first_admin(app)
    click(app, "Settings")
    assert [t.label for t in app.tabs] == ["Sections", "Users"]
    click(app, "Log out")
    sign_up(app, "Bob", "password1", "password1")
    click(app, "Settings")
    assert not app.tabs
    click(app, "Ask to become an admin")
    assert len(users.list_requests(next(u.id for u in users.list_users() if u.name == "Boss"))) == 1


def test_deactivated_user_is_thrown_out(app):
    sign_up(app, "Bob", "password1", "password1")
    app.session_state["users"].storage.update(User, app.session_state["user"].id, {"active": False})
    app.run()
    assert "user" not in app.session_state


def test_password_change_elsewhere_logs_this_tab_out(app):
    sign_up(app, "Bob", "password1", "password1")
    app.session_state["users"].change_password(app.session_state["user"].id, "password1", "password2")
    app.run()
    assert "user" not in app.session_state


def test_changing_my_own_password_keeps_me_logged_in(app):
    sign_up(app, "Bob", "password1", "password1")
    click(app, "Settings")
    app.text_input[0].set_value("password1")
    app.text_input[1].set_value("password2")
    click(app, "Change")
    app.run()
    assert app.session_state["user"].name == "Bob"


def test_dead_database_shows_a_message_not_a_crash(app, monkeypatch):
    def dead(*args, **kwargs):
        raise StorageUnavailable

    for method in ("find", "get"):
        monkeypatch.setattr(sys.modules["fake_storage"].FakeStorage, method, dead)
    app.run()
    assert not app.exception
    assert "not answering" in app.error[0].value


def test_dashboard_says_when_a_click_is_not_saved(app, monkeypatch):
    me, parking, _ = first_admin(app)
    spot = parking.list_spots(parking.add_section(me, "Ground", "A-", spots=1).id)[0]
    app.run()
    parking.occupy(me, spot.id)  # someone else was faster
    click(app, "Mark as occupied")
    assert "already" in app.toast[0].value

    def dead(*args, **kwargs):
        raise StorageUnavailable

    monkeypatch.setattr(sys.modules["fake_storage"].FakeStorage, "update", dead)
    click(app, "Mark as free")
    assert "not answering" in app.toast[0].value


def test_only_admins_see_other_users(app):
    me, parking, _ = first_admin(app)
    parking.occupy(me, parking.list_spots(parking.add_section(me, "Ground", "A-", spots=1).id)[0].id)

    def everything_shown():
        return " ".join(str(e.value) for e in [*app.text, *app.caption, *app.markdown, *app.subheader])

    app.run()
    assert "By Boss" in everything_shown()
    click(app, "Log out")
    sign_up(app, "Bob", "password1", "password1")
    assert "Occupied for" in everything_shown()
    assert "Boss" not in everything_shown()
    click(app, "Settings")
    assert not app.tabs
    assert "Boss" not in everything_shown()
