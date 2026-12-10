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
