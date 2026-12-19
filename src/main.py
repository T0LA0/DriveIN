import os
from pathlib import Path

import streamlit as st
from dotenv import load_dotenv

from services.parking import ParkingService
from services.sql_storage import SqlStorage
from storage import StorageUnavailable
from services.users import SESSION_LENGTH, UserManager
from state import state
from tests.conftest import FakeStorage

STATIC = Path(__file__).parent / "streamlit_assets" / "static"

load_dotenv()


@st.cache_resource
def get_tables() -> dict:
    return {}


@st.cache_resource
def get_conn():
    from services.db import connect

    return connect()


if os.getenv("DATABASE_URL") and not os.getenv("USE_FAKE_STORAGE"):
    storage = SqlStorage(get_conn())
else:
    storage = FakeStorage()
    storage.tables = get_tables()

state.users = UserManager(storage)
state.parking = ParkingService(storage, state.users)

st.html(STATIC / "style.css")

try:
    token = st.session_state.get("token") or st.context.cookies.get("token")
    if "user" not in st.session_state and token:
        user = state.users.check_session(token)
        if user:
            state.user = user
            state.token = token

    if "token" in st.session_state:
        max_age = int(SESSION_LENGTH.total_seconds())
        st.html(
            f"<script>document.cookie = 'token={state.token}; path=/; max-age={max_age}; samesite=strict'</script>",
            unsafe_allow_javascript=True,
        )

    if "user" in st.session_state:
        fresh = state.users.get_user(state.user.id)
        if fresh and fresh.active:
            state.user = fresh
        else:
            del state.user, state.token

    login = st.Page("streamlit_assets/views/login.py", title="Login")
    home = st.Page("streamlit_assets/views/home.py", title="Dashboard", default=True)
    settings = st.Page("streamlit_assets/views/settings.py", title="Settings")

    if "user" in st.session_state:
        st.set_page_config(layout="wide")
        page = st.navigation([home, settings], position="hidden")
        with st.container(key="corner", horizontal=True):
            other = home if page == settings else settings
            if st.button(other.title, icon=":material/dashboard:" if other == home else ":material/settings:"):
                st.switch_page(other)
            if st.button("Log out"):
                state.users.end_session(state.token)
                del state.user, state.token
                st.rerun()
    else:
        page = st.navigation([login], position="hidden")

    if page != home:
        st.session_state.pop("board_loaded", None)
    st.html(STATIC / "github.html")
    page.run()
except StorageUnavailable:
    st.error("The database is not answering right now.", icon=":material/cloud_off:")
    if st.button("Try again"):
        st.rerun()
