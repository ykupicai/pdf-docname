# 公文檔名右鍵_pdf-docname — 交接文件

## 用途
在檔案總管對 PDF 按右鍵 →「複製公文檔名」，讀 PDF 第一頁，以 Claude 視覺辨識產生建議檔名 `日期_發文字號_主旨摘要`，複製到剪貼簿，並詢問是否改名（見下方各節）。

## 來源與測試注意
- 2026-07 以 Codex 初版建立，2026-11 搬到本資料夾並以 Claude Code 維護。
- 從 Claude Code 啟動的子程序可能讀不到 `ANTHROPIC_API_KEY`（會跳「尚未設定」）；在 Claude 裡測試前先從使用者層級的環境變數載入，實際右鍵使用時不受影響。
- 快取：`%LOCALAPPDATA%\RightClickDocNumber\cache.json`，以「路徑|大小|修改時間」當 key，同一個檔案第二次按右鍵就不會再呼叫 API。

## 檔案
- `copy_doc_number.py`：主程式（pdfplumber 讀 PDF → Claude 辨識 → 剪貼簿）。
- `run_copy_doc_number.ps1`：右鍵呼叫入口，以相對路徑找 py，優先用 `pythonw.exe`。
- `install_context_menu.ps1` / `uninstall_context_menu.ps1`：寫入／移除 `HKCU\Software\Classes\SystemFileAssociations\.pdf\shell\CopyOfficialDocNumber`（不需系統管理員）。
- `install_dependencies.ps1`、`requirements.txt`：anthropic、pdfplumber、pillow（裝在系統 Python，勿裝進 QGIS Python）。

## 辨識流程
1. pdfplumber 讀前 2 頁文字 → 本機正則抽「發文日期／發文字號／主旨」。
2. 失敗且有文字 → 文字送 Claude。
3. 仍失敗（或完全沒文字）→ 第 1 頁轉 PNG 送 Claude 影像辨識。
- 2026-11-23 加入第 3 步的「文字失敗後改看影像」：某份會議紀錄第 1 頁是掃描影像、第 2 頁文字層字型對應壞掉成亂碼，舊版只要有文字就不看影像而失敗；修正後改看影像即可正確辨識。
- 2026-11-23 摘要禁止「...」等不確定符號：公文版面的裝訂線在文字層變成單獨的點，夾進主旨／開會事由，舊版本機擷取直接把它與「開會時間」一起接進檔名（例：`…某某大會」...開會時間`），長主旨也被硬切成括號不成對。現行規則：
  - 先清掉點狀殘留，開會事由截到「開會時間／地點／主持人…」之前。
  - `is_clean_summary`：不得含 `.．。…‥·⋯`、括號必須成對；本機擷取另限 20 字內，不合格就交給 Claude 濃縮（Claude 結果限 30 字內）。
  - 舊快取若不合格會自動重新辨識。

## 圖片（JPG／JPEG／PNG）
- 2026-11-25 新增：右鍵登錄掛在 `.pdf .jpg .jpeg .png` 四種副檔名（install／uninstall 腳本一起處理）。
- 圖片沒有文字層，直接走影像辨識：依 EXIF 轉正（手機直拍）、透明底補白、長邊縮到 2000px、轉 JPEG 上傳。
- 實測：同一份公文轉成 JPG、PNG 與原 PDF 三者的日期與字號一致；摘要措辭每次略有差異（AI 濃縮，屬正常）。

## F8 熱鍵（2026-11-25）
- 起因：Win11 新右鍵選單第一層只放有簽章套件的程式，自製腳本一律被收進「顯示其他選項」；使用者選擇改用熱鍵 F8（不做 MSIX 稀疏套件、不改回經典選單）。
- `hotkey_daemon.py`：低階鍵盤 hook，只在前景是檔案總管（CabinetWClass）且沒按修飾鍵時吞掉 F8，其他程式的 F8 照常；以 Shell.Application 取目前分頁（可見的 ShellTabWindowClass 對 IShellBrowser.GetWindow）的選取檔，交給 `copy_doc_number.py`。具名 mutex 防重複啟動；缺 `ANTHROPIC_API_KEY` 時從 HKCU\Environment 補。需要 pywin32。
- 安裝：`install_hotkey.ps1` 在「啟動」資料夾建 `CopyOfficialDocNumberHotkey.lnk`（pythonw 執行）並立即啟動；`uninstall_hotkey.ps1` 移除捷徑並結束程序。
- 限制：桌面上的檔案不支援（只認檔案總管視窗）；選多個檔只處理第一個。
- 測試注意：`explorer /select,路徑` 不一定真的選取檔案，自動化測試改用 `Document.SelectItem`。
- 右鍵選單仍保留（在「顯示其他選項」或 Shift+右鍵裡）。

## 複製後詢問改名（2026-11-25）
- 使用者選擇「F8 後問要不要改名」（不另設 Shift+F8）。右鍵與 F8 共用 `copy_doc_number.py`，兩邊行為一致。
- 流程：辨識 → 複製到剪貼簿 → 是／否視窗（預設按鈕停在「否」，避免誤按 Enter 就改名）→ 選「是」才改名。
- 改名保留副檔名；同資料夾已有同名檔時加 `(2)`、`(3)`；檔名已經是建議名稱就只提示不詢問。改名失敗（檔案被開啟、無權限）會提示，剪貼簿仍保留檔名。
- 改名後的新路徑也寫進快取。
- CLI：`--rename ask|yes|no`（預設 ask）；`--quiet` 時 ask 視同 no。測試用 `--quiet --rename yes`。

## 辨識中繼服務（2026-12-10，讓同事共用公司金鑰）
- 公開 repo 不能放金鑰；仿照報帳機器人的做法：金鑰只放公司內部主機上的容器，同事端不接觸金鑰。
- `relay/relay_server.py`（標準函式庫 HTTP 伺服器，只依賴 anthropic）：`POST /v1/recognize`（kind=text|image）、`GET /health`。提示詞、輸出格式、模型由伺服器端決定（直接 import `copy_doc_number.py`，單一來源）；限制：請求 ≤12MB、每來源位址 60 次／分、同時 4 件、可選 `RELAY_TOKEN` 存取碼。記錄只含來源位址、種類、大小、耗時。
- 客戶端 `copy_doc_number.py`：`recognize()` 有中繼網址就走 `call_relay()`（urllib，不需 anthropic），否則 `call_claude()` 直連（含過載／限流退避重試）。中繼網址來源：環境變數 `DOCNO_RELAY_URL`／`DOCNO_RELAY_TOKEN`，其次 `%LOCALAPPDATA%\RightClickDocNumber\config.json`（`install_relay_client.ps1` 寫入）。
- 測試（2026-12-10，本機起中繼＋客戶端不帶金鑰）：PNG、掃描 PDF、文字、錯誤請求(400)、404、中繼未開（友善提示）、存取碼錯(401)／對，全數通過；未設中繼時直連仍正常。
- 內部部署細節（主機位址、金鑰名稱、實際指令）不進版控，見本機 `LOCAL_NOTES.md`。

## 設定
- 環境變數 `ANTHROPIC_API_KEY`（直連模式必要）、`DOCNO_CLAUDE_MODEL`（選用，覆寫模型；中繼模式由伺服器端設定）。

## 維護
- 資料夾若再搬家：在新位置執行 `install_context_menu.ps1` 即會改寫登錄路徑。
