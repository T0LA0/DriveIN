import streamlit as st

from services.models import Section, Spot, User, utcnow
from services.storage import StorageUnavailable
from state import attempt, state

parking = state.parking
me = state.user.id


def status(spot: Spot) -> str:
    if spot.occupied:
        return "Occupied"
    return "Free" if spot.active else "Closed"


def spot_menu(spot: Spot, names: dict[str, str]) -> None:
    if spot.occupied_since:
        minutes = int((utcnow() - spot.occupied_since).total_seconds() // 60)
        st.caption(f"Occupied for {minutes // 60}h {minutes % 60}m")
        if spot.occupied_by in names:
            st.text(f"By {names[spot.occupied_by]}")
        if st.button("Mark as free", key=f"free-{spot.id}", width="stretch") and attempt(parking.free, me, spot.id):
            st.rerun()
    elif spot.active:
        if st.button("Mark as occupied", key=f"occupy-{spot.id}", width="stretch") and attempt(parking.occupy, me, spot.id):
            st.rerun()
        if st.button("Deactivate", key=f"close-{spot.id}", type="primary", width="stretch"):
            if attempt(parking.set_spot_active, me, spot.id, False):
                st.rerun()
    elif st.button("Activate", key=f"open-{spot.id}", width="stretch") and attempt(parking.set_spot_active, me, spot.id, True):
        st.rerun()


TILES = """<style>
.st-key-lot { max-height: 27.5rem; overflow-y: auto; padding-top: 3px }
.st-key-panel { background: #212126 }
.st-key-headline h2 { background: linear-gradient(90deg, #ff9a52, #f4505a 55%, #ee4a8c); background-clip: text; color: transparent; width: fit-content }
[class*="st-key-spot-"] button { height: 3.5rem; border-radius: 0.6rem; transition: transform 0.12s ease-out }
[class*="st-key-spot-"] button:hover { transform: translateY(-2px); filter: brightness(1.15) }
[class*="st-key-spot-"] button p { font-weight: 600 }
[class*="st-key-spot-"] button > div > div[aria-hidden="true"] { display: none }
[class*="st-key-spot-Free"] button:is(*, :hover) { background: rgb(150 200 174 / 0.07); border-color: rgb(150 200 174 / 0.35); color: #a9d6c0 }
[class*="st-key-spot-Occupied"] button:is(*, :hover) { background: linear-gradient(135deg, #ff9a52, #f4505a 55%, #ee4a8c); border-color: transparent; color: #1b1b1f }
[class*="st-key-spot-Closed"] button:is(*, :hover) { background: transparent; border: 1px dashed #4a4a52; color: #7d7d88 }
</style>"""
ICONS = {"Free": None, "Occupied": ":material/directions_car:", "Closed": ":material/block:"}



def no_sections() -> None:
    st.subheader(f"Welcome, {state.user.name}", anchor=False)
    with st.container(border=True, height=480, horizontal_alignment="center", vertical_alignment="center"):
        st.header("There are no sections yet", anchor=False, text_alignment="center")
        if state.users.is_admin(me):
            st.markdown("Go to **Settings** → **Sections** → **New section** to add one.", text_alignment="center")
        else:
            st.markdown("An admin has to create one first.", text_alignment="center")


def section_label(section: Section, spots: list[Spot]) -> str:
    if not section.active:
        return f"{section.name} · closed"
    return f"{section.name} · {sum(status(s) == 'Free' for s in spots)} free"


def load() -> tuple[dict[str, Section], dict[str, list[Spot]], dict[str, User]]:
    sections = {s.id: s for s in parking.list_sections()}
    spots = {id: parking.list_spots(id) for id in sections}
    return sections, spots, {u.id: u for u in state.users.list_users()}


@st.fragment(run_every=3)
def dashboard() -> None:
    """Reruns by itself, so changes made by other people show up here."""
    try:
        # only the first load may show the placeholder; a slow refresh keeps the old board on screen
        data = load() if "board_loaded" in st.session_state else None
        with st.skeleton(height=480):
            sections, spots, people = data or load()
            st.session_state.board_loaded = True
            if me not in people or not people[me].active:
                st.rerun()
            if sections:
                show_lot(sections, spots, {id: user.name for id, user in people.items()})
            else:
                no_sections()
    except StorageUnavailable:
        st.error("The database is not answering. Trying again...", icon=":material/cloud_off:")


def show_lot(sections: dict[str, Section], spots: dict[str, list[Spot]], names: dict[str, str]) -> None:
    with st.container(horizontal=True, vertical_alignment="center"):
        st.subheader(f"Welcome, {state.user.name}", anchor=False)
        chosen = st.segmented_control(
            "Section",
            list(sections),
            format_func=lambda id: section_label(sections[id], spots[id]),
            default=next(iter(sections)),
            required=True,
            key="section",
            label_visibility="collapsed",
        )
    if chosen not in sections:
        chosen = next(iter(sections))

    count = {name: sum(status(s) == name for s in spots[chosen]) for name in ICONS}
    total = len(spots[chosen])

    with st.container(border=True, key="panel"):
        with st.container(horizontal=True, vertical_alignment="center"):
            with st.container(gap=None, key="headline"):
                st.header(f"{count['Free']} free", anchor=False)
                st.caption(f"of {total} spots in {sections[chosen].name}")
            show = st.segmented_control(
                "Show",
                ["All", *ICONS],
                format_func=lambda name: f"{name} {count.get(name, total)}",
                default="All",
                required=True,
                key="show",
                label_visibility="collapsed",
            )
            search = st.text_input(
                "Find a spot", placeholder="Find a spot", icon=":material/search:", width=180, label_visibility="collapsed"
            ).strip().casefold()

        shown = [s for s in spots[chosen] if search in s.label.casefold() and show in ("All", status(s))]
        if not shown:
            st.info("No spots to show here.")
        with st.container(key="lot"), st.grid(10, min_column_width=88):
            for spot in shown:
                with st.popover(spot.label, key=f"spot-{status(spot)}-{spot.id}", icon=ICONS[status(spot)], width="stretch"):
                    spot_menu(spot, names)


st.html(TILES)
dashboard()
