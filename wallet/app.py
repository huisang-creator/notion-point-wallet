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
        if not response.ok:
