import math
from typing import Any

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

# Your Notion database configuration.
EXERCISE_DATABASE_ID = "432aedf75b7480a8a1e6e10389d276e4"
WALLET_DATABASE_ID = "048aedf75b7482368994815762fdc8fd"
EXERCISE_POINTS_PROPERTY = "點數"
WALLET_TITLE_PROPERTY = "名稱"
WALLET_TITLE_VALUE = "我的點數"
WALLET_REDEEMED_PROPERTY = "已兌換點數"


def get_notion_token() -> str:
    try:
        token = str(st.secrets.get("NOTION_TOKEN", "")).strip()
    except Exception:
        token = ""
    if not token:
        raise RuntimeError(
            "尚未設定 NOTION_TOKEN。請到 Streamlit App → Settings → Secrets 設定。"
        )
    return token


def notion_headers() -> dict[str, str]:
    return {
        "Authorization": f"Bearer {get_notion_token()}",
        "Notion-Version": NOTION_VERSION,
        "Content-Type": "application/json",
    }


def notion_request(
    path: str,
    method: str = "GET",
    payload: dict[str, Any] | None = None,
) -> dict[str, Any]:
    response = requests.request(
        method=method,
        url=f"{NOTION_API_BASE}{path}",
        headers=notion_headers(),
        json=payload,
        timeout=30,
    )
    try:
        data = response.json()
    except ValueError:
        data = {}

    if response.status_code >= 400:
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
    return str(sources[0]["id"])


def query_all_rows(
    data_source_id: str,
    property_names: list[str],
    body: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    cursor: str | None = None
    
        while True:
        params = [("filter_properties", name) for name in property_names]
        payload: dict[str, Any] = {"page_size": 100}
        if body:
            payload.update(body)
        if cursor:
            payload["start_cursor"] = cursor

        response = requests.post(
            f"{NOTION_API_BASE}/data_sources/{data_source_id}/query",
            headers=notion_headers(),
            params=params,
            json=payload,
            timeout=30,
        )
        try:
            data = response.json()
        except ValueError:
            data = {}

        if response.status_code >= 400:
            message = data.get("message") or data.get("code") or f"HTTP {response.status_code}"
            raise RuntimeError(f"讀取 Notion 資料庫失敗：{message}")

        rows.extend(data.get("results", []))
        if not data.get("has_more"):
            break
        cursor = data.get("next_cursor")
        if not cursor:
            break

    return rows


def number_from_property(prop: dict[str, Any] | None, name: str) -> float:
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
            return sum(
                number_from_property(item, name)
                for item in rollup.get("array", [])
            )

    raise RuntimeError(
        f"Notion 欄位「{name}」必須是數字、數字 Formula 或 Rollup。"
    )


def get_earned_points() -> float:
    source_id = get_data_source_id(EXERCISE_DATABASE_ID, "運動紀錄")
    rows = query_all_rows(source_id, [EXERCISE_POINTS_PROPERTY])
    total = 0.0

    for row in rows:
        properties = row.get("properties", {})
        point_property = properties.get(EXERCISE_POINTS_PROPERTY)
        total += number_from_property(point_property, EXERCISE_POINTS_PROPERTY)

    return round(total, 2)


def get_wallet_page() -> tuple[str, float]:
    source_id = get_data_source_id(WALLET_DATABASE_ID, "點數總覽")
    title_filter = {
        "filter": {
            "property": WALLET_TITLE_PROPERTY,
            "title": {"equals": WALLET_TITLE_VALUE},
        }
    }
    rows = query_all_rows(
        source_id,
        [WALLET_TITLE_PROPERTY, WALLET_REDEEMED_PROPERTY],
        title_filter,
    )

    if not rows:
        raise RuntimeError(f"在點數總覽找不到「{WALLET_TITLE_VALUE}」頁面。")
    if len(rows) > 1:
        raise RuntimeError(
            f"點數總覽中有多筆「{WALLET_TITLE_VALUE}」，請保留唯一一筆。"
        )

    page = rows[0]
    properties = page.get("properties", {})
    redeemed_property = properties.get(WALLET_REDEEMED_PROPERTY)
    redeemed = number_from_property(redeemed_property, WALLET_REDEEMED_PROPERTY)
    return str(page["id"]), round(redeemed, 2)


def get_summary() -> dict[str, float | str]:
    earned = get_earned_points()
    wallet_page_id, redeemed = get_wallet_page()
    balance = round(earned - redeemed, 2)
    return {
        "page_id": wallet_page_id,
        "earned": earned,
        "redeemed": redeemed,
        "balance": balance,
    }


def redeem_points(amount: int) -> dict[str, float]:
    if amount <= 0:
        raise ValueError("請輸入大於 0 的整數。")

    # Re-read Notion immediately before updating the redeemed total.
    summary = get_summary()
    current_balance = float(summary["balance"])
    if amount > current_balance:
        raise ValueError(f"點數不足，目前可用點數為 {current_balance:g} 點。")

    new_redeemed = round(float(summary["redeemed"]) + amount, 2)
    notion_request(
        f"/pages/{summary['page_id']}",
        method="PATCH",
        payload={
            "properties": {
                WALLET_REDEEMED_PROPERTY: {"number": new_redeemed}
            }
        },
    )

    return {
        "earned": float(summary["earned"]),
        "redeemed": new_redeemed,
        "balance": round(float(summary["earned"]) - new_redeemed, 2),
    }


def apply_styles() -> None:
    st.markdown(
        """
        <style>
        :root, html, body {
            background: #111214 !important;
            color-scheme: dark !important;
            margin: 0 !important;
            padding: 0 !important;
        }
        .stApp,
        [data-testid="stAppViewContainer"],
        [data-testid="stMain"],
        [data-testid="stMainBlockContainer"],
        section.main,
        .main {
            background: #111214 !important;
            color: #f4f4f5 !important;
            border: 0 !important;
            outline: 0 !important;
            box-shadow: none !important;
        }
        .block-container {
            max-width: none !important;
            width: 100% !important;
            padding: 0.45rem 0.55rem 0.65rem !important;
            margin: 0 !important;
        }
                [data-testid="stMetric"] {
            background: #202124 !important;
            border: 1px solid #303238 !important;
            border-radius: 11px !important;
            padding: 8px 10px !important;
            min-height: 68px !important;
            margin: 0 !important;
            box-shadow: none !important;
        }
        [data-testid="stMetricLabel"] {
            color: #d4d4d8 !important;
            font-size: 0.76rem !important;
        }
        [data-testid="stMetricValue"] {
            color: #a3e6bd !important;
            font-size: clamp(1.15rem, 2vw, 1.55rem) !important;
            line-height: 1.15 !important;
        }
        [data-testid="stMetricDelta"] { display: none !important; }
        .wallet-section-label {
            color: #f4f4f5;
            font-size: 1rem;
            font-weight: 700;
            margin: 0.85rem 0 0.15rem;
        }
        div.stButton > button,
        div.stFormSubmitButton > button {
            border-radius: 9px !important;
            min-height: 40px !important;
            font-weight: 700 !important;
        }
        div[data-baseweb="input"] input {
            background: #202124 !important;
        }
        header,
        [data-testid="stHeader"],
        [data-testid="stToolbar"],
        [data-testid="stDecoration"],
        [data-testid="stStatusWidget"],
        [data-testid="stFooter"],
        footer,
        #MainMenu {
            display: none !important;
            visibility: hidden !important;
            height: 0 !important;
        }
        [data-testid="stBottom"],
        [data-testid="stAppViewBlockContainer"] {
            background: #111214 !important;
            border: 0 !important;
            box-shadow: none !important;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def main() -> None:
    apply_styles()

    try:
        summary = get_summary()
    except Exception as exc:
        st.error(str(exc))
        st.caption(
            "請確認 Streamlit Secrets 已設定 NOTION_TOKEN，並且 Integration 已連接運動紀錄及點數總覽資料庫。"
        )
        return

    # Compact three-column point summary.
    col_balance, col_earned, col_redeemed = st.columns(3, gap="small")
    col_balance.metric("可用點數", f"{summary['balance']:g} P")
    col_earned.metric("累積獲得", f"{summary['earned']:g} P")
    col_redeemed.metric("已兌換", f"{summary['redeemed']:g} P")

    st.markdown(
        '<div class="wallet-section-label">兌換點數</div>',
        unsafe_allow_html=True,
    )
    st.caption("輸入要扣除的點數，按 Enter 或點擊兌換。")

    available_points = max(0, math.floor(float(summary["balance"])))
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
        submitted = st.form_submit_button(
            "確認兌換 ↵",
            use_container_width=True,
        )

    if submitted:
        try:
            result = redeem_points(int(amount))
            st.success(f"兌換成功！已扣除 {int(amount)} 點。")
            st.caption(f"目前剩餘 {result['balance']:g} 點。")
            st.rerun()
        except Exception as exc:
            st.error(str(exc))


if __name__ == "__main__":
    main()
