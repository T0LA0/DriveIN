from typing import NamedTuple

from services.storage import StorageInterface
from services.models import Spot, Section, utcnow
from services.users import NotAdmin, UserManager, UserNotFound
from pydantic import ValidationError

MAX_SPOTS = 200


class ParkingError(Exception):
    """Base for every error below. The UI can catch this one and show str(error)."""


class InvalidSection(ParkingError): ...
class SectionExists(ParkingError): ...
class SectionNotFound(ParkingError): ...
class SectionInactive(ParkingError): ...
class SpotLabelTaken(ParkingError): ...
class SpotNotFound(ParkingError): ...
class SpotInactive(ParkingError): ...
class SpotOccupied(ParkingError): ...
class SpotFree(ParkingError): ...


class Counts(NamedTuple):
    """Spot numbers for the whole lot. Closed (inactive) spots are not counted anywhere."""
    total: int     
    free: int  
    occupied: int 


class ParkingService:
    def __init__(self, storage: StorageInterface, users: UserManager) -> None:
        self.storage = storage
        self.users = users

    def check_admin(self, actor_id: str) -> None:
        if not self.users.is_admin(actor_id):
            raise NotAdmin("Only an active admin can do this.")

    def check_user(self, user_id: str) -> None:
        user = self.users.get_user(user_id)
        if user is None or not user.active:
            raise UserNotFound("Your account is not active.")
        

    def list_spots(self, section_id: str) -> list[Spot]:
        spots = self.storage.find(Spot, section_id=section_id)
        return sorted(spots, key=lambda s: (len(s.label), s.label))  # A2 before A10
    
    def list_sections(self, active_only: bool = False) -> list[Section]:
        sections = self.storage.find(Section, active=True) if active_only else self.storage.find(Section)
        return sorted(sections, key=lambda s: s.name.casefold())
    
    
    def get_section(self, section_id: str) -> Section | None:
        return self.storage.get(Section, section_id)

    def add_spot(self, actor_id: str, section_id: str) -> Spot:
        self.check_admin(actor_id)
        section = self.storage.get(Section, section_id)
        if section is None:
            raise SectionNotFound("This section no longer exists.")
        taken = {spot.label for spot in self.list_spots(section_id)}
        number = len(taken) + 1
        while f"{section.prefix}{number}" in taken:
            number += 1
        spot = Spot(section_id=section_id, label=f"{section.prefix}{number}", active=section.active)
        if not self.storage.add(spot):
            raise SpotLabelTaken(f"{spot.label} already exists, try again.")
        return spot
    
    def add_section(self, actor_id: str, name: str, prefix: str, active: bool = True, spots: int = 0) -> Section:
        self.check_admin(actor_id)
        if not 0 <= spots <= MAX_SPOTS:
            raise InvalidSection(f"A section can start with 0 to {MAX_SPOTS} spots.")
        try:
            sec = Section(name=name.strip(), prefix=prefix.strip(), active=active)
        except ValidationError as e:
            raise InvalidSection("Name must be 1 to 30 characters.") from e
        with self.storage.transaction():  # the section and all its spots, or nothing
            if not self.storage.add(sec):
                raise SectionExists(f"A section named '{sec.name}' already exists.")
            for number in range(1, spots + 1):
                self.storage.add(Spot(section_id=sec.id, label=f"{sec.prefix}{number}", active=active))
        return sec
    
    def edit_section(self, actor_id: str, section_id: str, name: str, prefix: str, spots: int) -> None:
        """Spots that already exist keep their labels; a new prefix is for spots added later.
        A lower spot count removes the last spots, and is refused if a car is parked in one of them."""
        self.check_admin(actor_id)
        if not 0 <= spots <= MAX_SPOTS:
            raise InvalidSection(f"A section can have 0 to {MAX_SPOTS} spots.")
        try:
            new = Section(name=name.strip(), prefix=prefix.strip())
        except ValidationError as e:
            raise InvalidSection("Name must be 1 to 30 characters.") from e
        with self.storage.transaction():
            if any(s.id != section_id for s in self.storage.find(Section, name=new.name)):
                raise SectionExists(f"A section named '{new.name}' already exists.")
            if not self.storage.update(Section, section_id, {"name": new.name, "prefix": new.prefix}):
                raise SectionNotFound("This section no longer exists.")
            current = self.list_spots(section_id)
            for _ in range(spots - len(current)):
                self.add_spot(actor_id, section_id)
            parked = [s.label for s in current[spots:] if not self.storage.delete(Spot, id=s.id, occupied_since=None)]
            if parked:
                raise SpotOccupied(f"Can't go down to {spots} spots, a car is parked in {', '.join(parked)}.")

    def occupy(self, actor_id: str, spot_id: str) -> None:
        self.check_user(actor_id)
        spot = self.storage.get(Spot, spot_id)
        if spot is None:
            raise SpotNotFound("This spot no longer exists.")
        if not spot.active:
            raise SpotInactive("This spot is closed.")
        car = {"occupied_since": utcnow(), "occupied_by": actor_id}
        # only_if re-checks both at save time: someone may have marked or closed it a moment ago
        if not self.storage.update(Spot, spot_id, car, only_if={"occupied_since": None, "active": True}):
            now = self.storage.get(Spot, spot_id)
            if now is not None and not now.active:
                raise SpotInactive("This spot is closed.")
            raise SpotOccupied("This spot was already marked occupied.")

    def free(self, actor_id: str, spot_id: str) -> None:
        self.check_user(actor_id)
        spot = self.storage.get(Spot, spot_id)
        if spot is None:
            raise SpotNotFound("This spot no longer exists.")
        if not spot.occupied:
            raise SpotFree("This spot is already free.")
        self.storage.update(Spot, spot_id, {"occupied_since": None, "occupied_by": None})

    def set_spot_active(self, actor_id: str, spot_id: str, active: bool) -> None:
        self.check_user(actor_id)
        spot = self.storage.get(Spot, spot_id)
        if spot is None:
            raise SpotNotFound("This spot no longer exists.")
        if active:
            section = self.storage.get(Section, spot.section_id)
            if section is None or not section.active:
                raise SectionInactive("This section is closed.")
            self.storage.update(Spot, spot_id, {"active": True})
        elif not self.storage.update(Spot, spot_id, {"active": False}, only_if={"occupied_since": None}):
            raise SpotOccupied("A car is parked here.")

    def set_section_active(self, actor_id: str, section_id: str, active: bool) -> None:
        self.check_admin(actor_id)
        with self.storage.transaction():
            if not self.storage.update(Section, section_id, {"active": active}):
                raise SectionNotFound("This section no longer exists.")
            for spot in self.list_spots(section_id):
            
                only_if = None if active else {"occupied_since": None}
                if not self.storage.update(Spot, spot.id, {"active": active}, only_if=only_if):
                    raise SpotOccupied(f"A car is parked in {spot.label}.")

    def delete_spot(self, actor_id: str, spot_id: str) -> None:
        self.check_admin(actor_id)
        if self.storage.delete(Spot, id=spot_id, occupied_since=None) == 0:
            if self.storage.get(Spot, spot_id) is None:
                raise SpotNotFound("This spot no longer exists.")
            raise SpotOccupied("A car is parked here.")

    def delete_section(self, actor_id: str, section_id: str) -> None:
        self.check_admin(actor_id)
        with self.storage.transaction():
            self.storage.delete(Spot, section_id=section_id, occupied_since=None)
            left = self.storage.find(Spot, section_id=section_id)
            if left:
                raise SpotOccupied(f"A car is parked in {left[0].label}.")
            if self.storage.delete(Section, id=section_id) == 0:
                raise SectionNotFound("This section no longer exists.")

    def find_free_spot(self) -> Spot | None:
        for section in self.list_sections(active_only=True):
            for spot in self.list_spots(section.id):
                if spot.active and not spot.occupied:
                    return spot
        return None

    def counts(self) -> Counts:
        spots = self.storage.find(Spot, active=True)
        occupied = sum(spot.occupied for spot in spots)
        return Counts(total=len(spots), free=len(spots) - occupied, occupied=occupied)
