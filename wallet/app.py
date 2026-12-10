import math

import requests
import streamlit as st

st.set_page_config(
    page_title="個人點數錢包",
    page_icon="💰",
    layout="wide",
    initial_sidebar_state="collapsed",
)

NOTION_API_BASE = "https://api.notion.com/v1"
NOTION_VERSION = "2026-03-11"

# Database IDs and property names configured for this Notion workspace.
EXERCISE_DATABASE_ID = "432aedf75b7480a8a1e6e10389d276e4"
WALLET_DATABASE_ID = "048aedf75b7482368994815762fdc8fd"
EXERCISE_POINTS_PROPERTY = "點數"
WALLET_TITLE_PROPERTY = "名稱"
WALLET_TITLE_VALUE = "我的點數"
WALLET_REDEEMED_PROPERTY = "已兌換點數"


def get_secret(name: str) -> str:
    try:
        value = st.secrets[name]
    except Exception:
        value = ""
    return str(value).strip()


def notion_request(path: str, method: str = "GET", payload: dict | None = None) -> dict:
    token = get_secret("NOTION_TOKEN")
    if not token:
        raise RuntimeError("尚未設定 NOTION_TOKEN。請在 Streamlit App Settings → Secrets 設定 Notion API 金鑰。")

    headers = {
        "Authorization": f"Bearer {token}",
        "Notion-Version": NOTION_VERSION,
        "Content-Type": "application/json",
    }
    response = requests.request(
        method,
        f"{NOTION_API_BASE}{path}",
        headers=headers,
        json=payload,
        timeout=30,
    )
    try:
        data = response.json()
    except ValueError:
        data = {}
    if not response.ok:
        message = data.get("message") or data.get("code") or f"HTTP {response.status_code}"
        raise RuntimeError(f"Notion API 發生錯誤：{message}")
    return data


def get_data_source_id(database_id: str, label: str) -> str:
    database = notion_request(f"/databases/{database_id}")
    sources = database.get("data_sources", [])
    if not sources:
        raise RuntimeError(
            f"找不到「{label}」的 Data Source。請確認資料庫 ID 正確，且 Integration 已連線。"
        )
    return sources[0]["id"]


def query_all_rows(data_source_id: str, property_names: list[str], body: dict | None = None) -> list[dict]:
    rows: list[dict] = []
    cursor = None
    while True:
        params = [("filter_properties", name) for name in property_names]
        payload = {"page_size": 100}
        if body:
            payload.update(body)
        if cursor:
            payload["start_cursor"] = cursor

        response = requests.post(
            f"{NOTION_API_BASE}/data_sources/{data_source_id}/query",
            headers={
                "Authorization": f"Bearer {get_secret('NOTION_TOKEN')}",
                "Notion-Version": NOTION_VERSION,
                "Content-Type": "application/json",
            },
            params=params,
            json=payload,
            timeout=30,
        )
        try:
            data = response.json()
        except ValueError:
            data = {}
        }
        .block-container {
            max-width: none !important;
            width: 100% !important;
            padding: 0.55rem 0.65rem 0.75rem !important;
            margin: 0 !important;
        }
        /* Compact, horizontal point summary cards. */
        [data-testid="stMetric"] {
            background: #202124 !important;
            border: 1px solid #303238 !important;
            border-radius: 12px !important;
            padding: 10px 12px !important;
            min-height: 76px !important;
            margin: 0 !important;
            box-shadow: none !important;
        }
        [data-testid="stMetricLabel"] {
            font-size: 0.78rem !important;
            color: #d4d4d8 !important;
        }
        [data-testid="stMetricValue"] {
            color: #a3e6bd !important;
            font-size: clamp(1.25rem, 2.4vw, 1.75rem) !important;
            line-height: 1.2 !important;
        }
        [data-testid="stMetricDelta"] { display: none !important; }
        .wallet-section-label {
            color: #f4f4f5;
            font-size: 1.05rem;
            font-weight: 700;
            margin: 1rem 0 0.2rem;
        }
        div.stButton > button, div.stFormSubmitButton > button {
            border-radius: 10px;
            min-height: 42px;
            font-weight: 700;
        }
        div[data-baseweb="input"] input {
            background: #202124 !important;
        }
        /* Hide Streamlit chrome and footer inside the embedded app. */
        header, [data-testid="stHeader"], [data-testid="stToolbar"],
        [data-testid="stDecoration"], [data-testid="stStatusWidget"],
        [data-testid="stFooter"], footer, #MainMenu {
            display: none !important;
            visibility: hidden !important;
            height: 0 !important;
        }
        [data-testid="stBottom"], [data-testid="stAppViewBlockContainer"] {
            background: #111214 !important;
            border: 0 !important;
            box-shadow: none !important;
        }
        /* Avoid a white page showing around the app in embed mode. */
        [data-testid="stAppViewContainer"] > .main {
            background: #111214 !important;
            border: 0 !important;
        }
        </style>""",
        unsafe_allow_html=True,
    )


def main() -> None:
    apply_styles()

    try:
        summary = get_summary()
    except Exception as exc:
        st.error(str(exc))
        st.info("請確認 Streamlit Secrets 已設定 NOTION_TOKEN，且 Integration 已連接運動紀錄及點數總覽兩個資料庫。")
        return

    # Keep all three wallet metrics on one compact row.
    m1, m2, m3 = st.columns(3, gap="small")
    m1.metric("可用點數", f"{summary['balance']:g} P")
    m2.metric("累積獲得", f"{summary['earned']:g} P")
    m3.metric("已兌換", f"{summary['redeemed']:g} P")

    st.markdown("<div class='wallet-section-label'>兌換點數</div>", unsafe_allow_html=True)
    st.caption("輸入要扣除的點數，按 Enter 或點擊兌換。")

    available_points = max(0, int(math.floor(float(summary["balance"]))))
    if available_points <= 0:
        st.info("目前沒有可兌換的點數。完成活動後，點數會自動更新。")
        return

    with st.form("redeem_form", clear_on_submit=True):
        amount = st.number_input(
            "輸入扣除點數",
            min_value=1,
            max_value=available_points,
            value=1,
            step=1,
            help="只接受正整數。",
        )
        submitted = st.form_submit_button("確認兌換 ↵", use_container_width=True)

    if submitted:
        try:
            result = redeem_points(int(amount))
            st.success(f"兌換成功！已扣除 {int(amount)} 點。")
            st.metric("更新後可用點數", f"{result['balance']:g} P")
            st.rerun()
        except Exception as exc:
            st.error(str(exc))

    st.caption("點數直接更新到 Notion「我的點數」頁面的「已兌換點數」。本版本不建立逐筆兌換明細。")


if __name__ == "__main__":
    main()
