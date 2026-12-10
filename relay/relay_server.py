# -*- coding: utf-8 -*-
"""
公文檔名辨識中繼服務。

跑在公司內部一台常駐主機（例如 NAS 的 Docker）上，由它持有 ANTHROPIC_API_KEY；
同事電腦上的 copy_doc_number.py 只把「文字或影像」送來，不接觸金鑰。

- 提示詞、輸出格式、模型都由本服務決定（共用 copy_doc_number.py），
  客戶端無法指定任意提示詞或模型，只能做公文辨識。
- 只用標準函式庫的 HTTP 伺服器，唯一第三方套件是 anthropic。

環境變數：
  ANTHROPIC_API_KEY   必要，公司的 Claude 金鑰
  DOCNO_CLAUDE_MODEL  選用，覆寫預設模型
  RELAY_TOKEN         選用，設了就要求客戶端帶 X-Docname-Token
  RELAY_PORT          選用，預設 8000
  RELAY_RATE_PER_MIN  選用，每個來源位址每分鐘上限，預設 60
  RELAY_MAX_CONCURRENT 選用，同時處理上限，預設 4
"""

import hmac
import json
import os
import sys
import threading
import time
from collections import defaultdict, deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
for p in (HERE, os.path.dirname(HERE)):  # Docker 內與本檔同層；本機開發在上一層
    if os.path.isfile(os.path.join(p, "copy_doc_number.py")):
        sys.path.insert(0, p)
        break
import copy_doc_number as core  # noqa: E402

MAX_BODY = 12 * 1024 * 1024
ALLOWED_MEDIA = ("image/jpeg", "image/png")
TOKEN = os.environ.get("RELAY_TOKEN", "")
RATE_PER_MIN = int(os.environ.get("RELAY_RATE_PER_MIN", "60"))
SLOTS = threading.BoundedSemaphore(int(os.environ.get("RELAY_MAX_CONCURRENT", "4")))

_hits = defaultdict(deque)
_hits_lock = threading.Lock()


def rate_limited(ip):
    now = time.time()
    with _hits_lock:
        q = _hits[ip]
        while q and now - q[0] > 60:
            q.popleft()
        if len(q) >= RATE_PER_MIN:
            return True
        q.append(now)
        return False


def log(msg):
    print(time.strftime("%Y-%m-%d %H:%M:%S"), msg, flush=True)


class Handler(BaseHTTPRequestHandler):
    server_version = "DocnameRelay/1.0"

    def log_message(self, fmt, *args):  # 關掉預設存取記錄，改用自己的簡短記錄
        pass

    def _send(self, code, obj):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/health":
            self._send(200, {"ok": True, "model": core.DEFAULT_MODEL,
                             "key_configured": bool(os.environ.get("ANTHROPIC_API_KEY")),
                             "token_required": bool(TOKEN)})
        else:
            self._send(404, {"error": "not found"})

    def do_POST(self):
        ip = self.client_address[0]
        if self.path != "/v1/recognize":
            return self._send(404, {"error": "not found"})
        if TOKEN and not hmac.compare_digest(self.headers.get("X-Docname-Token", ""), TOKEN):
            log(f"{ip} 401")
            return self._send(401, {"error": "存取碼錯誤或未提供"})
        if rate_limited(ip):
            log(f"{ip} 429")
            return self._send(429, {"error": "請求太頻繁，請稍後再試"})
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = 0
        if length <= 0:
            return self._send(400, {"error": "沒有內容"})
        if length > MAX_BODY:
            return self._send(413, {"error": "檔案太大"})

        try:
            req = json.loads(self.rfile.read(length).decode("utf-8"))
            kind = req["kind"]
            if kind == "text":
                text = str(req.get("text", "")).strip()
                if not text:
                    raise ValueError("text 不可為空")
                content = core.build_content("text", text=text)
                size = len(text)
            elif kind == "image":
                media = req.get("media_type")
                if media not in ALLOWED_MEDIA:
                    raise ValueError("media_type 只接受 image/jpeg、image/png")
                b64 = req.get("image_b64", "")
                if not b64:
                    raise ValueError("image_b64 不可為空")
                content = core.build_content("image", image_b64=b64, media_type=media)
                size = len(b64)
            else:
                raise ValueError("kind 只接受 text、image")
        except (KeyError, ValueError, json.JSONDecodeError) as exc:
            return self._send(400, {"error": f"請求格式錯誤：{exc}"})

        t0 = time.time()
        with SLOTS:
            try:
                data = core.call_claude(content)
            except Exception as exc:  # 不把例外內容（可能含請求細節）原樣回給客戶端
                log(f"{ip} {kind} size={size} 502 {type(exc).__name__}")
                return self._send(502, {"error": "辨識服務暫時失敗，請稍後再試"})
        log(f"{ip} {kind} size={size} 200 {time.time() - t0:.1f}s")
        self._send(200, {"data": data})


def main():
    if not os.environ.get("ANTHROPIC_API_KEY"):
        print("警告：尚未設定 ANTHROPIC_API_KEY，辨識請求都會失敗", file=sys.stderr)
    port = int(os.environ.get("RELAY_PORT", "8000"))
    httpd = ThreadingHTTPServer(("0.0.0.0", port), Handler)
    log(f"relay listening on :{port}, model={core.DEFAULT_MODEL}, token={'on' if TOKEN else 'off'}")
    httpd.serve_forever()


if __name__ == "__main__":
    main()
