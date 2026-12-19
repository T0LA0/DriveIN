from collections.abc import Callable
from typing import cast

import streamlit as st

from services.models import User
from services.parking import ParkingError, ParkingService
from services.storage import StorageUnavailable
from services.users import UserError, UserManager


class State:
    """What st.session_state holds, so the editor knows the types. Check `user` and `token` exist before using them."""
    users: UserManager
    parking: ParkingService
    user: User
    token: str


state = cast(State, st.session_state)


def attempt(action: Callable[..., object], *args: object) -> bool:
    """Run a service action. If it is refused, show why and return False."""
    try:
        with st.spinner("Saving..."):
            action(*args)
    except StorageUnavailable:
        st.error("The database is not answering. Nothing was saved, try again.")
        return False
    except (ParkingError, UserError) as e:
        st.error(str(e))
        return False
    return True
