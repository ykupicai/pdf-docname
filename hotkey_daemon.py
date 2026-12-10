# -*- coding: utf-8 -*-
"""
F8 熱鍵常駐程式：在檔案總管選取 PDF／JPG／PNG 後按 F8，複製公文檔名。

- 只在前景視窗是檔案總管時攔截 F8，其他程式的 F8 照常運作。
- 實際辨識交給同資料夾的 copy_doc_number.py（與右鍵選單同一套邏輯）。
- 以具名 mutex 確保只會有一個常駐程式。
"""

import ctypes
import os
import queue
import subprocess
import sys
import threading
import winreg
from ctypes import wintypes

TOOL_DIR = os.path.dirname(os.path.abspath(__file__))
TOOL = os.path.join(TOOL_DIR, "copy_doc_number.py")
SUPPORTED_EXTS = (".pdf", ".jpg", ".jpeg", ".png")
EXPLORER_CLASSES = ("CabinetWClass", "ExploreWClass")
VK_F8 = 0x77
MUTEX_NAME = "Local\\CopyOfficialDocNumberHotkey"

WH_KEYBOARD_LL = 13
WM_KEYDOWN, WM_KEYUP, WM_SYSKEYDOWN, WM_SYSKEYUP = 0x0100, 0x0101, 0x0104, 0x0105

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

LRESULT = ctypes.c_ssize_t
HOOKPROC = ctypes.WINFUNCTYPE(LRESULT, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)


class KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [
        ("vkCode", wintypes.DWORD),
        ("scanCode", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


user32.SetWindowsHookExW.argtypes = [ctypes.c_int, HOOKPROC, wintypes.HINSTANCE, wintypes.DWORD]
user32.SetWindowsHookExW.restype = wintypes.HHOOK
user32.CallNextHookEx.argtypes = [wintypes.HHOOK, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM]
user32.CallNextHookEx.restype = LRESULT
user32.GetForegroundWindow.restype = wintypes.HWND
user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
user32.GetAsyncKeyState.restype = ctypes.c_short

jobs = queue.Queue()
_swallowing = False


def message_box(title, body):
    ctypes.windll.user32.MessageBoxW(None, body, title, 0x40)


def window_class(hwnd):
    buf = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, buf, 256)
    return buf.value


def modifier_down():
    return any(user32.GetAsyncKeyState(vk) & 0x8000 for vk in (0x10, 0x11, 0x12, 0x5B, 0x5C))


@HOOKPROC
def keyboard_proc(n_code, w_param, l_param):
    global _swallowing
    if n_code == 0:
        info = ctypes.cast(l_param, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
        if info.vkCode == VK_F8:
            if w_param in (WM_KEYDOWN, WM_SYSKEYDOWN):
                fg = user32.GetForegroundWindow()
                if window_class(fg) in EXPLORER_CLASSES and not modifier_down():
                    if not _swallowing:  # 按住不放的連發只算一次
                        jobs.put(fg)
                    _swallowing = True
                    return 1
            elif w_param in (WM_KEYUP, WM_SYSKEYUP) and _swallowing:
                _swallowing = False
                return 1
    return user32.CallNextHookEx(None, n_code, w_param, l_param)


def active_tab_hwnd(fg):
    """Windows 11 檔案總管有分頁；可見的 ShellTabWindowClass 子視窗就是目前分頁。"""
    import win32gui

    tabs = []

    def collect(h, _):
        if win32gui.GetClassName(h) == "ShellTabWindowClass" and win32gui.IsWindowVisible(h):
            tabs.append(h)
        return True

    try:
        win32gui.EnumChildWindows(fg, collect, None)
    except Exception:
        pass
    return tabs[0] if tabs else None


def browser_tab_hwnd(window):
    """取得 ShellWindows 項目所屬的分頁視窗代碼。"""
    import pythoncom
    from win32com.shell import shell

    sid = pythoncom.MakeIID("{4C96BE40-915C-11CF-99D3-00AA004AE837}")  # SID_STopLevelBrowser
    sp = window._oleobj_.QueryInterface(pythoncom.IID_IServiceProvider)
    browser = sp.QueryService(sid, shell.IID_IShellBrowser)
    return browser.GetWindow()


def selected_files(fg):
    import win32com.client

    shell_app = win32com.client.Dispatch("Shell.Application")
    candidates = []
    for w in shell_app.Windows():
        try:
            if int(w.HWND) == int(fg):
                candidates.append(w)
        except Exception:
            continue
    if len(candidates) > 1:
        tab = active_tab_hwnd(fg)
        if tab:
            for w in candidates:
                try:
                    if int(browser_tab_hwnd(w)) == int(tab):
                        candidates = [w]
                        break
                except Exception:
                    continue
    files = []
    for w in candidates[:1]:
        try:
            for item in w.Document.SelectedItems():
                files.append(item.Path)
        except Exception:
            pass
    return files


def ensure_api_key(env):
    """背景程式可能比 setx 早啟動，缺金鑰時從使用者環境變數登錄讀。"""
    if env.get("ANTHROPIC_API_KEY"):
        return env
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as key:
            env["ANTHROPIC_API_KEY"] = winreg.QueryValueEx(key, "ANTHROPIC_API_KEY")[0]
    except OSError:
        pass
    return env


def pythonw_exe():
    exe = sys.executable
    cand = os.path.join(os.path.dirname(exe), "pythonw.exe")
    return cand if os.path.isfile(cand) else exe


def worker():
    import pythoncom

    pythoncom.CoInitialize()
    while True:
        fg = jobs.get()
        try:
            files = [f for f in selected_files(fg) if f.lower().endswith(SUPPORTED_EXTS)]
        except Exception as exc:
            message_box("複製公文檔名", "讀取檔案總管選取項目失敗：\n" + str(exc))
            continue
        if not files:
            message_box("複製公文檔名", "請先在檔案總管選取一個 PDF、JPG 或 PNG 檔，再按 F8。")
            continue
        env = ensure_api_key(dict(os.environ))
        subprocess.Popen([pythonw_exe(), TOOL, files[0]], env=env, cwd=TOOL_DIR)


def main():
    kernel32.CreateMutexW(None, False, MUTEX_NAME)
    if ctypes.get_last_error() == 183:  # ERROR_ALREADY_EXISTS
        return 0

    threading.Thread(target=worker, daemon=True).start()
    hook = user32.SetWindowsHookExW(WH_KEYBOARD_LL, keyboard_proc, None, 0)
    if not hook:
        message_box("複製公文檔名", "無法註冊 F8 熱鍵。")
        return 1

    msg = wintypes.MSG()
    while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) != 0:
        user32.TranslateMessage(ctypes.byref(msg))
        user32.DispatchMessageW(ctypes.byref(msg))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
