from collections.abc import Callable

import streamlit as st

from services.models import AdminRequest, Section, User
from services.parking import MAX_SPOTS
from services.storage import StorageUnavailable
from state import attempt, state

parking = state.parking
users = state.users
me = state.user.id
PASSWORD_HELP = "At least 8 characters."


@st.dialog("New section")
def new_section() -> None:
    with st.form("new_section", border=False):
        name = st.text_input("Name", max_chars=30, placeholder="Ground Floor")
        prefix = st.text_input("Spot prefix", max_chars=5, placeholder="A-", help="A- gives A-1, A-2, A-3")
        count = st.number_input("Number of spots", min_value=1, max_value=MAX_SPOTS, value=20)
        if st.form_submit_button("Create", type="primary", width="stretch"):
            if attempt(lambda: parking.add_section(me, name, prefix, spots=count)):
                st.rerun()


@st.dialog("New user")
def new_user() -> None:
    with st.form("new_user", border=False):
        name = st.text_input("Name", max_chars=30)
        password = st.text_input("Password", type="password", help=PASSWORD_HELP)
        level = User.Level.ADMIN if st.checkbox("Admin") else User.Level.USER
        if st.form_submit_button("Create", type="primary", width="stretch"):
            if attempt(users.add_user, name, password, level, me):
                st.rerun()


@st.dialog("Delete user")
def delete_user(user: User) -> None:
    st.text(f"Delete {user.name} for good?")
    if st.button("Yes, delete it", type="primary", width="stretch") and attempt(users.delete_user, me, user.id):
        st.rerun()


@st.dialog("Edit section", position="right")
def edit_section(section: Section) -> None:
    spots = parking.list_spots(section.id)
    labels = {s.id: s.label for s in spots}
    with st.form(f"edit-{section.id}", border=False):
        name = st.text_input("Name", section.name, max_chars=30)
        prefix = st.text_input("Spot prefix", section.prefix, max_chars=5, help="Only used for spots you add later.")
        count = st.number_input("Add spots", min_value=0, max_value=MAX_SPOTS, value=0)
        remove = st.multiselect(
            "Remove spots",
            [s.id for s in spots if not s.occupied],
            format_func=lambda id: labels[id],
            help="Occupied spots can't be removed.",
        )
        if st.form_submit_button("Save", type="primary", width="stretch"):
            if (
                attempt(parking.edit_section, me, section.id, name, prefix)
                and all(attempt(parking.delete_spot, me, id) for id in remove)
                and (not count or attempt(parking.add_spots, me, section.id, count))
            ):
                st.rerun()
    if st.button("Deactivate" if section.active else "Activate", key=f"active-{section.id}", width="stretch"):
        if attempt(parking.set_section_active, me, section.id, not section.active):
            st.rerun()
    with st.popover("Delete", width="stretch"):
        st.write("This also deletes all its spots.")
        if st.button("Yes, delete it", type="primary", width="stretch") and attempt(parking.delete_section, me, section.id):
            st.rerun()


def user_menu(user: User) -> None:
    is_admin = user.lvl == User.Level.ADMIN
    if st.button("Make normal user" if is_admin else "Make admin", key=f"level-{user.id}", width="stretch"):
        if attempt(users.change_level, me, user.id, User.Level.USER if is_admin else User.Level.ADMIN):
            st.rerun()
    with st.form(f"reset-{user.id}", border=False, clear_on_submit=True):
        new = st.text_input("New password", type="password", help=PASSWORD_HELP)
        if st.form_submit_button("Reset password", width="stretch") and attempt(users.reset_password, me, user.id, new):
            st.success("Password reset.")
    if st.button("Deactivate" if user.active else "Activate", key=f"active-{user.id}", width="stretch"):
        if attempt(users.set_active, me, user.id, not user.active):
            st.rerun()
    if st.button("Delete", key=f"delete-{user.id}", type="primary", width="stretch"):
        delete_user(user)


def sections_tab() -> None:
    sections = parking.list_sections()
    with st.container(horizontal=True, vertical_alignment="center"):
        st.caption(f"{len(sections)} sections" if sections else "No sections yet. Create the first one.")
        if st.button("New section", icon=":material/add:"):
            new_section()
    for section in sections:
        spots = parking.list_spots(section.id)
        with st.container(border=True, horizontal=True, vertical_alignment="center"):
            with st.container(gap=None):
                st.text(section.name)
                st.caption(f"{len(spots)} spots · {sum(s.occupied for s in spots)} occupied")
            if not section.active:
                st.badge("Closed", color="gray")
            if st.button("Edit", key=f"edit-section-{section.id}"):
                edit_section(section)


def users_tab() -> None:
    everyone = users.list_users()
    requests: dict[str, AdminRequest] = {r.user_id: r for r in users.list_requests(me)}
    with st.container(horizontal=True, vertical_alignment="center"):
        st.caption(f"{len(everyone)} users")
        if st.button("New user", icon=":material/add:"):
            new_user()
    for user in sorted(everyone, key=lambda u: u.id not in requests):
        with st.container(border=True, horizontal=True, vertical_alignment="center"):
            with st.container(gap=None):
                st.text(f"{user.name} (you)" if user.id == me else user.name)
                st.caption(f"Last login {user.last_login:%Y-%m-%d %H:%M} UTC" if user.last_login else "Never logged in")
            if request := requests.get(user.id):
                st.caption("Wants to be an admin", width="content")
                if st.button("Approve", key=f"yes-{request.id}") and attempt(users.approve_request, me, request.id):
                    st.rerun()
                if st.button("Deny", key=f"no-{request.id}") and attempt(users.deny_request, me, request.id):
                    st.rerun()
            if not user.active:
                st.badge("Deactivated", color="gray")
            if user.lvl == User.Level.ADMIN:
                st.badge("Admin", color="primary")
            if user.id != me:
                with st.popover("Edit", key=f"menu-{user.id}"):
                    user_menu(user)


@st.fragment(run_every=3)
def live(tab: Callable[[], None]) -> None:
    """Reruns by itself, so changes made by other people show up here."""
    try:
        tab()
    except StorageUnavailable:
        st.error("The database is not answering. Trying again...", icon=":material/cloud_off:")


is_admin = state.user.lvl == User.Level.ADMIN

with st.container(horizontal_alignment="center"), st.container(width=800):
    with st.container(horizontal=True, vertical_alignment="center"):
        with st.container(gap=None):
            st.subheader("Settings", anchor=False)
            st.caption(f"Signed in as {state.user.name}")
        if is_admin:
            st.badge("Admin", icon=":material/shield_person:", color="primary")
        else:
            st.badge("User", icon=":material/person:", color="gray")
        with st.popover("Change password"), st.form("my_password", border=False, clear_on_submit=True):
            old = st.text_input("Current password", type="password")
            new = st.text_input("New password", type="password", help=PASSWORD_HELP)
            if st.form_submit_button("Change", width="stretch") and attempt(users.change_password, me, old, new):
                state.token = users.start_session(me)  # changing it ended every session, this one too
                st.success("Password changed.")

    if is_admin:
        left, right = st.tabs(["Sections", "Users"])
        with left:
            live(sections_tab)
        with right:
            live(users_tab)
    else:
        with st.container(border=True, horizontal=True, vertical_alignment="center"):
            with st.container(gap=None):
                st.text("Sections and users are managed by admins")
                st.caption("Need to change them? Ask for admin access.")
            ask = st.button("Ask to become an admin")
        if ask and attempt(users.request_admin, me):
            st.success("Request sent. An admin has to approve it.")
