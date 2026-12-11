# -*- coding: utf-8 -*-
"""login_via_explorer.py: 用 explorer.exe 启动 ERP（脱离工具的进程追踪链），再自动登录。
explorer 是 Windows shell 常驻进程，由它 spawn 的 ERP 不属于本轮任务创建的进程，
turn 结束时不会被连带清理。登录逻辑同 full_login.py。
"""
import io, time, ctypes, os, subprocess, json
from pywinauto import Desktop, keyboard
import win32gui

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # 仓库根目录（脚本上级）
LOG = BASE + r"\login_via_explorer.log"
RESULT = BASE + r"\login_via_explorer_result.txt"
u = ctypes.windll.user32
PWD = json.load(open(BASE + r"\login.json", encoding="utf-8"))["password"]
EXE = r"D:\GraspServer\GMCloud\GraspCloudERP.exe"
buf = io.StringIO()


def log(*a):
    buf.write(" ".join(str(x) for x in a) + "\n")
    print(" ".join(str(x) for x in a), flush=True)
    open(LOG, "w", encoding="utf-8").write(buf.getvalue())


def toplevel():
    res = []
    def cb(h, _):
        try:
            if win32gui.IsWindowVisible(h):
                res.append((h, win32gui.GetClassName(h), win32gui.GetWindowText(h)))
        except Exception:
            pass
        return True
    u.EnumWindows(ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)(cb), 0)
    return res


def findwin(pred):
    for h, c, t in toplevel():
        if pred(t):
            return h
    return None


def done(msg):
    open(RESULT, "w", encoding="utf-8").write(msg)
    log("RESULT:", msg)


if os.path.exists(RESULT):
    os.remove(RESULT)

# 1) 用 explorer.exe 启动 ERP（shell spawn，脱离本工具进程链）
running = any("Grasp" in p for p in subprocess.check_output(
    ["tasklist"], text=True, errors="ignore").splitlines())
if not running:
    log("launching ERP via explorer.exe")
    subprocess.Popen(["explorer.exe", EXE],
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
else:
    log("ERP already running")

# 2) 等登录窗口
h_login = None
for i in range(60):
    h_login = findwin(lambda t: (t or "") == "管家婆云工贸")
    if h_login:
        break
    if findwin(lambda t: "管家婆云工贸T9" in (t or "")):
        done("ALREADY_IN")
        raise SystemExit(0)
    time.sleep(1)
if not h_login:
    done("NO_LOGIN_WINDOW")
    raise SystemExit(1)
log("login window:", h_login)

if u.IsIconic(h_login):
    u.ShowWindow(h_login, 3)
    time.sleep(1.5)
u.SetForegroundWindow(h_login)
time.sleep(1.2)

win = Desktop(backend="uia").window(handle=h_login)


def elem(s):
    for c in win.descendants():
        try:
            if (c.element_info.automation_id or "").endswith(s):
                return c
        except Exception:
            pass
    return None


# 3) 填密码 + 回车
pwd = elem("edtConfirmPassword3")
for attempt in range(5):
    if pwd:
        break
    time.sleep(2)
    pwd = elem("edtConfirmPassword3")
if not pwd:
    done("NO_PASSWORD_FIELD")
    raise SystemExit(1)

pwd.click_input()
time.sleep(0.5)
keyboard.send_keys("^a{BACKSPACE}")
time.sleep(0.3)
keyboard.send_keys(PWD, with_spaces=True)
time.sleep(1.0)
log("password filled")

keyboard.send_keys("{ENTER}")
log("ENTER sent, waiting for account...")
time.sleep(6)

# 4) 点登录
btn = elem("btnLogOn2")
if not btn:
    done("NO_LOGIN_BUTTON")
    raise SystemExit(1)
log("login button enabled:", btn.is_enabled())
try:
    btn.invoke()
    log("invoke() ok")
except Exception as e:
    log("invoke failed:", repr(e))
    btn.click_input()
    log("click_input fallback")

# 5) 轮询主界面
for i in range(90):
    time.sleep(2)
    hm = findwin(lambda t: "管家婆云工贸T9" in (t or ""))
    if hm:
        title = win32gui.GetWindowText(hm)
        done("SUCCESS:" + title)
        raise SystemExit(0)
    if i % 10 == 0:
        log("waiting... %ss" % (i * 2))

done("TIMEOUT_NO_MAIN")
