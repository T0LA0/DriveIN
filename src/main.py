from pathlib import Path

import streamlit as st

from services.db import connect
from services.parking import ParkingService
from services.sql_storage import SqlStorage
from storage import StorageUnavailable
from services.users import UserManager
from state import restore_login, state

STATIC = Path(__file__).parent / "streamlit_assets" / "static"


@st.cache_resource
def get_conn():
    return connect()


st.html(STATIC / "style.css")

try:
    storage = SqlStorage(get_conn())
    state.users = UserManager(storage)
    state.parking = ParkingService(storage, state.users)
    restore_login()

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
