# Notion 個人點數錢包（Python 版）

本專案使用 Python + Streamlit，讀取 Notion「運動紀錄」的「點數」欄位，並更新「點數總覽」中標題為「我的點數」頁面的「已兌換點數」欄位。

## 已預填的資料庫設定

- 運動紀錄 Database ID：`432aedf75b7480a8a1e6e10389d276e4`
- 點數總覽 Database ID：`048aedf75b7482368994815762fdc8fd`
- 活動點數欄位：`點數`
- 點數總覽標題欄位：`名稱`
- 點數總覽頁面標題：`我的點數`
- 累積兌換欄位：`已兌換點數`

請確認「已兌換點數」是可編輯的 Number 欄位，而不是 Formula 或 Rollup。

## 本機執行（Windows）

1. 安裝 Python 3.10 或更新版本。
2. 在本資料夾空白處按住 Shift 並按滑鼠右鍵，選擇「在此處開啟 PowerShell 視窗」；或在檔案總管網址列輸入 `powershell`。
3. 執行：

   ```powershell
   py -m pip install -r requirements.txt
   ```

4. 在 `.streamlit` 資料夾中，將 `secrets.toml.example` 複製並改名為 `secrets.toml`。
5. 編輯 `secrets.toml`，填入自己的 Notion Integration Secret 和錢包密碼。不要把這個檔案傳給別人或上傳 GitHub。
6. 執行：

   ```powershell
   py -m streamlit run app.py
   ```

7. 瀏覽器會開啟本機錢包頁面，通常是 `http://localhost:8501`。

## 部署到 Streamlit Community Cloud

1. 建立 GitHub 帳號及一個新的 repository。
2. 上傳 `app.py`、`requirements.txt` 和 `.gitignore`。不要上傳 `.streamlit/secrets.toml`。
3. 到 https://share.streamlit.io/ 登入並選擇該 repository，入口檔案選 `app.py`。
4. 在部署時的 Advanced settings / Secrets 貼上：

   ```toml
   NOTION_TOKEN = "你的 Notion Integration Secret"
   APP_PASSWORD = "你設定的錢包密碼"
   ```

5. 部署完成後，先在 Streamlit 網址測試，再把網址貼到 Notion，選擇 Embed。

Streamlit Community Cloud 的公開應用可用於 Notion 嵌入。因為 app 本身會公開可連線，請保留密碼驗證並使用強密碼。不要把 Integration Secret 放進程式碼或 GitHub。

## Notion 權限

請將 Notion Integration 連接到兩個資料庫：

- `運動紀錄`
- `點數總覽`

Integration 必須有讀取內容及更新內容的權限。

## 扣點邏輯

- 累積獲得 = 運動紀錄所有資料列「點數」加總。
- 已兌換 = 「我的點數」頁面「已兌換點數」欄位。
- 可用點數 = 累積獲得 − 已兌換。
- 扣點時會重新讀取最新餘額，再更新「已兌換點數」。
- 不建立每筆兌換紀錄。

注意：Notion 的數字欄位更新不是原子增量操作。請只在單一瀏覽器／裝置使用錢包，不要同時在多個分頁或裝置扣點。若網路逾時，先重新整理餘額再決定是否重試。
