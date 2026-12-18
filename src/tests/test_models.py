"""Tests for the rules inside the models (models.py)."""

import pytest
from pydantic import ValidationError

from services.models import AdminRequest, Credential, Section, Spot, User, id_gen
from services.users import hash_password


# --- ids and shared types ---
def test_ids_are_8_hex_and_unique():
    ids = {User(name="a").id for _ in range(100)}
    assert len(ids) == 100
    assert all(len(i) == 8 and all(c in "0123456789abcdef" for c in i) for i in ids)


@pytest.mark.parametrize("bad_id", ["", "abc", "ABCDEF12", "a1b2c3d4e5", "zzzzzzzz"])
def test_bad_id_rejected(bad_id):
    with pytest.raises(ValidationError):
        User(name="a", id=bad_id)


@pytest.mark.parametrize("bad_name", ["", "x" * 31])
def test_bad_name_rejected(bad_name):
    with pytest.raises(ValidationError):
        User(name=bad_name)
    with pytest.raises(ValidationError):
        Section(name=bad_name, prefix="A")


def test_times_are_utc_aware():
    assert User(name="a").created_at.tzinfo is not None


# --- frozen ---
def test_models_are_read_only():
    user = User(name="a")
    with pytest.raises(ValidationError):
        user.active = False  # type: ignore[misc]


# --- User ---
def test_user_defaults():
    user = User(name="a")
    assert (user.lvl, user.active, user.last_login) == (User.Level.USER, True, None)


def test_level_from_text_and_bad_level():
    assert User(name="a", lvl="admin").lvl is User.Level.ADMIN  # type: ignore[arg-type]
    with pytest.raises(ValidationError):
        User(name="a", lvl="boss")  # type: ignore[arg-type]


def test_user_never_holds_a_password():
    assert "hashed_pass" not in User.model_fields


def test_credential_hides_hash_when_printed():
    hashed = hash_password("password1")
    assert hashed not in repr(Credential(id=id_gen(), hashed_pass=hashed))


def test_hash_is_64_hex_characters():
    assert len(hash_password("password1")) == 64  # SHA-256 = 256 bits = 64 hex
    for bad in ["", "abc", "A" * 64, "g" * 64, "a" * 63, "a" * 65]:
        with pytest.raises(ValidationError):
            Credential(id=id_gen(), hashed_pass=bad)


# --- AdminRequest ---
def test_request_defaults():
    r = AdminRequest(user_id=id_gen())
    assert (r.status, r.decided_by, r.decided_at) == (AdminRequest.Status.PENDING, None, None)


# --- Spot ---
def test_spot_occupied_follows_occupied_since():
    spot = Spot(section_id=id_gen(), label="A1")
    assert not spot.occupied
    assert spot.model_copy(update={"occupied_since": User(name="a").created_at}).occupied
