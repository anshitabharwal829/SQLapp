import os

import altair as alt
import pandas as pd
import requests
import streamlit as st

API = os.getenv("BACKEND_URL", "http://127.0.0.1:8001")
SERIES = "#3987e5"  # single-series chart colour for dark surfaces

EXAMPLES = [
    "Top 5 highest paid employees in IT",
    "Average salary by department",
    "How many employees joined in 2025?",
    "Top 2 earners in each department",
]

st.set_page_config(page_title="SQL AI Assistant", layout="wide", page_icon="🧠")

st.markdown("""
<style>
    .block-container { padding-top: 2.5rem; max-width: 1200px; }
    .hero h1 {
        font-size: 2.2rem; font-weight: 800; padding: 0;
        background: linear-gradient(90deg, #8b84ff, #48cae4);
        -webkit-background-clip: text; -webkit-text-fill-color: transparent;
    }
    .hero p { color: #9a9db0; margin: 0.2rem 0 1rem; }
    div[data-testid="stMetric"] {
        background: #171a26; border: 1px solid #2a2e42;
        border-radius: 12px; padding: 0.8rem 1rem;
    }
    button[kind="primary"] {
        background: linear-gradient(90deg, #6c63ff, #3aa9d8); border: none; font-weight: 600;
    }
</style>
""", unsafe_allow_html=True)

state = st.session_state


def api(method, path, timeout=400, **kwargs):
    try:
        res = requests.request(method, API + path, timeout=timeout, **kwargs)
        res.raise_for_status()
        return res.json()
    except requests.RequestException as e:
        st.error(f"Backend request failed: {e}")
        st.stop()


@st.cache_data(ttl=300, show_spinner=False)
def load_schema():
    return api("GET", "/schema")


@st.cache_data(ttl=300, show_spinner="Profiling table...")
def load_profile(table):
    return api("GET", f"/profile/{table}")


# ---------- helpers ----------

def bar_chart(df, x, y, horizontal=True):
    """Single-series bar chart with rounded data ends and hover tooltips."""
    tooltip = [alt.Tooltip(f"{x}:N"), alt.Tooltip(f"{y}:Q", format=",")]
    cat = alt.X if not horizontal else alt.Y
    val = alt.Y if not horizontal else alt.X
    return (
        alt.Chart(df)
        .mark_bar(color=SERIES, cornerRadiusEnd=4)
        .encode(
            cat(f"{x}:N", sort=None, title=None, scale=alt.Scale(paddingInner=0.25)),
            val(f"{y}:Q", title=y),
            tooltip=tooltip,
        )
        .properties(height=max(220, 28 * len(df)) if horizontal else 280)
    )


def chart_panel(df, key):
    numeric = [c for c in df.columns if pd.api.types.is_numeric_dtype(df[c])]
    if not numeric or len(df) < 2:
        st.info("A chart needs at least two rows and one numeric column.")
        return
    others = [c for c in df.columns if c not in numeric]
    a, b, c = st.columns(3)
    kind = a.selectbox("Chart type", ["Bar", "Line", "Scatter"], key=f"{key}_kind")
    x = b.selectbox("X axis", others + numeric, key=f"{key}_x")
    ys = [n for n in numeric if n != x] or numeric
    y = c.selectbox("Y axis", ys, index=len(ys) - 1, key=f"{key}_y")

    # Altair treats . [ ] : in field names as syntax, so plot under neutral names
    data = pd.DataFrame({"x": df[x], "y": df[y]})
    x_type = "Q" if x in numeric else "N"
    tips = [alt.Tooltip(f"x:{x_type}", title=x), alt.Tooltip("y:Q", title=y, format=",")]
    if kind == "Bar":
        if len(data) > 50:
            st.caption("Showing the first 50 rows.")
        data = data.head(50)
        # one bar per row, so repeated labels are not silently stacked
        if data["x"].duplicated().any():
            data["x"] = [f"{v} (#{i + 1})" for i, v in enumerate(data["x"])]
        chart = bar_chart(data, "x", "y").encode(
            alt.Y("x:N", sort=None, title=x), alt.X("y:Q", title=y), tooltip=tips
        )
    else:
        base = alt.Chart(data)
        mark = base.mark_line(color=SERIES, strokeWidth=2, point=alt.OverlayMarkDef(size=64, color=SERIES)) \
            if kind == "Line" else base.mark_circle(color=SERIES, size=70)
        chart = mark.encode(
            alt.X(f"x:{x_type}", title=x, sort=None, scale=alt.Scale(zero=False) if x_type == "Q" else alt.Undefined),
            alt.Y("y:Q", title=y, scale=alt.Scale(zero=False)),
            tooltip=tips,
        ).properties(height=360)
    st.altair_chart(chart, width="stretch")


def send_to_editor(sql):
    state.editor_sql = sql
    state.view = "SQL Editor"
    state.pop("editor_result", None)


def show_result(data, key):
    df = pd.DataFrame(data["rows"], columns=data["columns"])
    a, b, c = st.columns(3)
    a.metric("Rows", f"{len(df):,}")
    b.metric("Columns", len(df.columns))
    c.metric("Query time", f"{data['ms']:,} ms")
    if data.get("repaired"):
        st.warning("The first query failed, so the model rewrote it. Check it before relying on the result.")
    if data["truncated"]:
        st.warning("Result was cut off at the row limit set in the sidebar.")

    with st.expander("Generated SQL" if key == "ask" else "Executed SQL", expanded=True):
        st.code(data["sql"], language="sql")

    if df.empty:
        st.info("The query ran successfully but returned no rows.")
    else:
        table, chart = st.tabs(["Table", "Chart"])
        with table:
            st.dataframe(df, width="stretch", hide_index=True)
        with chart:
            chart_panel(df, f"{key}_{data['id']}")

    a, b, c, d, e = st.columns(5)
    a.download_button("⬇ CSV", df.to_csv(index=False), "result.csv", "text/csv", key=f"{key}_csv", width="stretch")
    b.download_button("⬇ JSON", df.to_json(orient="records", indent=2), "result.json", "application/json",
                      key=f"{key}_json", width="stretch")
    if c.button("⭐ Favorite", key=f"{key}_fav", width="stretch", help="Click again to remove"):
        api("POST", f"/history/{data['id']}/favorite")
        st.toast("Favorite toggled")
    explain = d.button("💡 Explain", key=f"{key}_explain", width="stretch")
    if key == "ask":
        e.button("✏️ Edit SQL", on_click=send_to_editor, args=(data["sql"],), width="stretch")
    if explain:
        with st.spinner("Explaining..."):
            res = api("POST", "/explain", json={"sql": data["sql"], "model": state.get("model")})
        st.info(res.get("explanation") or res.get("error"))


# ---------- sidebar ----------

health = api("GET", "/health", timeout=20)

with st.sidebar:
    st.subheader("Connection")
    st.markdown(f"{'🟢' if health['database'] else '🔴'} MySQL · `{health['name']}`")
    st.markdown(f"{'🟢' if health['ollama'] else '🔴'} Ollama")
    if health["models"]:
        st.selectbox("Model", health["models"], index=health["models"].index(health["model"]), key="model")
        if health["configured_model"] not in health["models"]:
            st.caption(
                f"`{health['configured_model']}` is not installed, so a smaller model is in use. "
                "Expect more mistakes and check the SQL."
            )
    st.slider("Row limit", 10, 1000, 200, 10, key="max_rows")
    st.toggle("Follow-up mode", key="follow_up", help="Send your previous question as context")
    st.caption("🔒 Read-only: only SELECT queries on this database are run.")

st.markdown(
    '<div class="hero"><h1>🧠 SQL AI Assistant</h1>'
    "<p>Ask questions in plain English and get SQL, results and charts</p></div>",
    unsafe_allow_html=True,
)

if not health["database"]:
    st.error(f"Database unavailable: {health.get('database_error')}")
    st.stop()

state.setdefault("view", "Ask")
view = st.segmented_control(
    "View", ["Ask", "SQL Editor", "Dashboard", "Schema", "History"],
    key="view", label_visibility="collapsed", required=True,
)

# Streamlit drops widget state for widgets that are not on screen; keep the drafts
for k in ("question", "editor_sql"):
    if k in state:
        state[k] = state[k]


# ---------- views ----------

def pick_example(text):
    state.question = text
    state.run_now = True


if view == "Ask":
    with st.form("ask_form", border=False):
        st.text_input("Question", key="question", label_visibility="collapsed",
                      placeholder="e.g. Show top 5 highest paid employees in IT...")
        submitted = st.form_submit_button("Run Query", type="primary", width="stretch",
                                          disabled=not health["ollama"])
    for col, text in zip(st.columns(len(EXAMPLES)), EXAMPLES):
        col.button(text, on_click=pick_example, args=(text,), width="stretch")

    question = state.get("question", "").strip()
    if (submitted or state.pop("run_now", False)) and question:
        body = {"question": question, "model": state.get("model"), "max_rows": state.max_rows}
        last = state.get("ask_result")
        if state.follow_up and last and "error" not in last:
            body["previous"] = {"question": last["question"], "sql": last["sql"]}
        with st.spinner("Writing and running SQL... a local model can take a while on first use."):
            state.ask_result = api("POST", "/ask", json=body)

    if data := state.get("ask_result"):
        st.divider()
        if "error" in data:
            st.error(data["error"])
            if data.get("sql"):
                st.code(data["sql"], language="sql")
                st.button("✏️ Fix it in the editor", on_click=send_to_editor, args=(data["sql"],))
        else:
            st.subheader(data["question"])
            show_result(data, "ask")

elif view == "SQL Editor":
    st.text_area("SQL", key="editor_sql", height=180, placeholder="SELECT * FROM ... LIMIT 10")
    if st.button("▶ Run SQL", type="primary") and state.editor_sql.strip():
        state.editor_result = api("POST", "/run", json={"sql": state.editor_sql, "max_rows": state.max_rows})
    if data := state.get("editor_result"):
        if "error" in data:
            st.error(data["error"])
        else:
            show_result(data, "editor")

elif view == "Dashboard":
    tables = load_schema()
    name = st.selectbox("Table", [t["name"] for t in tables])
    if name:
        info = load_profile(name)
        cols = st.columns(len(info["numeric"]) + 1)
        cols[0].metric("Total rows", f"{info['rows']:,}")
        for col, n in zip(cols[1:], info["numeric"]):
            if n["avg"] is not None:
                col.metric(f"Average {n['column']}", f"{n['avg']:,.0f}")
                col.caption(f"Range {n['min']:,} to {n['max']:,}")
        for group in info["categories"]:
            st.subheader(f"Rows by {group['column']}")
            df = pd.DataFrame(group["counts"], columns=["value", "rows"])
            st.altair_chart(bar_chart(df, "value", "rows"), width="stretch")
        for series in info["dates"]:
            st.subheader(f"Rows per month · {series['column']}")
            st.caption("The first and last months may be partial.")
            df = pd.DataFrame(series["counts"], columns=["month", "rows"])
            st.altair_chart(
                alt.Chart(df).mark_line(color=SERIES, strokeWidth=2, point=alt.OverlayMarkDef(size=64, color=SERIES))
                .encode(alt.X("month:T", timeUnit="yearmonth", title=None), alt.Y("rows:Q", title="rows"),
                        tooltip=[alt.Tooltip("month:T", format="%b %Y"), alt.Tooltip("rows:Q", format=",")])
                .properties(height=280),
                width="stretch",
            )
        if not (info["categories"] or info["dates"]):
            st.info("No category or date columns to chart in this table.")

elif view == "Schema":
    if st.button("↻ Refresh schema"):
        api("GET", "/schema", params={"refresh": True})
        st.cache_data.clear()
    for t in load_schema():
        with st.expander(f"**{t['name']}** · {t['rows']:,} rows", expanded=True):
            st.dataframe(pd.DataFrame([{
                "Column": c["name"],
                "Type": c["type"],
                "Key": "PK" if c["primary_key"] else (f"→ {c['references']}" if c["references"] else ""),
                "Values": ", ".join(map(str, c["values"] or [])),
            } for c in t["columns"]]), width="stretch", hide_index=True)
            quoted = "`" + t["name"].replace("`", "``") + "`"
            st.button("Preview rows", key=f"preview_{t['name']}", on_click=send_to_editor,
                      args=(f"SELECT * FROM {quoted} LIMIT 10",))

else:
    a, b = st.columns([3, 1])
    search = a.text_input("Search", placeholder="Search history...", label_visibility="collapsed")
    favorites = b.toggle("Favorites only")
    entries = api("GET", "/history", params={"search": search, "favorites": favorites})
    if not entries:
        st.info("Nothing here yet.")
    for h in entries:
        icon = "⭐" if h["favorite"] else ("❌" if h["error"] else "✅")
        label = h["question"] if h["question"] != "(manual SQL)" else h["sql"].replace("\n", " ")
        with st.expander(f"{icon} {label[:90]}"):
            st.caption(h["created_at"] + ("" if h["error"] else f" · {h['rows']} rows · {h['ms']} ms"))
            if h["error"]:
                st.error(h["error"])
            if h["sql"]:
                st.code(h["sql"], language="sql")
                x, y, _ = st.columns([1, 1, 3])
                x.button("Open in editor", key=f"open_{h['id']}", on_click=send_to_editor,
                         args=(h["sql"],), width="stretch")
                y.button("Unfavorite" if h["favorite"] else "Favorite", key=f"star_{h['id']}",
                         on_click=api, args=("POST", f"/history/{h['id']}/favorite"), width="stretch")
    if entries:
        st.button("Clear history (keeps favorites)", on_click=api, args=("DELETE", "/history"))
