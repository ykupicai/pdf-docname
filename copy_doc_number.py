# -*- coding: utf-8 -*-
"""
Copy the suggested official-document file name from a PDF.

This right-click helper follows the scan watcher naming rule:
date_doc-number_subject-summary.
"""

import argparse
import base64
import ctypes
import io
import json
import os
import re
import sys
import traceback


DEFAULT_MODEL = os.environ.get("DOCNO_CLAUDE_MODEL", "claude-opus-4-8")
RENDER_DPI = int(os.environ.get("DOCNO_RENDER_DPI", "150"))
SUBJECT_HARD_CAP = 30
ILLEGAL_CHARS = '\\/:*?"<>|'
CACHE_DIR = os.path.join(
    os.environ.get("LOCALAPPDATA", os.path.expanduser("~")),
    "RightClickDocNumber",
)
CACHE_FILE = os.path.join(CACHE_DIR, "cache.json")

RESULT_SCHEMA = {
    "type": "object",
    "properties": {
        "date": {
            "type": "string",
            "description": "發文日期換算西元後的 YYYYMMDD，例如民國115年1月14日 -> 20260114",
        },
        "doc_number": {
            "type": "string",
            "description": "完整發文字號，例如 某市府字第1150000000號",
        },
        "subject_summary": {
            "type": "string",
            "description": (
                "像檔案標題一樣的精簡摘要，抓主旨最關鍵的事項即可，"
                "通常 6-14 字、整體不超過 20 字，不要照抄主旨全文。"
                "若為開會通知單，務必以開會通知單結尾。"
            ),
        },
        "confident": {
            "type": "boolean",
            "description": "三個欄位是否都能清楚辨識。若任一欄位看不清楚或不確定，填 false。",
        },
    },
    "required": ["date", "doc_number", "subject_summary", "confident"],
    "additionalProperties": False,
}

PROMPT = (
    "這是一份台灣政府公文的掃描影像（第一頁）。請辨識以下三個欄位並回傳：\n"
    "1. date：公文上的『發文日期』，民國年請加 1911 換算成西元，組成 YYYYMMDD 八碼。\n"
    "2. doc_number：公文上的『發文字號』，請完整保留（含字別與號碼，例如 某市府字第1150000000號）。\n"
    "3. subject_summary：把『主旨』或『開會事由』濃縮成『像檔案標題一樣的精簡摘要』，"
    "抓最關鍵的事項即可，通常 6-14 字，整體務必不超過 20 字，不要照抄主旨全文。\n"
    "   摘要必須是完整詞句：不可出現『...』『…』等省略號，括號若使用必須成對，不可截斷在半途。\n"
    "   若會超過字數，請優先捨棄機關名稱、計畫名稱等前綴，只保留最關鍵字眼。\n"
    "   參考精簡風格：『某園區計畫交通審查意見』『交通計畫回復』『第2次專案小組會議開會通知單』。\n"
    "   若文件是『開會通知單』，請點出會議名稱重點並務必以『開會通知單』四字結尾。\n"
    "若任一欄位無法清楚判讀，confident 請填 false。"
)


def message_box(title, body):
    try:
        ctypes.windll.user32.MessageBoxW(None, body, title, 0x40)
    except Exception:
        pass


def ask_yes_no(title, body):
    """MB_YESNO | MB_ICONQUESTION | MB_DEFBUTTON2（預設停在「否」，避免誤按 Enter 就改名）。"""
    try:
        return ctypes.windll.user32.MessageBoxW(None, body, title, 0x4 | 0x20 | 0x100) == 6
    except Exception:
        return False


def fail(body, quiet=False):
    if not quiet:
        message_box("複製公文檔名", body)
    return 1


def unique_target(folder, stem, ext, current_path):
    """同資料夾已有同名檔時依序加 (2)、(3)…；若就是檔案本身則直接回傳。"""
    candidate = os.path.join(folder, stem + ext)
    n = 2
    while os.path.exists(candidate) and os.path.normcase(candidate) != os.path.normcase(current_path):
        candidate = os.path.join(folder, f"{stem}({n}){ext}")
        n += 1
    return candidate


def deliver(file_path, name, cache, quiet=False, rename=None):
    """複製檔名後詢問是否改名。rename=True/False 可略過詢問（供測試／批次）。"""
    copy_to_clipboard(name)
    folder, base = os.path.split(file_path)
    stem, ext = os.path.splitext(base)
    if stem == name:
        if not quiet:
            message_box("複製公文檔名", "已複製：\n" + name + "\n\n（檔名已經是這個名稱）")
        return 0

    if rename is None:
        rename = (not quiet) and ask_yes_no(
            "複製公文檔名",
            "已複製：\n" + name + "\n\n要把檔案改名為這個名稱嗎？\n\n原檔名：" + base,
        )
    if not rename:
        return 0

    target = unique_target(folder, name, ext, file_path)
    try:
        os.rename(file_path, target)
    except OSError as exc:
        return fail("已複製檔名，但改名失敗（檔案可能正被開啟或沒有權限）：\n" + str(exc), quiet)

    # 新路徑也寫進快取，之後對改名後的檔案再按一次不必重新辨識
    try:
        st = os.stat(target)
        cache[f"{os.path.abspath(target)}|{st.st_size}|{int(st.st_mtime)}"] = name
        save_cache(cache)
    except OSError:
        pass
    if not quiet:
        message_box("複製公文檔名", "已改名為：\n" + os.path.basename(target))
    return 0


def copy_to_clipboard(text):
    """Write Unicode text directly to the Windows clipboard."""
    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    CF_UNICODETEXT = 13
    GMEM_MOVEABLE = 0x0002

    kernel32.GlobalAlloc.argtypes = [ctypes.c_uint, ctypes.c_size_t]
    kernel32.GlobalAlloc.restype = ctypes.c_void_p
    kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
    kernel32.GlobalUnlock.restype = ctypes.c_bool
    kernel32.GlobalFree.argtypes = [ctypes.c_void_p]
    user32.SetClipboardData.argtypes = [ctypes.c_uint, ctypes.c_void_p]
    user32.SetClipboardData.restype = ctypes.c_void_p

    data = (text + "\0").encode("utf-16le")
    handle = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(data))
    if not handle:
        raise RuntimeError("無法配置剪貼簿記憶體")

    locked = kernel32.GlobalLock(handle)
    if not locked:
        kernel32.GlobalFree(handle)
        raise RuntimeError("無法鎖定剪貼簿記憶體")

    ctypes.memmove(locked, data, len(data))
    kernel32.GlobalUnlock(handle)

    if not user32.OpenClipboard(None):
        kernel32.GlobalFree(handle)
        raise RuntimeError("無法開啟剪貼簿")

    try:
        user32.EmptyClipboard()
        if not user32.SetClipboardData(CF_UNICODETEXT, handle):
            kernel32.GlobalFree(handle)
            raise RuntimeError("無法寫入剪貼簿")
        handle = None
    finally:
        user32.CloseClipboard()


def sanitize_filename_part(value):
    value = value or ""
    for ch in ILLEGAL_CHARS:
        value = value.replace(ch, "")
    value = value.replace("\n", " ").replace("\r", " ").strip()
    value = re.sub(r"\s+", "", value)
    return value


def file_cache_key(pdf_path):
    try:
        st = os.stat(pdf_path)
        return f"{os.path.abspath(pdf_path)}|{st.st_size}|{int(st.st_mtime)}"
    except OSError:
        return os.path.abspath(pdf_path)


def load_cache():
    try:
        with open(CACHE_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def save_cache(cache):
    try:
        os.makedirs(CACHE_DIR, exist_ok=True)
        # Keep the cache small; old entries are harmless to drop.
        if len(cache) > 300:
            cache = dict(list(cache.items())[-200:])
        tmp = CACHE_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(cache, f, ensure_ascii=False, indent=2)
        os.replace(tmp, CACHE_FILE)
    except Exception:
        pass


def build_name(info):
    date = sanitize_filename_part(info.get("date", ""))
    doc_number = sanitize_filename_part(info.get("doc_number", ""))
    summary = sanitize_filename_part(strip_dot_artifacts(info.get("subject_summary", "")))
    if len(summary) > SUBJECT_HARD_CAP:
        summary = summary[:SUBJECT_HARD_CAP]
    # 截斷或殘留符號的摘要不採用，讓呼叫端改走下一種辨識方式
    if not is_clean_summary(summary):
        return ""
    if not (date and doc_number and summary):
        return ""
    return f"{date}_{doc_number}_{summary}"


def extract_pdf_text(pdf_path):
    try:
        import pdfplumber
    except Exception:
        return ""

    chunks = []
    try:
        with pdfplumber.open(pdf_path) as pdf:
            for page in pdf.pages[:2]:
                chunks.append(page.extract_text() or "")
    except Exception:
        return ""
    return "\n".join(chunks).strip()


def normalize_text(text):
    text = (text or "").replace("\u3000", " ")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{2,}", "\n", text)
    return text.strip()


def roc_to_yyyymmdd(text):
    m = re.search(r"(\d{2,3})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日", text)
    if not m:
        return ""
    year = int(m.group(1)) + 1911
    month = int(m.group(2))
    day = int(m.group(3))
    return f"{year:04d}{month:02d}{day:02d}"


SUMMARY_SOFT_CAP = 20
# 公文版面的裝訂線（直排「裝…訂…線」）在文字層會變成一串單獨的點，
# 夾在主旨或開會事由中間，必須先清掉。
DOT_ARTIFACT_RE = re.compile(r"[.．。…‥·⋯]{2,}|^\s*[.．。…‥·⋯]\s*", re.M)
MEETING_FIELD_RE = re.compile(r"(開會時間|開會地點|主持人|聯絡人|出席者|列席者|備註)[：:]")
BRACKET_PAIRS = [("「", "」"), ("『", "』"), ("（", "）"), ("(", ")"), ("〈", "〉"), ("《", "》")]


def strip_dot_artifacts(text):
    text = DOT_ARTIFACT_RE.sub("", text or "")
    # 單獨一個點夾在中文字之間（例如「計.畫」）也屬裝訂線殘留
    return re.sub(r"(?<=[㐀-鿿])[.．·](?=[㐀-鿿])", "", text)


def is_clean_summary(summary, max_len=SUBJECT_HARD_CAP):
    """摘要不得含省略號或點狀殘留、括號必須成對、長度不超過 max_len。"""
    if not summary:
        return False
    if re.search(r"[.．。…‥·⋯]", summary):
        return False
    for left, right in BRACKET_PAIRS:
        if summary.count(left) != summary.count(right):
            return False
    return len(summary) <= max_len


def is_clean_name(name):
    parts = (name or "").split("_", 2)
    return len(parts) == 3 and is_clean_summary(parts[2])


def local_summary(subject):
    subject = strip_dot_artifacts(subject)
    match = MEETING_FIELD_RE.search(subject)
    if match:
        subject = subject[:match.start()]
    subject = sanitize_filename_part(subject)
    replacements = [
        ("有關", ""),
        ("檢送", ""),
        ("函轉", ""),
        ("請查照", ""),
        ("請惠予", ""),
        ("詳如說明", ""),
    ]
    for old, new in replacements:
        subject = subject.replace(old, new)
    subject = re.sub(r"[，,。；;：:].*$", "", subject)
    subject = subject.strip()
    if "開會通知單" in subject:
        idx = subject.find("開會通知單")
        subject = subject[:idx].strip() + "開會通知單"
    return subject[:SUBJECT_HARD_CAP]


def extract_name_locally(pdf_text):
    text = normalize_text(pdf_text)
    if not text:
        return ""

    date = ""
    for line in text.splitlines()[:30]:
        if "發文日期" in line:
            date = roc_to_yyyymmdd(line)
            break
    if not date:
        date = roc_to_yyyymmdd(text[:800])

    doc_match = re.search(
        r"發文字號[：:\s]*([\u3400-\u9fffA-Za-z0-9０-９（）()]{1,30}字\s*第\s*[A-Za-z0-9０-９\-－]{3,30}\s*號)",
        text,
    )
    if not doc_match:
        doc_match = re.search(
            r"([\u3400-\u9fffA-Za-z0-9０-９（）()]{1,30}字\s*第\s*[A-Za-z0-9０-９\-－]{3,30}\s*號)",
            text,
        )
    doc_number = sanitize_filename_part(doc_match.group(1)) if doc_match else ""

    subject = ""
    subject_match = re.search(
        r"(?:主旨|開會事由)[：:\s]*(.*?)(?:\n\s*(?:說明|公告事項|正本|副本)[：:\s]|$)",
        text,
        re.S,
    )
    if subject_match:
        subject = local_summary(subject_match.group(1))

    # 本機擷取的主旨若太長、被截斷（括號不成對）或殘留點號，
    # 就不採用，改交給 Claude 濃縮成精簡摘要。
    if not is_clean_summary(subject, SUMMARY_SOFT_CAP):
        return ""
    if not (date and doc_number and subject):
        return ""
    return f"{date}_{doc_number}_{subject}"


IMAGE_EXTS = (".jpg", ".jpeg", ".png")
IMAGE_MAX_SIDE = 2000  # Claude 會把長邊 >1568 的圖縮小，再大只是浪費上傳量


def is_image_file(path):
    return path.lower().endswith(IMAGE_EXTS)


def load_image_jpeg(image_path):
    """讀 jpg/png：依 EXIF 轉正、轉 RGB、長邊縮到 IMAGE_MAX_SIDE，輸出 JPEG bytes。"""
    from PIL import Image, ImageOps

    with Image.open(image_path) as img:
        img = ImageOps.exif_transpose(img)
        if img.mode in ("RGBA", "LA", "P"):
            img = img.convert("RGBA")
            bg = Image.new("RGB", img.size, (255, 255, 255))
            bg.paste(img, mask=img.split()[-1])
            img = bg
        else:
            img = img.convert("RGB")
        img.thumbnail((IMAGE_MAX_SIDE, IMAGE_MAX_SIDE))
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=90)
        return buf.getvalue()


def render_first_page_png(pdf_path):
    import pdfplumber

    with pdfplumber.open(pdf_path) as pdf:
        page = pdf.pages[0]
        image = page.to_image(resolution=RENDER_DPI)
        buf = io.BytesIO()
        image.save(buf, format="PNG")
        return buf.getvalue()


def parse_json_response(resp):
    text = "".join(block.text for block in resp.content if getattr(block, "type", "") == "text")
    match = re.search(r"\{.*\}", text, re.S)
    if not match:
        return {}
    return json.loads(match.group(0))


CONFIG_FILE = os.path.join(CACHE_DIR, "config.json")
RELAY_TIMEOUT = 150
RETRY_DELAYS = (2, 4, 8)


def build_content(kind, text=None, image_b64=None, media_type=None):
    """依辨識種類組出送給 Claude 的 content（文字或影像）。"""
    if kind == "text":
        return (
            PROMPT
            + "\n\n以下是 PDF 文字內容，請依同一規則回傳 JSON：\n"
            + (text or "")[:8000]
        )
    return [
        {
            "type": "image",
            "source": {"type": "base64", "media_type": media_type, "data": image_b64},
        },
        {"type": "text", "text": PROMPT},
    ]


def call_claude(content):
    """直接呼叫 Anthropic API（需要 ANTHROPIC_API_KEY），回傳解析後的 dict。
    遇到過載／限流／暫時性錯誤時退避重試。"""
    if not os.environ.get("ANTHROPIC_API_KEY"):
        raise RuntimeError("尚未設定 ANTHROPIC_API_KEY，無法辨識日期與主旨摘要")
    try:
        import anthropic
    except Exception as exc:
        raise RuntimeError("尚未安裝 anthropic 套件，無法辨識 PDF") from exc

    import time

    client = anthropic.Anthropic()
    kwargs = {
        "model": DEFAULT_MODEL,
        "max_tokens": 1024,
        "messages": [{"role": "user", "content": content}],
    }
    retryable = (
        anthropic.RateLimitError,
        anthropic.InternalServerError,
        anthropic.APIConnectionError,
    )
    for attempt in range(len(RETRY_DELAYS) + 1):
        try:
            try:
                resp = client.messages.create(
                    output_config={"format": {"type": "json_schema", "schema": RESULT_SCHEMA}},
                    **kwargs,
                )
            except TypeError:
                resp = client.messages.create(**kwargs)
            return parse_json_response(resp)
        except retryable:
            if attempt >= len(RETRY_DELAYS):
                raise
            time.sleep(RETRY_DELAYS[attempt])


def get_relay_config():
    """回傳 (中繼網址, 存取碼)。環境變數優先，其次 %LOCALAPPDATA%\\RightClickDocNumber\\config.json。"""
    url = os.environ.get("DOCNO_RELAY_URL", "").strip()
    token = os.environ.get("DOCNO_RELAY_TOKEN", "").strip()
    if not url:
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                cfg = json.load(f)
            url = str(cfg.get("relay_url", "")).strip()
            token = token or str(cfg.get("relay_token", "")).strip()
        except Exception:
            pass
    return url.rstrip("/"), token


def call_relay(url, token, kind, text=None, image_b64=None, media_type=None):
    """把辨識請求送到公司內部中繼服務（由它持有金鑰），回傳解析後的 dict。"""
    import urllib.error
    import urllib.request

    body = {"kind": kind}
    if kind == "text":
        body["text"] = (text or "")[:8000]
    else:
        body["image_b64"] = image_b64
        body["media_type"] = media_type
    headers = {"Content-Type": "application/json; charset=utf-8"}
    if token:
        headers["X-Docname-Token"] = token
    req = urllib.request.Request(
        url + "/v1/recognize",
        data=json.dumps(body).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=RELAY_TIMEOUT) as resp:
            return json.loads(resp.read().decode("utf-8")).get("data", {})
    except urllib.error.HTTPError as exc:
        try:
            msg = json.loads(exc.read().decode("utf-8")).get("error", "")
        except Exception:
            msg = ""
        raise RuntimeError(f"辨識中繼服務回應錯誤（{exc.code}）：{msg or exc.reason}") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise RuntimeError(
            "連不到公司的辨識中繼服務，請確認已連上公司網路或 VPN。\n" + str(exc)
        ) from exc


def recognize(kind, text=None, image_b64=None, media_type=None):
    """有設定中繼服務就走中繼，否則用本機 ANTHROPIC_API_KEY 直連。"""
    url, token = get_relay_config()
    if url:
        return call_relay(url, token, kind, text, image_b64, media_type)
    return call_claude(build_content(kind, text, image_b64, media_type))


def name_from_data(data):
    if data.get("confident") is False:
        return ""
    return build_name(data)


def extract_name_with_claude_text(pdf_text):
    return name_from_data(recognize("text", text=pdf_text))


def extract_name_with_claude_image(pdf_path):
    if is_image_file(pdf_path):
        raw, media_type = load_image_jpeg(pdf_path), "image/jpeg"
    else:
        raw, media_type = render_first_page_png(pdf_path), "image/png"
    b64 = base64.standard_b64encode(raw).decode("utf-8")
    return name_from_data(recognize("image", image_b64=b64, media_type=media_type))


def main(argv):
    parser = argparse.ArgumentParser()
    parser.add_argument("pdf_path")
    parser.add_argument("--quiet", action="store_true")
    parser.add_argument("--debug", action="store_true")
    parser.add_argument("--rename", choices=["ask", "yes", "no"], default="ask",
                        help="複製後是否改名：ask=跳視窗詢問（預設）")
    args = parser.parse_args(argv)

    pdf_path = os.path.abspath(args.pdf_path)
    if not os.path.isfile(pdf_path):
        return fail("找不到指定的檔案。", args.quiet)
    if not (pdf_path.lower().endswith(".pdf") or is_image_file(pdf_path)):
        return fail("這個工具只支援 PDF、JPG、PNG 檔案。", args.quiet)

    try:
        cache = load_cache()
        key = file_cache_key(pdf_path)
        cached = cache.get(key)
        # 舊版產生、含省略號或截斷括號的快取結果一律重新辨識
        rename = {"ask": None, "yes": True, "no": False}[args.rename]
        if cached and is_clean_name(cached):
            return deliver(pdf_path, cached, cache, args.quiet, rename)

        # 圖片沒有文字層，直接走影像辨識
        text = "" if is_image_file(pdf_path) else extract_pdf_text(pdf_path)
        suggested_name = extract_name_locally(text)
        if not suggested_name and text:
            suggested_name = extract_name_with_claude_text(text)
        if not suggested_name:
            # 文字層不存在，或文字層辨識失敗（例如第 1 頁是掃描影像、
            # 後面頁面的文字層是亂碼）時，改用第 1 頁影像辨識。
            suggested_name = extract_name_with_claude_image(pdf_path)

        if not suggested_name:
            return fail("找不到完整的日期、發文字號與主旨摘要。", args.quiet)

        cache[key] = suggested_name
        save_cache(cache)
        return deliver(pdf_path, suggested_name, cache, args.quiet, rename)

    except Exception as exc:
        if args.debug:
            traceback.print_exc()
        return fail("處理失敗：\n" + str(exc), args.quiet)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
