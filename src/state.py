from collections.abc import Callable
from typing import cast

import streamlit as st

from models import User
from services.parking import ParkingError, ParkingService
from storage import StorageUnavailable
from services.users import SESSION_LENGTH, UserError, UserManager


class State:
    """What st.session_state holds, so the editor knows the types. Check `user` and `token` exist before using them."""
    users: UserManager
    parking: ParkingService
    user: User
    token: str


state = cast(State, st.session_state)


def attempt(action: Callable[..., object], *args: object, show: Callable[[str], object] = st.error) -> bool:
    """Run a service action. If it is refused, show why and return False."""
    try:
        with st.spinner("Saving..."):
            action(*args)
    except StorageUnavailable:
        show("The database is not answering. Your change may not be saved, check it before trying again.")
        return False
    except (ParkingError, UserError) as e:
        show(str(e))
        return False
    return True


def restore_login() -> None:
    """Log the user in from their token, or out if it is no longer valid. Runs on every page load."""
    token = st.session_state.get("token") or st.context.cookies.get("token")
    if not token or not (user := state.users.check_session(token)):
        st.session_state.pop("user", None)
        st.session_state.pop("token", None)
        return
    state.user, state.token = user, token
    max_age = int(SESSION_LENGTH.total_seconds())
    st.html(
        f"<script>document.cookie = 'token={token}; path=/; max-age={max_age}; samesite=strict'</script>",
        unsafe_allow_javascript=True,
    )
