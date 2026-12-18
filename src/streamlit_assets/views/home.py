import streamlit as st

st.title(f"Welcome, {st.session_state.user}")
st.write("You can only see this page after logging in.")

if st.button("Log out"):
    del st.session_state.user
    st.rerun()  # main.py reruns, no user, back to the login view
