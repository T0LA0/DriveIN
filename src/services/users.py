"""User accounts: register, login, admin actions and admin requests."""
import hashlib
import hmac

from pydantic import ValidationError

from services.models import AdminRequest, User, utcnow
from services.storage import StorageInterface, Table

MIN_PASSWORD = 8


class UserError(Exception):
    """Base for every error below. The UI can catch this one and show str(error)."""


class WeakPassword(UserError): ...
class WrongPassword(UserError): ...
class NameTaken(UserError): ...
class UserNotFound(UserError): ...
class NotAdmin(UserError): ...
class SelfDeactivation(UserError): ...
class SelfDelete(UserError): ...
class LastAdmin(UserError): ...
class InvalidName(UserError): ...
class AlreadyAdmin(UserError): ...
class RequestPending(UserError): ...
class RequestClosed(UserError): ...


def hash_password(password: str) -> str:
    return hashlib.sha256(password.encode()).hexdigest()


def verify_password(password: str, stored: str) -> bool:
    return hmac.compare_digest(hash_password(password), stored)


def check_password_rules(password: str) -> None:
    if len(password) < MIN_PASSWORD:
        raise WeakPassword(f"Password must be at least {MIN_PASSWORD} characters.")


PENDING = AdminRequest.Status.PENDING


class UserManager:
    """Every rule break raises a UserError subclass; its message is safe to show the user."""

    def __init__(self, storage: StorageInterface):
        self.storage = storage


    def add_user(
        self, name: str, password: str, lvl: User.Level = User.Level.USER, actor_id: str | None = None
    ) -> User:
        # the first admin is free; after that only an admin can create admins
        first_admin = self._count_admins() == 0
        if lvl == User.Level.ADMIN and not first_admin and not (actor_id and self.is_admin(actor_id)):
            raise NotAdmin("Only an admin can create admins.")
        name = name.strip()
        check_password_rules(password)
        try:
            user = User(name=name, lvl=lvl)
        except ValidationError as e:
            raise InvalidName("Name must be 1 to 30 characters.") from e
        if not self.storage.add(Table.USERS, user.model_dump() | {"hashed_pass": hash_password(password)}):
            raise NameTaken(f"The name '{name}' is taken.")
        return user

    def login(self, name: str, password: str) -> User | None:
        rows = self.storage.find(Table.USERS, name=name.strip())
        if not rows or not verify_password(password, rows[0]["hashed_pass"]):
            return None
        user = User.model_validate(rows[0])  # the hash column is dropped here
        if not user.active:
            return None
        now = utcnow()
        self.storage.update(Table.USERS, user.id, {"last_login": now})
        return user.model_copy(update={"last_login": now})

    def get_user(self, user_id: str) -> User | None:
        row = self.storage.get(Table.USERS, user_id)
        return User.model_validate(row) if row else None

    def list_users(self) -> list[User]:
        return sorted((User.model_validate(r) for r in self.storage.find(Table.USERS)), key=lambda u: u.name.casefold())

    def is_admin(self, user_id: str) -> bool:
        user = self.get_user(user_id)
        return user is not None and user.active and user.lvl == User.Level.ADMIN

    def change_password(self, user_id: str, old: str, new: str) -> None:
        row = self.storage.get(Table.USERS, user_id)
        if row is None or not verify_password(old, row["hashed_pass"]):
            raise WrongPassword("Current password is wrong.")
        check_password_rules(new)
        self.storage.update(Table.USERS, user_id, {"hashed_pass": hash_password(new)})

    def set_active(self, actor_id: str, user_id: str, active: bool) -> None:
        if not self.is_admin(actor_id):
            raise NotAdmin("Only an active admin can do this.")
        if not active:
            if user_id == actor_id:
                raise SelfDeactivation("You can't deactivate yourself.")
            if self.is_admin(user_id) and self._count_admins() == 1:
                raise LastAdmin("This is the last active admin.")
        if not self.storage.update(Table.USERS, user_id, {"active": active}):
            raise UserNotFound("No such user.")

    def delete_user(self, actor_id: str, user_id: str) -> None:
        if not self.is_admin(actor_id):
            raise NotAdmin("Only an active admin can do this.")
        if user_id == actor_id:
            raise SelfDelete("You can't delete yourself.")
        with self.storage.transaction():
            self.storage.delete(Table.ADMIN_REQUESTS, user_id=user_id)
            if self.storage.delete(Table.USERS, id=user_id) == 0:
                raise UserNotFound("No such user.")

    def change_level(self, actor_id: str, user_id: str, lvl: User.Level) -> None:
        if not self.is_admin(actor_id):
            raise NotAdmin("Only an active admin can do this.")
        if lvl != User.Level.ADMIN and self.is_admin(user_id) and self._count_admins() == 1:
            raise LastAdmin("This is the last active admin.")
        if not self.storage.update(Table.USERS, user_id, {"lvl": lvl}):
            raise UserNotFound("No such user.")

    def reset_password(self, actor_id: str, user_id: str, new: str) -> None:
        if not self.is_admin(actor_id):
            raise NotAdmin("Only an active admin can do this.")
        
        check_password_rules(new)
        if not self.storage.update(Table.USERS, user_id, {"hashed_pass": hash_password(new)}):
            raise UserNotFound("No such user.")

    def request_admin(self, user_id: str) -> AdminRequest:
        user = self.get_user(user_id)
        if user is None or not user.active:
            raise UserNotFound("No such user.")
        if user.lvl == User.Level.ADMIN:
            raise AlreadyAdmin("You are already an admin.")
        if self.storage.find(Table.ADMIN_REQUESTS, user_id=user_id, status=PENDING):
            raise RequestPending("You already have a pending request.")
        request = AdminRequest(user_id=user_id)
        if not self.storage.add(Table.ADMIN_REQUESTS, request.model_dump()):
            raise RequestPending("Could not save the request, try again.")
        return request

    def list_requests(self, actor_id: str, only_pending: bool = True) -> list[AdminRequest]:
        if not self.is_admin(actor_id):
            raise NotAdmin("Only an active admin can do this.")
        rows = self.storage.find(Table.ADMIN_REQUESTS, status=PENDING) if only_pending else self.storage.find(Table.ADMIN_REQUESTS)
        return sorted((AdminRequest.model_validate(r) for r in rows), key=lambda r: r.created_at)

    def approve_request(self, actor_id: str, request_id: str) -> None:
        if not self.is_admin(actor_id):
            raise NotAdmin("Only an active admin can do this.")
        row = self.storage.get(Table.ADMIN_REQUESTS, request_id)
        if row is None:
            raise RequestClosed("This request no longer exists or was already decided.")
        request = AdminRequest.model_validate(row)
        requester = self.get_user(request.user_id)
        if requester is None or not requester.active:
            raise UserNotFound("The user who asked is deactivated or gone; deny the request instead.")
        decision = {"status": AdminRequest.Status.APPROVED, "decided_by": actor_id, "decided_at": utcnow()}
        with self.storage.transaction():  # close the request and promote together
            if not self.storage.update(Table.ADMIN_REQUESTS, request_id, decision, only_if={"status": PENDING}):
                raise RequestClosed("This request no longer exists or was already decided.")
            self.storage.update(Table.USERS, request.user_id, {"lvl": User.Level.ADMIN})

    def deny_request(self, actor_id: str, request_id: str) -> None:
        if not self.is_admin(actor_id):
            raise NotAdmin("Only an active admin can do this.")
        decision = {"status": AdminRequest.Status.DENIED, "decided_by": actor_id, "decided_at": utcnow()}
        if not self.storage.update(Table.ADMIN_REQUESTS, request_id, decision, only_if={"status": PENDING}):
            raise RequestClosed("This request no longer exists or was already decided.")

    def _count_admins(self) -> int:
        return len(self.storage.find(Table.USERS, active=True, lvl=User.Level.ADMIN))
