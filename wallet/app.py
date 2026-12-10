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
