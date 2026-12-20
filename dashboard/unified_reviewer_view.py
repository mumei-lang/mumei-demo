"""Read-only view of the same recorded-file policy used by the reviewer CLI."""
from __future__ import annotations

import sys
from pathlib import Path

SCRIPTS = str(Path(__file__).resolve().parents[1] / "scripts")
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)
from unified_reviewer_ux import HEX, KINDS, MAX_BYTES, PRIMARY_KINDS, build_review, render_markdown


def build_view(artifacts, pins, required=PRIMARY_KINDS):
    report = build_review(artifacts, pins, required)
    return {"status": report["status"], "markdown": render_markdown(report)}


def render_view(st):
    st.header("Unified Reviewer UX")
    st.caption("Review recorded JSON files locally. No execution, network lookup, or approval. "
               "Upload only files you're permitted to share with this dashboard.")
    selected = st.multiselect("Required evidence kinds", KINDS, default=PRIMARY_KINDS)
    if not selected:
        st.warning("Select at least one evidence kind.")
        return
    with st.form("unified-reviewer"):
        uploads = {}
        expected = {}
        for kind in selected:
            uploads[kind] = st.file_uploader(kind, type=["json"], key=f"review-{kind}")
            expected[kind] = st.text_input(f"{kind} — expected SHA-256", type="password")
        if not st.form_submit_button("Review recorded evidence"):
            return
    if any(value and not HEX.fullmatch(value) for value in expected.values()):
        st.error("Expected SHA-256 pins must be 64 lowercase hexadecimal characters.")
        return
    model = build_view(
        {kind: bytes(file.getbuffer()[:MAX_BYTES + 1]) for kind, file in uploads.items() if file is not None},
        {kind: value for kind, value in expected.items() if value}, selected,
    )
    st.markdown(model["markdown"])
