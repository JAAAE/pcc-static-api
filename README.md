# PCC Static JSON API（100% 自建直爬 `web.pcc.gov.tw` ＋ GitHub Pages 靜態 API）

這是一套**完全不依賴第三方 API（如 `pcc-api.openfun.app`）**、100% 自建的政府電子採購網資料爬蟲與靜態 JSON API：

```text
政府電子採購網 (https://web.pcc.gov.tw/)
  ├─ 刊登公報每日清單：/prkms/tender/common/noticeDate/readPublish
  ├─ 不刊公報每日清單：/prkms/tender/common/noticeDate/readUnPublish
  └─ 標案明細頁面解析：redirectPublic / urlSelector
        │
        ▼  GitHub Actions（每個工作日 20:10 自動執行 scripts/build_api.py）
  自行解析 HTML 並產生結構化靜態 JSON ──▶ docs/api/
        │
        ▼  GitHub Pages（免費全球 CDN、HTTPS、支援 CORS）
  提供對外 JSON API 網址 + 網頁資料瀏覽器（docs/index.html）
```

> 爬蟲端點與 HTML 解析設計參考自開源專案 [ronnywang/pcc.g0v.ronny.tw](https://github.com/ronnywang/pcc.g0v.ronny.tw)，以純 Python（`requests` + `BeautifulSoup`）重新實作，不呼叫任何第三方 API。

---

## 3 步驟上線使用

1. **將專案推送到 GitHub**（已完成可略過）。
2. **開啟 GitHub Pages**：
   - 到 Repo 的 **Settings → Pages**
   - **Source** 選 `Deploy from a branch`，**Branch** 選 `main`、資料夾選 `/docs`，按 **Save**。
3. **執行爬蟲產出資料**：
   - 到 Repo 的 **Actions → Update Static PCC JSON API → Run workflow**
   - 若要重新用直爬程式覆蓋舊資料，勾選 `force: true` 再按 **Run workflow**。
   - 完成後打開 `https://<你的帳號>.github.io/pcc-static-api/` 即可瀏覽。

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
| `FETCH_DETAILS` | 是否於建置 JSON 時一併抓明細頁並補上 `unit_id`、`region`、`price`（設 `SYNC_KEYWORDS` 時會自動開啟；全量每日數百上千筆建議維持關閉以免請求過多觸發官方限流） | 依 `SYNC_KEYWORDS` 自動決定 |

---

## 注意事項

- 本爬蟲嚴格遵守「禮貌間隔（`1.0～2.0` 秒隨機延遲）」且**不包含任何破解或繞過驗證碼機制**。
- 若抓取明細頁時觸發政府採購網的流量防護（例如 `Web Page Blocked` 或驗證頁面），程式會立即停止抓取後續明細，但仍會安全保留已取得的每日清單與標案原始連結（`url`）。

---

## 如何讓 `daily_bid` 改用這套自建 API？

在 `daily_bid/crawler.py` 中，將原本呼叫第三方 API 的網址改為你自己的 GitHub Pages 網址即可：

```python
url = f"https://<你的帳號>.github.io/pcc-static-api/api/listbydate/{date}.json"
```

---

## 本機開發與測試

```bash
pip install -r requirements.txt
python -m pytest -v
python scripts/build_api.py --date 20261201 --keywords 測繪 --fetch-details --force
```
