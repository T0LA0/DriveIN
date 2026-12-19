from datetime import timedelta

import pytest

from services.models import AdminRequest, Credential, Session, User, utcnow
from services.users import (
    AlreadyAdmin, InvalidName, LastAdmin, NameTaken, NotAdmin, RequestClosed, RequestPending,
    SelfDeactivation, SelfDelete, UserManager, UserNotFound, WeakPassword, WrongPassword,
)

ADMIN, USER = User.Level.ADMIN, User.Level.USER


@pytest.fixture
def m(storage):
    return UserManager(storage)


@pytest.fixture
def admin(m):
    return m.add_user("Admin", "password1", ADMIN)


@pytest.fixture
def bob(m, admin):
    return m.add_user("Bob", "password2")


def test_first_admin_is_free_then_locked(m):
    assert m.add_user("First", "password1").lvl == USER
    assert m.add_user("Boss", "password1", ADMIN).lvl == ADMIN
    with pytest.raises(NotAdmin):
        m.add_user("Second", "password1", ADMIN)


def test_register_makes_plain_user(m, bob):
    assert bob.lvl == USER
    assert m.add_user("  Spaced  ", "password3").name == "Spaced"


def test_only_admin_creates_admins_after_setup(m, admin, bob):
    with pytest.raises(NotAdmin):
        m.add_user("Eve", "password3", ADMIN)
    with pytest.raises(NotAdmin):
        m.add_user("Eve", "password3", ADMIN, actor_id=bob.id)
    assert m.add_user("Carl", "password3", ADMIN, actor_id=admin.id).lvl == ADMIN


@pytest.mark.parametrize(
    "name, password, error",
    [
        ("Eve", "short", WeakPassword),
        ("   ", "password3", InvalidName),
        ("x" * 31, "password3", InvalidName),
        ("BOB", "password3", NameTaken),
    ],
)
def test_register_errors(m, bob, name, password, error):
    with pytest.raises(error):
        m.add_user(name, password)


def test_failed_register_saves_nothing(m, storage, bob):
    before = len(storage.find(Credential))
    with pytest.raises(NameTaken):
        m.add_user("bob", "password9")
    assert len(storage.find(Credential)) == before


def test_failed_delete_rolls_back(m, storage, admin, bob):
    r = m.request_admin(bob.id)
    storage.delete(User, id=bob.id)
    with pytest.raises(UserNotFound):
        m.delete_user(admin.id, bob.id)
    assert storage.get(AdminRequest, r.id) is not None


def test_hash_never_in_user(storage, bob):
    assert "password2" not in str(bob.model_dump())
    assert storage.get(Credential, bob.id).hashed_pass != "password2"
    assert "hashed_pass" not in User.model_fields


def test_login(m, bob):
    assert m.login("bob", "password2").id == bob.id
    assert m.login("bob", "wrong-pass") is None
    assert m.login("nobody", "password2") is None


def test_login_sets_last_login(m, bob):
    assert bob.last_login is None
    assert m.login("bob", "wrong-pass") is None
    assert m.get_user(bob.id).last_login is None
    user = m.login("bob", "password2")
    assert user.last_login is not None
    assert m.get_user(bob.id).last_login == user.last_login


def test_deactivated_user_cannot_login(m, admin, bob):
    m.set_active(admin.id, bob.id, False)
    assert m.login("bob", "password2") is None


def test_change_password(m, bob):
    with pytest.raises(WrongPassword):
        m.change_password(bob.id, "wrong-pass", "newpass99")
    with pytest.raises(WeakPassword):
        m.change_password(bob.id, "password2", "short")
    m.change_password(bob.id, "password2", "newpass99")
    assert m.login("bob", "newpass99")


def test_reset_password(m, admin, bob):
    with pytest.raises(NotAdmin):
        m.reset_password(bob.id, admin.id, "hacked123")
    with pytest.raises(UserNotFound):
        m.reset_password(admin.id, "deadbeef", "newpass99")
    m.reset_password(admin.id, bob.id, "newpass99")
    assert m.login("bob", "newpass99")


def test_set_active_rules(m, admin, bob):
    with pytest.raises(NotAdmin):
        m.set_active(bob.id, admin.id, False)
    with pytest.raises(SelfDeactivation):
        m.set_active(admin.id, admin.id, False)
    with pytest.raises(UserNotFound):
        m.set_active(admin.id, "deadbeef", True)
    m.set_active(admin.id, bob.id, False)
    assert not m.get_user(bob.id).active


def test_delete_user(m, storage, admin, bob):
    r = m.request_admin(bob.id)
    with pytest.raises(NotAdmin):
        m.delete_user(bob.id, admin.id)
    with pytest.raises(SelfDelete):
        m.delete_user(admin.id, admin.id)
    m.delete_user(admin.id, bob.id)
    assert m.get_user(bob.id) is None
    assert m.login("bob", "password2") is None
    assert storage.get(AdminRequest, r.id) is None
    assert storage.get(Credential, bob.id) is None
    with pytest.raises(UserNotFound):
        m.delete_user(admin.id, bob.id)
    assert m.add_user("Bob", "password9").name == "Bob"


def test_last_admin_is_protected(m, admin, bob):
    with pytest.raises(LastAdmin):
        m.change_level(admin.id, admin.id, USER)
    m.change_level(admin.id, bob.id, ADMIN)
    m.change_level(admin.id, admin.id, USER)
    with pytest.raises(LastAdmin):
        m.change_level(bob.id, bob.id, USER)


def test_change_level_rules(m, admin, bob):
    with pytest.raises(NotAdmin):
        m.change_level(bob.id, bob.id, ADMIN)
    with pytest.raises(UserNotFound):
        m.change_level(admin.id, "deadbeef", ADMIN)


def test_request_and_approve(m, admin, bob):
    r = m.request_admin(bob.id)
    with pytest.raises(RequestPending):
        m.request_admin(bob.id)
    with pytest.raises(NotAdmin):
        m.approve_request(bob.id, r.id)
    m.approve_request(admin.id, r.id)
    assert m.is_admin(bob.id)
    with pytest.raises(RequestClosed):
        m.deny_request(admin.id, r.id)


def test_deny(m, admin, bob):
    r = m.request_admin(bob.id)
    m.deny_request(admin.id, r.id)
    assert not m.is_admin(bob.id)
    assert m.list_requests(admin.id) == []
    assert len(m.list_requests(admin.id, only_pending=False)) == 1


def test_request_rules(m, admin, bob):
    with pytest.raises(AlreadyAdmin):
        m.request_admin(admin.id)
    with pytest.raises(NotAdmin):
        m.list_requests(bob.id)
    with pytest.raises(RequestClosed):
        m.approve_request(admin.id, "deadbeef")


def test_cannot_approve_deactivated_user(m, admin, bob):
    r = m.request_admin(bob.id)
    m.set_active(admin.id, bob.id, False)
    with pytest.raises(UserNotFound):
        m.approve_request(admin.id, r.id)
    assert not m.is_admin(bob.id)


def test_session_finds_its_user_until_ended(m, bob, storage):
    token = m.start_session(bob.id)
    assert m.check_session(token) == bob
    assert m.check_session("made-up") is None
    assert token not in str(storage.find(Session))
    m.end_session(token)
    assert m.check_session(token) is None


def test_session_expires(m, bob, storage):
    token = m.start_session(bob.id)
    storage.update(Session, storage.find(Session)[0].id, {"expires_at": utcnow() - timedelta(seconds=1)})
    assert m.check_session(token) is None


@pytest.mark.parametrize("action", [
    lambda m, admin, bob: m.set_active(admin.id, bob.id, False),
    lambda m, admin, bob: m.delete_user(admin.id, bob.id),
    lambda m, admin, bob: m.change_password(bob.id, "password2", "new-password"),
    lambda m, admin, bob: m.reset_password(admin.id, bob.id, "new-password"),
])
def test_session_dies_with_account_or_password(m, admin, bob, action):
    token = m.start_session(bob.id)
    action(m, admin, bob)
    assert m.check_session(token) is None
