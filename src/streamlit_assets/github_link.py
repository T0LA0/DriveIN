from base64 import b64encode
from pathlib import Path

import streamlit as st

ICON = b64encode((Path(__file__).parents[2] / "assets" / "github.svg").read_bytes()).decode()

HTML = f"""<style>
.github-link {{ position: fixed; top: 1rem; left: 1.25rem; z-index: 999999; }}
.github-link img {{ width: 36px; display: block; opacity: 0.6; transition: opacity 0.2s; }}
.github-link span {{
    position: absolute; top: 0; left: 100%; padding-left: 0.65rem; line-height: 36px;
    white-space: nowrap; pointer-events: none; font-size: 0.875rem; font-weight: 500; color: #f2f2f4;
    opacity: 0; clip-path: inset(0 100% 0 0); transform: translateX(-6px);
    transition: opacity 0.2s, clip-path 0.25s cubic-bezier(0.2, 0, 0, 1), transform 0.25s cubic-bezier(0.2, 0, 0, 1);
}}
.github-link:is(:hover, :focus-visible) img {{ opacity: 1; }}
.github-link:is(:hover, :focus-visible) span {{ opacity: 1; clip-path: inset(0); transform: none; }}
@media (prefers-reduced-motion: reduce) {{ .github-link * {{ transition: none !important; }} }}
</style>
<a class="github-link" href="https://github.com/T0LA0/DriveIN" target="_blank"><img src="data:image/svg+xml;base64,{ICON}" alt="DriveIN on GitHub"><span aria-hidden="true">T0LA0/DriveIN</span></a>"""


def show_github_link() -> None:
    st.html(HTML)
