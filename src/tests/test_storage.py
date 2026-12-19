"""Contract tests: every StorageInterface implementation must pass these.

They run against the `storage` fixture in conftest.py. To test your real storage,
add it to that fixture's params; every test here then runs once per implementation.
"""

from datetime import timedelta

import pytest

from services.models import AdminRequest, Credential, Section, Spot, User, id_gen, utcnow


def test_add_then_get_returns_the_same_model(storage):
    user = User(name="Bob")
    assert storage.add(user)
    got = storage.get(User, user.id)
    assert isinstance(got, User)
    assert got == user


def test_get_missing_is_none(storage):
    assert storage.get(User, "deadbeef") is None


def test_add_duplicate_id_is_refused(storage):
    user = User(name="Bob")
    storage.add(user)
    assert not storage.add(User(name="Other", id=user.id))


def test_unique_name_is_case_insensitive(storage):
    assert storage.add(User(name="Bob"))
    assert not storage.add(User(name="BOB"))
    assert storage.add(Section(name="A", prefix="A"))
    assert not storage.add(Section(name="a", prefix="A"))


def test_spot_label_unique_per_section(storage):
    a, b = Section(name="A", prefix="A"), Section(name="B", prefix="B")
    storage.add(a)
    storage.add(b)
    assert storage.add(Spot(section_id=a.id, label="A1"))
    assert not storage.add(Spot(section_id=a.id, label="A1"))
    assert storage.add(Spot(section_id=b.id, label="A1"))


def test_times_come_back_utc_aware(storage):
    user = User(name="Bob")
    storage.add(user)
    assert storage.get(User, user.id).created_at.tzinfo is not None


def test_find(storage):
    storage.add(User(name="Ann", lvl=User.Level.ADMIN))
    storage.add(User(name="Bob"))
    storage.add(User(name="Cat", active=False))
    assert len(storage.find(User)) == 3
    assert [u.name for u in storage.find(User, lvl=User.Level.ADMIN)] == ["Ann"]
    assert [u.name for u in storage.find(User, name="bob")] == ["Bob"]
    assert [u.name for u in storage.find(User, active=False)] == ["Cat"]
    assert storage.find(User, name="nobody") == []


def test_find_none_means_is_null(storage):
    section = Section(name="A", prefix="A")
    storage.add(section)
    storage.add(Spot(section_id=section.id, label="A1"))
    storage.add(Spot(section_id=section.id, label="A2", occupied_since=utcnow()))
    assert [s.label for s in storage.find(Spot, occupied_since=None)] == ["A1"]


def test_models_go_to_separate_tables(storage):
    user = User(name="Bob")
    storage.add(user)
    storage.add(Credential(id=user.id, hashed_pass="a" * 64))
    assert len(storage.find(User)) == 1 and len(storage.find(Credential)) == 1


def test_update(storage):
    user = User(name="Bob")
    storage.add(user)
    now = utcnow()
    assert storage.update(User, user.id, {"active": False, "last_login": now})
    got = storage.get(User, user.id)
    assert got.active is False
    assert abs(got.last_login - now) < timedelta(seconds=1)


def test_update_missing_is_false(storage):
    assert not storage.update(User, "deadbeef", {"active": False})


def test_update_only_if(storage):
    r = AdminRequest(user_id="a1b2c3d4")
    storage.add(r)
    approved = {"status": AdminRequest.Status.APPROVED}
    assert storage.update(AdminRequest, r.id, approved, only_if={"status": AdminRequest.Status.PENDING})
    denied = {"status": AdminRequest.Status.DENIED}
    assert not storage.update(AdminRequest, r.id, denied, only_if={"status": AdminRequest.Status.PENDING})
    assert storage.get(AdminRequest, r.id).status == AdminRequest.Status.APPROVED


def test_update_only_if_none_means_is_null(storage):
    section = Section(name="A", prefix="A")
    storage.add(section)
    spot = Spot(section_id=section.id, label="A1")
    storage.add(spot)
    assert storage.update(Spot, spot.id, {"occupied_since": utcnow()}, only_if={"occupied_since": None})
    assert not storage.update(Spot, spot.id, {"occupied_since": utcnow()}, only_if={"occupied_since": None})


def test_delete_returns_count(storage):
    storage.add(User(name="Ann", active=False))
    storage.add(User(name="Bob", active=False))
    keep = User(name="Cat")
    storage.add(keep)
    assert storage.delete(User, active=False) == 2
    assert storage.delete(User, active=False) == 0
    assert [u.id for u in storage.find(User)] == [keep.id]


def test_transaction_commits(storage):
    with storage.transaction():
        storage.add(User(name="Ann"))
        storage.add(User(name="Bob"))
    assert len(storage.find(User)) == 2


def test_transaction_rolls_back_on_error(storage):
    kept = User(name="Kept")
    storage.add(kept)
    with pytest.raises(RuntimeError):
        with storage.transaction():
            storage.add(User(name="Ann"))
            storage.update(User, kept.id, {"active": False})
            storage.delete(User, name="Kept")
            raise RuntimeError("boom")
    assert [u.name for u in storage.find(User)] == ["Kept"]
    assert storage.get(User, kept.id).active is True


@pytest.mark.parametrize("call", [
    lambda st, spot: st.update(Spot, spot.id, {"occupid_since": None}),
    lambda st, spot: st.update(Spot, spot.id, {"active": False}, only_if={"occupid_since": None}),
    lambda st, spot: st.find(Spot, occupid_since=None),
    lambda st, spot: st.delete(Spot, occupid_since=None),
])
def test_unknown_field_raises(storage, call):
    spot = Spot(section_id=id_gen(), label="A1")
    storage.add(spot)
    with pytest.raises(ValueError, match="occupid_since"):
        call(storage, spot)
    assert storage.get(Spot, spot.id) == spot
