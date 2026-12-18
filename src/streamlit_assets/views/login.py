import streamlit as st

st.title("Login")

with st.form("login"):
    username = st.text_input("Username")
    password = st.text_input("Password", type="password")
    if st.form_submit_button("Log in"):
        # ponytail: test-only login, accepts any non-empty username; replace with users.login() once the users service exists
        if username:
            st.session_state.user = username
            st.rerun()  # main.py reruns, sees the user, and shows the home view
        else:
            st.error("Enter a username")
