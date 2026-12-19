from pathlib import Path

import streamlit as st

from services.models import User
from services.users import UserError
from state import state

LOGO = Path(__file__).parents[3] / "assets" / "logo.png"

users = state.users

st.html("""<style>
:root { --glow: 0.3 }
.st-key-brand [data-testid=stElementToolbar] { display: none }
.st-key-brand h1 {
    background: linear-gradient(90deg, #ff9a52, #f4505a 55%, #ee4a8c);
    background-clip: text;
    color: transparent;
    font-size: 4rem;
    letter-spacing: -0.035em;
}
</style>""")

st.space(48)
with st.container(horizontal_alignment="center"), st.container(width=480):
    with st.container(key="brand", horizontal=True, horizontal_alignment="center", vertical_alignment="center"):
        st.image(LOGO, width=72, alt="DriveIN logo")
        st.title("DriveIN", anchor=False, width="content")
    login_tab, signup_tab = st.tabs(["Login", "Sign up"])

with login_tab, st.form("login"):
    name = st.text_input("Name")
    password = st.text_input("Password", type="password")
    if st.form_submit_button("Log in", type="primary", width="stretch"):
        user = users.login(name, password)
        if user is None:
            st.error("Wrong name or password.")
        else:
            state.user = user
            state.token = users.start_session(user.id)
            st.rerun() 

with signup_tab, st.form("signup"):
    name = st.text_input("Name", max_chars=30)
    password = st.text_input("Password", type="password", help="At least 8 characters.")
    repeat = st.text_input("Repeat password", type="password")
    level = User.Level.USER if users.has_admin() else User.Level.ADMIN
    if st.form_submit_button("Sign up", type="primary", width="stretch"):
        if password != repeat:
            st.error("The passwords don't match.")
        else:
            try:
                user = users.add_user(name, password, level)
            except UserError as e:
                st.error(str(e))
            else:
                state.user = user
                state.token = users.start_session(user.id)
                st.rerun()
