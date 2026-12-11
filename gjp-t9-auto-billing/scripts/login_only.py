# -*- coding: utf-8 -*-
"""login_only.py: 只做登录（不启动进程）。找登录窗 -> 填密码 -> 回车 -> 点登录 -> 等主界面。"""
import io, time, json, ctypes, sys
from pywinauto import Desktop, keyboard
import win32gui
from PIL import ImageGrab

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # 仓库根目录（脚本上级）
LOG = BASE + r"\login_only.log"
buf = io.StringIO()
user32 = ctypes.windll.user32
PWD = json.load(open(BASE + r"\login.json", encoding="utf-8"))["password"]


def log(*a):
    line = " ".join(str(x) for x in a)
    buf.write(line + "\n")
    print(line, flush=True)


def toplevel():
    res = []
    def cb(h, _):
        try:
            if win32gui.IsWindowVisible(h):
                res.append((h, win32gui.GetClassName(h), win32gui.GetWindowText(h)))
        except Exception:
            pass
        return True
    user32.EnumWindows(ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)(cb), 0)
    return res


def find_win(pred, timeout=60):
    end = time.time() + timeout
    while time.time() < end:
        for h, c, t in toplevel():
            if pred(t):
                return h
        time.sleep(2)
    return None


# 主界面若已在 → 直接返回
h_main = find_win(lambda t: "管家婆云工贸T9" in (t or ""), timeout=8)
if h_main:
    log("ALREADY_IN:", win32gui.GetWindowText(h_main))
    ImageGrab.grab(all_screens=True).save(BASE + r"\login_state.png")
    open(LOG, "w", encoding="utf-8").write(buf.getvalue())
    print("OK")
    sys.exit(0)

# 找登录窗口
h_login = find_win(lambda t: (t or "") == "管家婆云工贸", timeout=60)
if not h_login:
    log("NO LOGIN WINDOW")
    ImageGrab.grab(all_screens=True).save(BASE + r"\login_fail.png")
    open(LOG, "w", encoding="utf-8").write(buf.getvalue())
    sys.exit(1)

log("login hwnd:", h_login)
if user32.IsIconic(h_login):
    user32.ShowWindow(h_login, 3); time.sleep(1.5)
user32.SetForegroundWindow(h_login); time.sleep(1.0)

win = Desktop(backend="uia").window(handle=h_login)


def findaid(suffix, timeout=20):
    end = time.time() + timeout
    while time.time() < end:
        for c in win.descendants():
            try:
                if (c.element_info.automation_id or "").endswith(suffix):
                    return c
            except Exception:
                pass
        time.sleep(1)
    return None


# 填密码
pwd = findaid("edtConfirmPassword3")
if not pwd:
    log("NO PASSWORD FIELD")
    ImageGrab.grab(all_screens=True).save(BASE + r"\login_fail.png")
    open(LOG, "w", encoding="utf-8").write(buf.getvalue())
    sys.exit(1)
pwd.click_input(); time.sleep(0.5)
keyboard.send_keys("^a{BACKSPACE}"); time.sleep(0.3)
keyboard.send_keys(PWD, with_spaces=True); time.sleep(0.8)
log("password typed")

# 回车 → 账套自动带出
keyboard.send_keys("{ENTER}")
log("ENTER sent")
time.sleep(7)

# 点登录按钮
btn = findaid("btnLogOn2")
if not btn:
    log("NO LOGIN BUTTON")
    ImageGrab.grab(all_screens=True).save(BASE + r"\login_fail.png")
    open(LOG, "w", encoding="utf-8").write(buf.getvalue())
    sys.exit(1)
try:
    btn.invoke(); log("invoke ok")
except Exception as e:
    log("invoke fail", repr(e)); btn.click_input()

# 等主界面
h_main = find_win(lambda t: "管家婆云工贸T9" in (t or ""), timeout=120)
if not h_main:
    log("NO MAIN WINDOW")
    ImageGrab.grab(all_screens=True).save(BASE + r"\login_fail.png")
    open(LOG, "w", encoding="utf-8").write(buf.getvalue())
    sys.exit(1)

time.sleep(3)
log("LOGGED IN:", win32gui.GetWindowText(h_main))
ImageGrab.grab(all_screens=True).save(BASE + r"\login_state.png")
open(LOG, "w", encoding="utf-8").write(buf.getvalue())
print("OK")
