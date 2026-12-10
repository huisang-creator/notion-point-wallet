import math

import requests
import streamlit as st

st.set_page_config(
    page_title="個人點數錢包",
    page_icon="💰",
    layout="centered",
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
        if not response.ok:
            message = data.get("message") or data.get("code") or f"HTTP {response.status_code}"
            raise RuntimeError(f"讀取 Notion 資料庫失敗：{message}")

        rows.extend(data.get("results", []))
        if not data.get("has_more"):
            break
        cursor = data.get("next_cursor")
        if not cursor:
            break
    return rows


def number_from_property(prop: dict | None, name: str) -> float:
    if not prop:
        raise RuntimeError(f"找不到 Notion 欄位「{name}」，請確認欄位名稱及 Integration 權限。")

    prop_type = prop.get("type")
    if prop_type == "number":
        return float(prop.get("number") or 0)
    if prop_type == "formula":
        formula = prop.get("formula") or {}
        if formula.get("type") == "number":
            return float(formula.get("number") or 0)
    if prop_type == "rollup":
        rollup = prop.get("rollup") or {}
        if rollup.get("type") == "number":
            return float(rollup.get("number") or 0)
        if rollup.get("type") == "array":
            return sum(number_from_property(item, name) for item in rollup.get("array", []))

    raise RuntimeError(f"Notion 欄位「{name}」必須是數字、數字 Formula 或 Rollup。")


def get_earned_points() -> float:
    source_id = get_data_source_id(EXERCISE_DATABASE_ID, "運動紀錄")
    rows = query_all_rows(source_id, [EXERCISE_POINTS_PROPERTY])
    total = sum(
        number_from_property(
            row.get("properties", {}).get(EXERCISE_POINTS_PROPERTY),
            EXERCISE_POINTS_PROPERTY,
        )
        for row in rows
    )
    return round(total, 2)


def get_wallet_page() -> tuple[str, float]:
    source_id = get_data_source_id(WALLET_DATABASE_ID, "點數總覽")
    rows = query_all_rows(
        source_id,
        [WALLET_TITLE_PROPERTY, WALLET_REDEEMED_PROPERTY],
        {
            "filter": {
                "property": WALLET_TITLE_PROPERTY,
                "title": {"equals": WALLET_TITLE_VALUE},
            }
        },
    )
    if not rows:
        raise RuntimeError(f"在點數總覽找不到「{WALLET_TITLE_VALUE}」頁面。")
    if len(rows) > 1:
        raise RuntimeError(f"點數總覽中有多筆「{WALLET_TITLE_VALUE}」，請保留唯一一筆。")

    page = rows[0]
    redeemed = number_from_property(
        page.get("properties", {}).get(WALLET_REDEEMED_PROPERTY),
        WALLET_REDEEMED_PROPERTY,
    )
    return page["id"], round(redeemed, 2)


def get_summary() -> dict[str, float | str]:
    earned = get_earned_points()
    page_id, redeemed = get_wallet_page()
    return {
        "page_id": page_id,
        "earned": earned,
        "redeemed": redeemed,
        "balance": round(earned - redeemed, 2),
    }


def redeem_points(amount: int) -> dict[str, float]:
    # Re-read the latest balance immediately before updating Notion.
    summary = get_summary()
    if amount <= 0:
        raise ValueError("請輸入大於 0 的整數。")
    if amount > summary["balance"]:
        raise ValueError(f"點數不足，目前可用點數為 {summary['balance']:g} 點。")

    new_redeemed = round(float(summary["redeemed"]) + amount, 2)
    notion_request(
        f"/pages/{summary['page_id']}",
        method="PATCH",
        payload={"properties": {WALLET_REDEEMED_PROPERTY: {"number": new_redeemed}}},
    )
    return {
        "earned": float(summary["earned"]),
        "redeemed": new_redeemed,
        "balance": round(float(summary["earned"]) - new_redeemed, 2),
    }


def apply_styles() -> None:
    st.markdown(
        """<style>
        :root, html, body { background: #111214 !important; color-scheme: dark; }
        .stApp, [data-testid="stAppViewContainer"], [data-testid="stMain"],
        [data-testid="stMainBlockContainer"] {
            background: #111214 !important;
            color: #f4f4f5 !important;
        }
        .block-container {
            max-width: 760px;
            padding-top: 1rem;
            padding-bottom: 1.25rem;
        }
        .wallet-kicker {
            color: #9ca3af;
            font-size: 11px;
            letter-spacing: 2px;
            font-weight: 700;
            margin-bottom: 8px;
        }
        /* 固定三欄：不使用 st.columns，窄版嵌入時也不自動堆疊。 */
        .wallet-metrics {
            display: grid !important;
            grid-template-columns: repeat(3, minmax(0, 1fr)) !important;
            gap: 8px !important;
            width: 100%;
        }
        .wallet-metric {
            min-width: 0;
            box-sizing: border-box;
            background: #202124;
            border: 1px solid #303238;
            border-radius: 12px;
            padding: 12px 9px;
            overflow: hidden;
        }
        .wallet-metric-label {
            color: #d4d4d8;
            font-size: clamp(9px, 1.7vw, 13px);
            line-height: 1.35;
            white-space: nowrap;
            overflow: hidden;
            text-overflow: ellipsis;
        }
        .wallet-metric-value {
            color: #a3e6bd;
            font-size: clamp(15px, 2.8vw, 25px);
            line-height: 1.2;
            font-weight: 600;
            margin-top: 7px;
            white-space: nowrap;
        }
        div.stButton > button, div.stFormSubmitButton > button {
            border-radius: 12px;
            min-height: 46px;
            font-weight: 700;
        }
        div[data-baseweb="input"] input { background: #202124; }
        /* Hide Streamlit app chrome; use ?embed=true in the Notion embed URL too. */
        header, [data-testid="stHeader"], [data-testid="stToolbar"],
        [data-testid="stDecoration"], [data-testid="stStatusWidget"],
        [data-testid="stFooter"], footer, #MainMenu {
            display: none !important;
            visibility: hidden !important;
            height: 0 !important;
        }
        [data-testid="stAppViewContainer"] > .main,
        [data-testid="stBottom"] { background: #111214 !important; }
        </style>""",
        unsafe_allow_html=True,
    )


def main() -> None:
    apply_styles()

    st.markdown("<div class='wallet-kicker'>PERSONAL ACHIEVEMENT</div>", unsafe_allow_html=True)
    st.title("💰 點數錢包")

    try:
        summary = get_summary()
    except Exception as exc:
        st.error(str(exc))
        st.info("請確認 Streamlit Secrets 已設定 NOTION_TOKEN，且 Integration 已連接運動紀錄及點數總覽兩個資料庫。")
        return

    st.markdown("### 目前點數")
    st.markdown(
        f"""
        <div class="wallet-metrics">
            <div class="wallet-metric">
                <div class="wallet-metric-label">可用點數</div>
                <div class="wallet-metric-value">{summary['balance']:g} P</div>
            </div>
            <div class="wallet-metric">
                <div class="wallet-metric-label">累積獲得</div>
                <div class="wallet-metric-value">{summary['earned']:g} P</div>
            </div>
            <div class="wallet-metric">
                <div class="wallet-metric-label">已兌換</div>
                <div class="wallet-metric-value">{summary['redeemed']:g} P</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.divider()
    st.markdown("### 兌換點數")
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
