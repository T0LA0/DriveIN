import pytest

from services.models import Section, Spot, User
from services.parking import (
    MAX_SPOTS, Counts, InvalidSection, ParkingService, SectionExists, SectionInactive, SectionNotFound,
    SpotFree, SpotInactive, SpotLabelTaken, SpotNotFound, SpotOccupied,
)
from services.users import NotAdmin, UserManager, UserNotFound

MISSING = "deadbeef"  # a valid-looking id that does not exist


@pytest.fixture
def users(storage):
    return UserManager(storage)


@pytest.fixture
def admin(users):
    return users.add_user("Admin", "password1", User.Level.ADMIN).id


@pytest.fixture
def bob(users, admin):
    return users.add_user("Bob", "password2").id


@pytest.fixture
def p(storage, users):
    return ParkingService(storage, users)


@pytest.fixture
def sec(p, admin):
    return p.add_section(admin, "Ground", "A-")


@pytest.fixture
def spot(p, admin, sec):
    return p.add_spot(admin, sec.id)


@pytest.mark.parametrize("action", [
    lambda p, actor, sec, spot: p.add_section(actor, "Roof", "R"),
    lambda p, actor, sec, spot: p.add_spot(actor, sec.id),
    lambda p, actor, sec, spot: p.edit_section(actor, sec.id, "X", "X", 1),
    lambda p, actor, sec, spot: p.set_section_active(actor, sec.id, False),
    lambda p, actor, sec, spot: p.delete_spot(actor, spot.id),
    lambda p, actor, sec, spot: p.delete_section(actor, sec.id),
])
def test_admin_actions_refuse_non_admin(p, bob, sec, spot, action):
    with pytest.raises(NotAdmin):
        action(p, bob, sec, spot)


def test_add_section(p, admin, sec):
    assert p.get_section(sec.id) == sec
    assert p.get_section(MISSING) is None


def test_add_section_strips_spaces(p, admin, sec):
    with pytest.raises(SectionExists):
        p.add_section(admin, "  Ground  ", "B")
    assert p.add_section(admin, " Roof ", " R- ").prefix == "R-"


def test_add_section_errors(p, admin, sec):
    with pytest.raises(SectionExists):
        p.add_section(admin, "ground", "B")
    with pytest.raises(InvalidSection):
        p.add_section(admin, "", "B")


def test_list_sections_sorted_and_active_only(p, admin, sec):
    roof = p.add_section(admin, "roof", "R")
    p.add_section(admin, "Basement", "B")
    p.set_section_active(admin, roof.id, False)
    assert [s.name for s in p.list_sections()] == ["Basement", "Ground", "roof"]
    assert [s.name for s in p.list_sections(active_only=True)] == ["Basement", "Ground"]


def test_labels_count_up_and_sort_naturally(p, admin, sec):
    for _ in range(10):
        p.add_spot(admin, sec.id)
    assert [s.label for s in p.list_spots(sec.id)] == [f"A-{n}" for n in range(1, 11)]


def test_label_after_delete_skips_taken(p, admin, sec):
    a1, a2, _ = (p.add_spot(admin, sec.id) for _ in range(3))
    p.delete_spot(admin, a2.id)
    assert p.add_spot(admin, sec.id).label == "A-4"


def test_add_spot_errors(p, admin, storage, sec, spot, monkeypatch):
    with pytest.raises(SectionNotFound):
        p.add_spot(admin, MISSING)
    monkeypatch.setattr(storage, "add", lambda item: False)  # someone took the label at the same moment
    with pytest.raises(SpotLabelTaken):
        p.add_spot(admin, sec.id)


def test_spot_in_inactive_section_starts_inactive(p, admin, sec):
    p.set_section_active(admin, sec.id, False)
    assert not p.add_spot(admin, sec.id).active


def test_occupy_and_free(p, admin, bob, storage, spot):
    p.occupy(bob, spot.id)
    assert storage.get(Spot, spot.id).occupied
    with pytest.raises(SpotOccupied):
        p.occupy(admin, spot.id)
    p.free(bob, spot.id)
    assert not storage.get(Spot, spot.id).occupied
    with pytest.raises(SpotFree):
        p.free(bob, spot.id)


def test_occupy_free_errors(p, bob, admin, spot):
    with pytest.raises(SpotNotFound):
        p.occupy(bob, MISSING)
    with pytest.raises(SpotNotFound):
        p.free(bob, MISSING)
    p.set_spot_active(admin, spot.id, False)
    with pytest.raises(SpotInactive):
        p.occupy(bob, spot.id)


def test_occupy_records_driver(p, bob, storage, spot):
    p.occupy(bob, spot.id)
    assert storage.get(Spot, spot.id).occupied_by == bob
    p.free(bob, spot.id)
    assert storage.get(Spot, spot.id).occupied_by is None


def test_occupy_needs_active_user(p, admin, users, bob, spot):
    with pytest.raises(UserNotFound):
        p.occupy(MISSING, spot.id)
    users.set_active(admin, bob, False)
    with pytest.raises(UserNotFound):
        p.occupy(bob, spot.id)


def test_occupy_refuses_spot_closed_a_moment_ago(p, admin, bob, storage, spot, monkeypatch):
    p.set_spot_active(admin, spot.id, False)
    real_get = storage.get
    stale = iter([spot])  # occupy's first read still sees the spot open
    monkeypatch.setattr(storage, "get", lambda model, id: next(stale, None) or real_get(model, id) if model is Spot else real_get(model, id))
    with pytest.raises(SpotInactive):
        p.occupy(bob, spot.id)
    assert not real_get(Spot, spot.id).occupied


def test_set_spot_active(p, admin, storage, sec, spot):
    p.set_spot_active(admin, spot.id, False)
    assert not storage.get(Spot, spot.id).active
    p.set_spot_active(admin, spot.id, True)
    assert storage.get(Spot, spot.id).active
    with pytest.raises(SpotNotFound):
        p.set_spot_active(admin, MISSING, False)


def test_cannot_close_occupied_spot(p, bob, admin, storage, spot):
    p.occupy(bob, spot.id)
    with pytest.raises(SpotOccupied):
        p.set_spot_active(admin, spot.id, False)
    assert storage.get(Spot, spot.id).active


def test_cannot_open_spot_in_closed_section(p, admin, sec, spot):
    p.set_section_active(admin, sec.id, False)
    with pytest.raises(SectionInactive):
        p.set_spot_active(admin, spot.id, True)


def test_section_active_cascades_to_spots(p, admin, storage, sec, spot):
    p.add_spot(admin, sec.id)
    p.set_section_active(admin, sec.id, False)
    assert not storage.get(Section, sec.id).active
    assert not any(s.active for s in p.list_spots(sec.id))
    p.set_section_active(admin, sec.id, True)
    assert all(s.active for s in p.list_spots(sec.id))
    with pytest.raises(SectionNotFound):
        p.set_section_active(admin, MISSING, False)


def test_cannot_close_section_with_car_and_nothing_changes(p, bob, admin, storage, sec, spot):
    p.add_spot(admin, sec.id)
    p.occupy(bob, p.add_spot(admin, sec.id).id)  # car in the last spot, so earlier spots were already closed
    with pytest.raises(SpotOccupied):
        p.set_section_active(admin, sec.id, False)
    assert storage.get(Section, sec.id).active
    assert all(s.active for s in p.list_spots(sec.id))


def test_delete_spot(p, bob, admin, storage, spot):
    p.occupy(bob, spot.id)
    with pytest.raises(SpotOccupied):
        p.delete_spot(admin, spot.id)
    p.free(bob, spot.id)
    p.delete_spot(admin, spot.id)
    assert storage.get(Spot, spot.id) is None
    with pytest.raises(SpotNotFound):
        p.delete_spot(admin, spot.id)


def test_delete_section(p, bob, admin, storage, sec, spot):
    other = p.add_spot(admin, sec.id)
    p.occupy(bob, other.id)
    with pytest.raises(SpotOccupied):
        p.delete_section(admin, sec.id)
    assert len(p.list_spots(sec.id)) == 2
    p.free(bob, other.id)
    p.delete_section(admin, sec.id)
    assert p.get_section(sec.id) is None
    assert storage.find(Spot, section_id=sec.id) == []
    with pytest.raises(SectionNotFound):
        p.delete_section(admin, sec.id)


def test_find_free_spot(p, bob, admin, sec, spot):
    roof = p.add_section(admin, "Roof", "R")
    roof_spot = p.add_spot(admin, roof.id)
    assert p.find_free_spot() == spot
    p.occupy(bob, spot.id)
    assert p.find_free_spot() == roof_spot
    p.set_section_active(admin, roof.id, False)
    assert p.find_free_spot() is None


def test_counts(p, bob, admin, sec, spot):
    closed = p.add_spot(admin, sec.id)
    p.add_spot(admin, sec.id)
    p.set_spot_active(admin, closed.id, False)
    p.occupy(bob, spot.id)
    assert p.counts() == Counts(total=2, free=1, occupied=1)


def test_add_section_with_spots(p, admin, storage):
    section = p.add_section(admin, "Roof", "R", spots=12)
    assert [s.label for s in p.list_spots(section.id)] == [f"R{n}" for n in range(1, 13)]
    with pytest.raises(SectionExists):
        p.add_section(admin, "Roof", "X", spots=5)
    assert len(storage.find(Spot)) == 12
    for wrong in (-1, MAX_SPOTS + 1):
        with pytest.raises(InvalidSection):
            p.add_section(admin, "Huge", "H", spots=wrong)


def test_staff_can_mark_any_spot(p, users, admin, bob, sec, spot):
    eve = users.add_user("Eve", "password3").id
    other = p.add_spot(admin, sec.id)
    p.occupy(bob, spot.id)
    p.occupy(bob, other.id)
    p.free(eve, spot.id)
    p.set_spot_active(eve, spot.id, False)
    assert [(s.occupied, s.active) for s in p.list_spots(sec.id)] == [(False, False), (True, True)]


@pytest.mark.parametrize("action", [
    lambda p, actor, spot: p.occupy(actor, spot.id),
    lambda p, actor, spot: p.free(actor, spot.id),
    lambda p, actor, spot: p.set_spot_active(actor, spot.id, False),
])
def test_deactivated_staff_can_do_nothing(p, users, admin, bob, spot, action):
    users.set_active(admin, bob, False)
    with pytest.raises(UserNotFound):
        action(p, bob, spot)


def test_edit_spot_count(p, admin, sec, spot):
    def labels():
        return [s.label for s in p.list_spots(sec.id)]

    p.edit_section(admin, sec.id, "Ground", "A-", 4)
    assert labels() == ["A-1", "A-2", "A-3", "A-4"]
    p.occupy(admin, p.list_spots(sec.id)[2].id)
    with pytest.raises(SpotOccupied, match="A-3"):
        p.edit_section(admin, sec.id, "Renamed", "A-", 1)
    assert labels() == ["A-1", "A-2", "A-3", "A-4"]
    assert p.get_section(sec.id).name != "Renamed"
    p.edit_section(admin, sec.id, "Ground", "A-", 3)
    assert labels() == ["A-1", "A-2", "A-3"]
    for wrong in (-1, MAX_SPOTS + 1):
        with pytest.raises(InvalidSection):
            p.edit_section(admin, sec.id, "Ground", "A-", wrong)


def test_edit_section(p, admin, sec, spot):
    p.add_section(admin, "Roof", "R")
    p.edit_section(admin, sec.id, "Basement", "B", 1)
    p.edit_section(admin, sec.id, "basement", "B", 1)  # its own name is not a duplicate
    assert p.get_section(sec.id).name == "basement"
    p.add_spot(admin, sec.id)
    assert {s.label for s in p.list_spots(sec.id)} == {"A-1", "B2"}
    with pytest.raises(SectionExists):
        p.edit_section(admin, sec.id, "roof", "B", 1)
    with pytest.raises(InvalidSection):
        p.edit_section(admin, sec.id, " ", "B", 1)
    with pytest.raises(SectionNotFound):
        p.edit_section(admin, MISSING, "New", "N", 1)
