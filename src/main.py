import os

import streamlit as st
from dotenv import load_dotenv

from services.parking import ParkingService
from services.storage import SqlStorage, StorageUnavailable
from services.users import SESSION_LENGTH, UserManager
from state import state
from streamlit_assets.github_link import show_github_link
from tests.conftest import FakeStorage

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

st.html("""<style>
.stApp { background: radial-gradient(circle at 50% 15%, rgb(244 80 90 / var(--glow, 0.12)), transparent 60%), #1b1b1f }
.stAppHeader { background: transparent }
button[kind^="primary"]:hover { background: #ff6a72; border-color: #ff6a72 }
@keyframes appear { from { opacity: 0; scale: 0.96; translate: 0 -6px } }
@keyframes fade { from { opacity: 0 } }
[data-testid="stPopoverBody"] { animation: appear 0.16s ease-out }
[role="tabpanel"], [class*="st-key-spot-"] { animation: fade 0.2s ease-out }
.stButton button, .stPopover button, .stFormSubmitButton button { transition: scale 0.1s ease-out, background-color 0.15s, border-color 0.15s, transform 0.12s, filter 0.12s }
.stButton button:active, .stPopover button:active, .stFormSubmitButton button:active { scale: 0.95 }
@media (prefers-reduced-motion: reduce) { * { animation: none !important; transition: none !important } }
</style>""")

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
        st.html("<style>.st-key-corner { position: fixed; top: 0.9rem; right: 1.25rem; width: auto; z-index: 999999 }</style>")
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
    show_github_link()
    page.run()
except StorageUnavailable:
    st.error("The database is not answering right now.", icon=":material/cloud_off:")
    if st.button("Try again"):
        st.rerun()
