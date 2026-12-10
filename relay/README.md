# 辨識中繼服務（讓同事共用公司金鑰）

由一台公司內部常駐主機持有 Anthropic API 金鑰；同事電腦上的工具只把文字或影像送到這個服務，**不需要、也拿不到金鑰**。

```text
同事電腦 (copy_doc_number.py) ──HTTP──▶ 中繼服務（持有金鑰）──▶ Anthropic API
```

- 提示詞、輸出格式與模型都由中繼服務決定，客戶端只能做公文辨識。
- 防濫用：單次請求上限約 12 MB、每個來源位址每分鐘 60 次、同時最多處理 4 件；可選用存取碼。
- 只應放在公司內網，不要對外公開。

## 部署（Docker，在專案根目錄執行）

```bash
cp relay/relay.env.example relay/relay.env      # 填入 ANTHROPIC_API_KEY
docker build -f relay/Dockerfile -t docname-relay .
docker run -d --name docname-relay --restart unless-stopped \
  --env-file relay/relay.env -p 8002:8000 docname-relay
```

確認服務正常：

```bash
curl http://<主機位址>:8002/health
# {"ok": true, "model": "...", "key_configured": true, "token_required": false}
```

- 換金鑰：金鑰請用隱藏輸入的方式寫入（例如 `relay\set_key.ps1 -Path <relay.env 路徑>`），不要用編輯器貼上，也不要讓金鑰出現在畫面或對話裡。Docker 只在**建立容器時**讀取 `relay.env`，所以改完要 `docker rm -f docname-relay` 後重新 `docker run`；只 `docker restart` 不會讀到新內容。
- 看記錄：`docker logs -f docname-relay`（只記來源位址、種類、大小、耗時，不記內容與金鑰）。
- 更新程式：重新 `docker build`，再 `docker rm -f docname-relay` 後重跑上面的 `docker run`。

## 同事端設定

在同事電腦的專案資料夾執行（位址與存取碼由管理者提供）：

```powershell
.\install_relay_client.ps1 -Url http://<主機位址>:8002
# 若中繼服務有設存取碼：  -Token 存取碼
```

設定寫入 `%LOCALAPPDATA%\RightClickDocNumber\config.json`；也可改用環境變數
`DOCNO_RELAY_URL`、`DOCNO_RELAY_TOKEN`（環境變數優先）。
沒設定中繼位址時，工具仍會用本機的 `ANTHROPIC_API_KEY` 直連 Anthropic。
