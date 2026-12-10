# 公文檔名右鍵（PDF／JPG／PNG 複製公文檔名）

在 Windows 檔案總管對 PDF、JPG、PNG 按右鍵 →「複製公文檔名」，或選取檔案後按 **F8**，程式會辨識台灣公文第一頁，產生建議檔名並複製到剪貼簿：

```text
日期_發文字號_主旨摘要
例：20260114_某市府字第1150000000號_某計畫審查意見
```

複製後會詢問是否把檔案改成這個名稱（預設按鈕是「否」）。副檔名不變；同資料夾已有同名檔時自動加 `(2)`、`(3)`…。

## 運作方式

1. 用 pdfplumber 讀 PDF 文字層，以規則抽出發文日期、發文字號、主旨；乾淨就直接採用，不呼叫 API。
2. 抽不出或摘要不合格 → 把文字送 Claude 濃縮成精簡摘要。
3. 仍失敗、或檔案是掃描檔／JPG／PNG → 把第 1 頁影像送 Claude 辨識。
4. 摘要不得含省略號或點狀殘留，括號必須成對；辨識結果會快取在 `%LOCALAPPDATA%\RightClickDocNumber\cache.json`，同一檔案不重複呼叫 API。

## 需求

- Windows 10／11、Python 3.10 以上（`python` 與 `pythonw` 在 PATH 中）
- Anthropic API 金鑰（每次辨識會呼叫 Claude API 並產生費用，費用由金鑰持有者負擔）

## 安裝

1. clone 或下載本專案到任意資料夾，用 PowerShell 進入該資料夾。
2. 安裝套件（anthropic、pdfplumber、pillow、pywin32）：

   ```powershell
   .\install_dependencies.ps1
   ```

3. 設定 API 金鑰（設定後重開 PowerShell 或重新登入才會生效）：

   ```powershell
   setx ANTHROPIC_API_KEY "你的金鑰"
   ```

   預設模型為 `claude-opus-4-8`，可用環境變數換成其他模型：

   ```powershell
   setx DOCNO_CLAUDE_MODEL "模型名稱"
   ```

4. 安裝右鍵選單與 F8 熱鍵（只寫入目前使用者的登錄與「啟動」資料夾，不需系統管理員）：

   ```powershell
   .\install_context_menu.ps1
   .\install_hotkey.ps1
   ```

   資料夾搬家後，在新位置重跑這兩支腳本即可。

## 公司共用金鑰：辨識中繼服務（選用）

不想讓每位同事各自設定 API 金鑰時，可由管理者在公司內部主機（例如 NAS 的 Docker）架設 [`relay/`](relay/README.md) 中繼服務，金鑰只放在那台主機上。同事端只要執行：

```powershell
.\install_relay_client.ps1 -Url http://<中繼服務位址>:8002
```

之後辨識都會送到公司的中繼服務，不需要、也拿不到金鑰（需連上公司網路或 VPN）。沒有設定時仍用本機 `ANTHROPIC_API_KEY` 直連。部署方式見 [relay/README.md](relay/README.md)。

## 使用

- **F8**：在檔案總管選取一個 PDF／JPG／PNG 後按 F8。只在檔案總管為前景視窗時攔截 F8，其他程式的 F8 不受影響；一次選多個檔只處理第一個。
- **右鍵**：Windows 11 會把自製的右鍵項目收進「顯示其他選項」；按住 Shift 再按右鍵可直接開出完整選單。

## 解除安裝

```powershell
.\uninstall_context_menu.ps1
.\uninstall_hotkey.ps1
```

## 注意

- 辨識結果由 AI 產生，日期與字號偶爾會讀錯（手機翻拍、歪斜、反光時更明顯），改名前請核對。
- 檔案內容會上傳到 Anthropic API 進行辨識，機密或有保密義務的公文請先確認可否使用。
- 檔案正被其他程式開啟時無法改名，但檔名仍會留在剪貼簿。
