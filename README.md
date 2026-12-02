# PCC Static JSON API（GitHub Actions + GitHub Pages 零成本方案）

這是一套 **100% 託管在 GitHub** 的政府電子採購網靜態 JSON API 專案（做法 A + 路線 3 可抽換資料源架構），不需要租任何伺服器、沒有免費方案休眠問題：

```text
可抽換上游資料源 (ProcurementSource)
  ├─ [目前預設] OpenFunSource  ──▶ https://pcc-api.openfun.app
  └─ [未來備援] PccDirectSource ─▶ https://web.pcc.gov.tw
        │
        ▼  GitHub Actions（每個工作日 20:10 自動執行 scripts/build_api.py）
  產生靜態 JSON 並提交至 docs/api/
        │
        ▼  GitHub Pages（免費全球 CDN，HTTPS，支援 CORS）
  提供對外 JSON API 網址 + 網頁資料瀏覽器（docs/index.html）
```

---

## 3 步驟部署到你自己的 GitHub

1. **在 GitHub 建立一個新的公開儲存庫**（例如 `pcc-static-api`，不要勾選初始化 README）。
2. **將本專案推上去**：

   ```powershell
   cd C:\Users\User\.gemini\antigravity\scratch\pcc-static-api
   git remote add origin https://github.com/<你的帳號>/pcc-static-api.git
   git push -u origin main
   ```

3. **開啟 GitHub Pages 與手動試跑一次**：
   - 到 Repo 的 **Settings → Pages**：
     - **Source** 選 `Deploy from a branch`
     - **Branch** 選 `main`，資料夾選 `/docs`，按 **Save**
   - 到 Repo 的 **Actions → Update Static PCC JSON API → Run workflow** 手動觸發第一次資料建置。
   - 完成後打開你的專屬 API 首頁與瀏覽器：
     `https://<你的帳號>.github.io/pcc-static-api/`

---

## 提供的靜態 API 端點

假設你的 GitHub Pages 網址為 `https://<你的帳號>.github.io/pcc-static-api`：

| 端點 | 說明 |
|---|---|
| `/api/latest.json` | 最新一個工作日的標案資料 |
| `/api/index.json` | 所有已收錄的日期清單與各日筆數 |
| `/api/stats.json` | 收錄天數、總標案筆數與各區域統計 |
| `/api/listbydate/YYYYMMDD.json` | 指定日期的標案清單（例如 `/api/listbydate/20261202.json`） |

### `curl` 呼叫範例

```bash
curl "https://<你的帳號>.github.io/pcc-static-api/api/latest.json"
curl "https://<你的帳號>.github.io/pcc-static-api/api/listbydate/20261202.json"
```

---

## 選用設定（GitHub Repository Variables）

你可以到 Repo 的 **Settings → Secrets and variables → Actions → Variables** 新增以下變數自訂行為：

| 變數名稱 | 說明 | 預設值 |
|---|---|---|
| `SYNC_KEYWORDS` | 只保留標題包含指定關鍵字的標案（逗號分隔，例如 `測繪,空間資訊,光達,點雲`；留空表示收錄當日所有決標公告） | 空 |
| `FETCH_DETAILS` | 是否於建置 JSON 時一併抓明細並補上 `unit_name`、`region`、`price`（設 `SYNC_KEYWORDS` 時會自動開啟；全量不建議開以免請求過多） | 依 `SYNC_KEYWORDS` 自動決定 |
| `DATA_SOURCE` | 主資料源（`openfun` 或 `pcc_direct`） | `openfun` |
| `FALLBACK_DATA_SOURCE` | 備援資料源（主資料源失敗時自動切換） | 空 |

---

## 如何讓 `daily_bid` 改用這個 GitHub API？

只需要將 `daily_bid/crawler.py` 的 `fetch_data_for_date()` 網址改成你自己的 GitHub Pages 網址（例如）：

```python
url = f"https://<你的帳號>.github.io/pcc-static-api/api/listbydate/{date}.json"
```

因為輸出結構保留了 `records`、`brief.type`、`brief.title` 與 `tender_api_url`（若開啟 `FETCH_DETAILS=true` 還直接內含 `unit_name`、`region`、`price`、`url`），下游幾乎不用大幅修改即可對接。

---

## 未來如何切換成直爬 `web.pcc.gov.tw`？（路線 3 優勢）

1. 實作 `scripts/sources/pcc_direct.py` 中的 `list_by_date()` 與 `get_tender_detail()`。
2. 到 GitHub Repo Variables 將 `DATA_SOURCE` 改為 `pcc_direct`（並可設 `FALLBACK_DATA_SOURCE=openfun`）。
3. 下游呼叫 `https://<你的帳號>.github.io/pcc-static-api/api/...` 的所有程式**一行都不用改**。
