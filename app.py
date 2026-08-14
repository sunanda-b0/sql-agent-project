"""
Web interface for your project demo. Redesigned with:
  - Live step-by-step agent progress (watch Planning -> SQL -> Validating ->
    Executing -> Explaining happen in real time, instead of a static spinner)
  - Cleaner visual styling
  - A running history of questions asked this session
  - Support for both the built-in database and uploaded CSV datasets

Run with: streamlit run app.py
"""
import streamlit as st
import os
import tempfile

from agents import run_pipeline
from schema_introspect import get_schema_description
from csv_loader import build_db_from_csvs

st.set_page_config(page_title="Multi-Agent SQL Assistant", layout="wide", page_icon="🧩")

# ---------------------------------------------------------------------------
# Light styling -- keeps Streamlit's own theme but tightens things up
# ---------------------------------------------------------------------------
st.markdown("""
<style>
    .stButton button { border-radius: 8px; font-weight: 600; }
    div[data-testid="stExpander"] { border-radius: 10px; }
    .answer-box {
        padding: 1.1rem 1.3rem; border-radius: 10px;
        background-color: rgba(120, 120, 255, 0.08);
        border: 1px solid rgba(120, 120, 255, 0.25);
        margin-bottom: 0.8rem;
    }
    .corrected-badge {
        display: inline-block; padding: 2px 10px; border-radius: 999px;
        background-color: rgba(255, 180, 60, 0.18); color: #d99a2b;
        font-size: 0.8rem; font-weight: 600; margin-left: 8px;
    }
</style>
""", unsafe_allow_html=True)

if "history" not in st.session_state:
    st.session_state["history"] = []

# ---------------------------------------------------------------------------
# Sidebar: data source + session history
# ---------------------------------------------------------------------------
with st.sidebar:
    st.header("Data source")
    mode = st.radio(
        "Choose your data:",
        ["Built-in music store", "Upload my own CSV(s)"],
        label_visibility="collapsed",
    )

    active_db_path = None

    if mode == "Upload my own CSV(s)":
        uploaded_files = st.file_uploader(
            "CSV file(s) -- each becomes one table",
            type=["csv"],
            accept_multiple_files=True,
        )
        if uploaded_files:
            temp_dir = tempfile.gettempdir()
            active_db_path = os.path.join(temp_dir, "streamlit_uploaded_data.db")
            csv_dict = {f.name: f for f in uploaded_files}
            with st.spinner("Reading CSV file(s)..."):
                table_names = build_db_from_csvs(csv_dict, active_db_path)
            st.success(f"Loaded: {', '.join(table_names)}")
            st.session_state["active_db_path"] = active_db_path
        elif "active_db_path" in st.session_state:
            active_db_path = st.session_state["active_db_path"]
        else:
            st.info("Upload at least one CSV to continue.")

    with st.expander("Database schema"):
        try:
            schema_text = get_schema_description(active_db_path) if active_db_path \
                else get_schema_description()
            st.code(schema_text, language="text")
        except Exception as e:
            st.warning(f"Could not read schema: {e}")

    st.divider()
    st.header("Session history")
    if not st.session_state["history"]:
        st.caption("Questions you ask will appear here.")
    else:
        for i, past in enumerate(reversed(st.session_state["history"])):
            label = past["question"] if len(past["question"]) < 40 \
                else past["question"][:37] + "..."
            with st.expander(label, expanded=False):
                st.write(past["answer"])
                st.code(past["sql"], language="sql")

# ---------------------------------------------------------------------------
# Main area
# ---------------------------------------------------------------------------
st.title("🧩 Multi-Agent Database Query System")
st.caption("Ask a question in plain English. Multiple AI agents plan, write SQL, "
           "validate it, execute it, self-correct if needed, and explain the result.")

question = st.text_input(
    "Your question",
    placeholder="e.g. Who are the top 5 customers by total spend?",
    label_visibility="collapsed",
)

can_ask = bool(question) and (mode == "Built-in music store" or bool(active_db_path))
ask_clicked = st.button("Ask", type="primary", disabled=not can_ask)

if ask_clicked and can_ask:
    result_box = {}

    with st.status("Working through your question...", expanded=True) as status:
        def on_step(step_name, detail):
            status.update(label=f"{step_name}...")
            st.write(f"**{step_name}**  \n{detail}")

        result_box["result"] = run_pipeline(
            question, verbose=False, db_path=active_db_path, on_step=on_step
        )
        status.update(label="Done", state="complete", expanded=False)

    result = result_box["result"]

    if result["error"] and not result.get("rows"):
        st.error(f"Failed: {result['error']}")
        if result.get("sql"):
            st.code(result["sql"], language="sql")
    else:
        badge = ""
        if result.get("self_corrected"):
            badge = '<span class="corrected-badge">Self-corrected ✓</span>'

        st.markdown(
            f'<div class="answer-box"><b>Answer</b>{badge}<br>{result["answer"]}</div>',
            unsafe_allow_html=True,
        )

        with st.expander("Generated SQL and raw results"):
            st.code(result["sql"], language="sql")
            st.dataframe(result["rows"], use_container_width=True)

        st.session_state["history"].append({
            "question": question, "answer": result["answer"], "sql": result["sql"],
        })

st.divider()
if mode == "Built-in music store":
    st.caption("Try: 'How many customers are there?' · 'Which genre made the most "
               "money?' · 'Who are the top 3 customers by spend?'")
else:
    st.caption("Tip: CSVs with a shared column name (e.g. 'customer_id' in two "
               "files) can be joined together in your questions.")