from collections.abc import Callable
from functools import partial

import streamlit as st

from services.models import Section, Spot, User, utcnow
from services.storage import StorageUnavailable
from state import attempt, state

parking = state.parking
me = state.user.id
close = partial(parking.set_spot_active, active=False)
reopen = partial(parking.set_spot_active, active=True)


def status(spot: Spot) -> str:
    if spot.occupied:
        return "Occupied"
    return "Free" if spot.active else "Closed"


def save(action: Callable[[str, str], None], spot: Spot) -> None:
    """Runs on click. The dashboard does the saving before it loads anything, so a slow database is asked less."""
    st.session_state.pending = partial(action, me, spot.id)


def spot_menu(spot: Spot, names: dict[str, str]) -> None:
    if spot.occupied_since:
        minutes = int((utcnow() - spot.occupied_since).total_seconds() // 60)
        st.caption(f"Occupied for {minutes // 60}h {minutes % 60}m")
        if spot.occupied_by in names:
            st.text(f"By {names[spot.occupied_by]}")
        st.button("Mark as free", key=f"free-{spot.id}", width="stretch", on_click=save, args=(parking.free, spot))
    elif spot.active:
        st.button("Mark as occupied", key=f"occupy-{spot.id}", width="stretch", on_click=save, args=(parking.occupy, spot))
        st.button("Deactivate", key=f"close-{spot.id}", type="primary", width="stretch", on_click=save, args=(close, spot))
    else:
        st.button("Activate", key=f"open-{spot.id}", width="stretch", on_click=save, args=(reopen, spot))


LOT = """<style>
.st-key-lot { max-height: max(18rem, 100dvh - 18.5rem); overflow-y: auto }
.st-key-lot [data-testid="stGridCell"] { padding: 1.25rem 0; border-bottom: 2px dashed #5a5a64 }
[class*="st-key-spot-"] { padding: 0 0.4rem; border: solid #5a5a64; border-width: 0 1px }
[class*="st-key-spot-"] button { height: 6rem }
[class*="st-key-spot-"] button > div > div[aria-hidden="true"] { display: none }
[class*="st-key-spot-Closed"] button { opacity: 0.5 }
[class*="st-key-spot-"] button:is(:hover, [aria-expanded="true"]) { outline: 2px solid rgb(255 255 255 / 0.5) }
[class*="st-key-spot-Occupied"] button { color: #1b1b1f; animation: park 0.4s cubic-bezier(0.2, 0, 0, 1) }
@keyframes park { from { opacity: 0; translate: 0 2rem } }
.st-key-headline h2, [class*="st-key-spot-Occupied"] button:is(*, :hover) { background: linear-gradient(120deg, #ff9a52, #f4505a 55%, #ee4a8c) }
.st-key-headline h2 { background-clip: text; color: transparent }
</style>"""
ICONS = {"Free": None, "Occupied": ":material/directions_car:", "Closed": ":material/block:"}


def no_sections() -> None:
    with st.container(border=True, height=480, horizontal_alignment="center", vertical_alignment="center"):
        st.header("There are no sections yet", anchor=False, text_alignment="center")
        if state.users.is_admin(me):
            st.markdown("Go to **Settings** → **Sections** → **New section** to add one.", text_alignment="center")
        else:
            st.markdown("An admin has to create one first.", text_alignment="center")


def load() -> tuple[dict[str, Section], str, list[Spot], dict[str, User]]:
    sections = {s.id: s for s in parking.list_sections()}
    chosen = st.session_state.get("section")
    if chosen not in sections:
        chosen = next(iter(sections), "")
    return sections, chosen, parking.list_spots(chosen) if chosen else [], {u.id: u for u in state.users.list_users()}


@st.fragment(run_every=3)
def dashboard() -> None:
    """Reruns by itself, so changes made by other people show up here."""
    top = st.empty()
    if "pending" in st.session_state:
        with top:
            attempt(lambda: st.session_state.pop("pending")(), show=st.toast)
    top.caption(f"Welcome, {state.user.name}")
    try:
        # only the first load may show the placeholder; a slow refresh keeps the old board on screen
        data = load() if "board_loaded" in st.session_state else None
        with st.skeleton(height=480):
            sections, chosen, spots, people = data or load()
            st.session_state.board_loaded = True
            if me not in people or not people[me].active:
                st.rerun()
            if sections:
                is_admin = people[me].lvl == User.Level.ADMIN
                show_lot(sections, chosen, spots, {id: user.name for id, user in people.items()} if is_admin else {})
            else:
                no_sections()
    except StorageUnavailable:
        st.error("The database is not answering. Trying again...", icon=":material/cloud_off:")


def show_lot(sections: dict[str, Section], chosen: str, spots: list[Spot], names: dict[str, str]) -> None:
    with st.container(border=True):
        with st.container(horizontal=True, vertical_alignment="center"):
            if len(sections) > 1:
                picked = st.selectbox(
                    "Section",
                    list(sections),
                    format_func=lambda id: f"Section {sections[id].name}",
                    key="section",
                    width=240,
                    label_visibility="collapsed",
                )
                if picked != chosen:  # the picker forgets its choice when that section is renamed
                    st.rerun()
            else:
                st.subheader(f"Section {sections[chosen].name}", anchor=False, width="content")
            if not sections[chosen].active:
                st.badge("Closed", color="gray")
            search = st.text_input(
                "Find a spot", placeholder="Find a spot", icon=":material/search:", label_visibility="collapsed"
            ).strip().casefold()
            show = st.segmented_control(
                "Show", ["All", *ICONS], default="All", required=True, key="show", label_visibility="collapsed"
            )

        count = {name: sum(status(s) == name for s in spots) for name in ICONS}
        total = len(spots)
        with st.container(horizontal=True, vertical_alignment="center", gap="medium", key="headline"):
            st.header(f"{count['Free']} of {total} free", anchor=False, width="content")
            st.progress(
                count["Occupied"] / total if total else 0.0,
                text=f"{count['Occupied']} occupied · {count['Closed']} closed",
            )

        shown = [s for s in spots if search in s.label.casefold() and show in ("All", status(s))]
        if not shown:
            st.caption("No spots to show here.", text_alignment="center")
        with st.container(key="lot"), st.grid(10, min_column_width=88, gap=None):
            for spot in shown:
                with st.popover(
                    spot.label,
                    type="primary" if spot.occupied else "tertiary",
                    icon=ICONS[status(spot)],
                    width="stretch",
                    key=f"spot-{status(spot)}-{spot.id}",
                ):
                    spot_menu(spot, names)


st.html(LOT)
dashboard()
