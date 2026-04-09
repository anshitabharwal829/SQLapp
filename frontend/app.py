import streamlit as st
import requests
import pandas as pd

st.set_page_config(page_title="SQL AI Assistant", layout="wide", page_icon="🧠")

st.markdown("""
<style>
    body { background-color: #0f1117; }
    .main { background-color: #0f1117; }

    .hero {
        text-align: center;
        padding: 2.5rem 1rem 1rem;
    }
    .hero h1 {
        font-size: 2.8rem;
        font-weight: 800;
        background: linear-gradient(90deg, #6c63ff, #48cae4);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
    }
    .hero p {
        color: #888;
        font-size: 1.05rem;
        margin-top: 0.3rem;
    }

    .sql-box {
        background: #1a1d2e;
        border: 1px solid #2e3250;
        border-radius: 12px;
        padding: 1.2rem 1.5rem;
        font-family: monospace;
        font-size: 0.95rem;
        color: #a9b1d6;
        margin-top: 0.5rem;
    }

    .section-label {
        font-size: 0.78rem;
        font-weight: 600;
        letter-spacing: 0.1em;
        text-transform: uppercase;
        color: #6c63ff;
        margin-bottom: 0.4rem;
    }

    .stDataFrame { border-radius: 10px; overflow: hidden; }

    div[data-testid="stTextInput"] input {
        background-color: #1a1d2e;
        border: 1px solid #2e3250;
        border-radius: 10px;
        color: #e0e0e0;
        font-size: 1rem;
        padding: 0.6rem 1rem;
    }

    div[data-testid="stButton"] button {
        background: linear-gradient(90deg, #6c63ff, #48cae4);
        color: white;
        border: none;
        border-radius: 10px;
        padding: 0.5rem 2rem;
        font-weight: 600;
        font-size: 1rem;
        width: 100%;
        transition: opacity 0.2s;
    }
    div[data-testid="stButton"] button:hover { opacity: 0.85; }
</style>
""", unsafe_allow_html=True)

# Hero
st.markdown("""
<div class="hero">
    <h1>🧠 SQL AI Assistant</h1>
    <p>Ask questions in plain English — get SQL queries and results instantly</p>
</div>
""", unsafe_allow_html=True)

st.markdown("<br>", unsafe_allow_html=True)

col1, col2, col3 = st.columns([1, 3, 1])
with col2:
    query = st.text_input("Ask your question", placeholder="e.g. Show top 5 highest paid employees in IT...", label_visibility="collapsed")
    run = st.button("Run Query")

st.markdown("<br>", unsafe_allow_html=True)

if run and query:
    with st.spinner("Thinking..."):
        try:
            res = requests.get("http://localhost:8000/query", params={"q": query})
            data = res.json()
        except Exception as e:
            st.error(f"Could not reach backend: {e}")
            st.stop()

    if "error" in data:
        st.error(data["error"])
    else:
        left, right = st.columns([1, 1], gap="large")

        with left:
            st.markdown('<div class="section-label">Generated SQL</div>', unsafe_allow_html=True)
            st.code(data["sql"], language="sql")

        with right:
            st.markdown('<div class="section-label">Results</div>', unsafe_allow_html=True)
            result = data["result"]
            if isinstance(result, list) and len(result) > 0:
                df = pd.DataFrame(result)
                st.dataframe(df, use_container_width=True, hide_index=True)
                st.caption(f"{len(df)} row(s) returned")
            else:
                st.info("No results found.")
