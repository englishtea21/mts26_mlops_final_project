from os import environ as env
import pandas as pd
import requests
import streamlit as st

API = f"http://api:{env['API_PORT']}"
REFRESH = int(env["UI_REFRESH_SECONDS"])
LIMIT = int(env["BATCH_LIMIT"])


def request(path, **params):
    try:
        response = requests.request("POST" if params else "GET", API + path,
                                    params=params, timeout=int(env["UI_TIMEOUT_SECONDS"]))
        response.raise_for_status()
        return response.json()
    except requests.RequestException as exc:
        st.error(f"Service unavailable. Refresh to retry. {exc}")
        st.stop()


st.set_page_config(page_title="Traffic review", layout="wide")
st.title("VPN session review")
st.caption("Recorded traffic · Local simulation only")
model = request("/model")
left, right = st.columns(2)
with left:
    idx = st.number_input("Held-out session", 0, model["test"] - 1)
    if st.button("Check session", type="primary"):
        st.session_state.last = request("/predict", index=idx)["id"]
with right:
    count = st.number_input("Batch size", 1, LIMIT, min(50, LIMIT))
    if st.button("Replay sample"):
        st.success(f'Queued {len(request("/simulate", count=count))} sessions')
st.sidebar.link_button("OpenAPI", f"http://localhost:{env['API_PORT']}/docs")
st.sidebar.link_button("Grafana", f"http://localhost:{env['GRAFANA_PORT']}")
@st.fragment(run_every=REFRESH)
def active_model():
    active = request("/model")
    st.caption("Model " + active["version"])
    st.metric("Decision threshold", f'{active["threshold"]:.4f}')
    st.metric("Held-out ROC AUC", f'{active["auc"]:.3f}')


with st.sidebar:
    active_model()



@st.fragment(run_every=REFRESH)
def results():
    if "last" in st.session_state:
        result = request("/predictions/" + st.session_state.last)
        st.write("Latest check", result)
    history, trends = st.tabs(["Recent sessions", "Hourly quality"])
    with history:
        df = pd.DataFrame(request("/predictions"))
        if df.empty:
            st.info("Replay sessions to populate this view.")
        else:
            choice = st.multiselect("Decisions", ["ALLOW", "BLOCK"], ["ALLOW", "BLOCK"])
            df = df[df.decision.isin(choice)]
            st.caption(f"Latest {env['HISTORY_LIMIT']} results · VPN scores grouped by tenth")
            st.bar_chart(df.score.round(1).value_counts().sort_index())
            st.dataframe(df, hide_index=True)
    with trends:
        data = pd.DataFrame(request("/analytics"))
        if data.empty:
            st.info("Airflow refreshes the hourly view every five minutes.")
        else:
            data = data.set_index("bucket").sort_index()
            rates = data[["block_rate", "fpr", "recall"]].astype(float)
            st.bar_chart(rates, stack=False)
            st.dataframe(data)


results()
