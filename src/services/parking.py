from typing import NamedTuple

from services.storage import StorageInterface
from services.models import Spot, Section, utcnow
from services.users import NotAdmin, UserManager
from pydantic import ValidationError

class ParkingError(Exception): ...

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


class ParkingSerivce:
    def __init__(self, storage: StorageInterface, users: UserManager) -> None:
        self.storage = storage
        self.users = users

    def check_admin(self, actor_id: str) -> None:
        if not self.users.is_admin(actor_id):
            raise NotAdmin(actor_id)
        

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
            raise SectionNotFound(section_id)
        taken = {spot.label for spot in self.list_spots(section_id)}
        number = len(taken) + 1
        while f"{section.prefix}{number}" in taken:
            number += 1
        spot = Spot(section_id=section_id, label=f"{section.prefix}{number}", active=section.active)
        if not self.storage.add(spot):
            raise SpotLabelTaken(spot.label)
        return spot
    
    def add_section(self, actor_id: str, name: str, prefix: str, active: bool = True) -> Section:
        self.check_admin(actor_id)
        try:        
            sec = Section(name=name, prefix=prefix, active=active)
        except ValidationError as e:
            raise InvalidSection(str(e)) from e
        if not self.storage.add(sec):
            raise SectionExists(name)
        return sec
    
    def occupy(self, spot_id: str) -> None:
        spot = self.storage.get(Spot, spot_id)
        if spot is None:
            raise SpotNotFound(spot_id)
        if not spot.active:
            raise SpotInactive(spot_id)
        if not self.storage.update(Spot, spot_id, {"occupied_since": utcnow()}, only_if={"occupied_since": None}):
            raise SpotOccupied(spot_id)

    def free(self, spot_id: str) -> None:
        spot = self.storage.get(Spot, spot_id)
        if spot is None:
            raise SpotNotFound(spot_id)
        if not spot.occupied:
            raise SpotFree(spot_id)
        self.storage.update(Spot, spot_id, {"occupied_since": None})

    def set_spot_active(self, actor_id: str, spot_id: str, active: bool) -> None:
        self.check_admin(actor_id)
        spot = self.storage.get(Spot, spot_id)
        if spot is None:
            raise SpotNotFound(spot_id)
        if active:
            section = self.storage.get(Section, spot.section_id)
            if section is None or not section.active:
                raise SectionInactive(spot.section_id)
            self.storage.update(Spot, spot_id, {"active": True})
        elif not self.storage.update(Spot, spot_id, {"active": False}, only_if={"occupied_since": None}):
            raise SpotOccupied(spot_id)

    def set_section_active(self, actor_id: str, section_id: str, active: bool) -> None:
        self.check_admin(actor_id)
        with self.storage.transaction():
            if not self.storage.update(Section, section_id, {"active": active}):
                raise SectionNotFound(section_id)
            for spot in self.list_spots(section_id):
                # ponytail: reactivating turns on every spot, even ones closed one by one for repair
                only_if = None if active else {"occupied_since": None}
                if not self.storage.update(Spot, spot.id, {"active": active}, only_if=only_if):
                    raise SpotOccupied(spot.id)  # rolls back the whole section

    def delete_spot(self, actor_id: str, spot_id: str) -> None:
        self.check_admin(actor_id)
        if self.storage.delete(Spot, id=spot_id, occupied_since=None) == 0:
            raise SpotNotFound(spot_id) if self.storage.get(Spot, spot_id) is None else SpotOccupied(spot_id)

    def delete_section(self, actor_id: str, section_id: str) -> None:
        self.check_admin(actor_id)
        with self.storage.transaction():
            self.storage.delete(Spot, section_id=section_id, occupied_since=None)
            left = self.storage.find(Spot, section_id=section_id)
            if left:
                raise SpotOccupied(left[0].id)  # rolls back the deleted spots
            if self.storage.delete(Section, id=section_id) == 0:
                raise SectionNotFound(section_id)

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
