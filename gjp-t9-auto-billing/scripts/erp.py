# -*- coding: utf-8 -*-
"""管家婆云工贸T9 自动化公共方法。

依赖: pywinauto, pywin32, pillow
用法: from erp import erp_window, force_front, click, dialogs, screenshot
"""
import ctypes, time, os
import win32gui, win32process
from PIL import ImageGrab, Image

user32 = ctypes.windll.user32

# ERP 全屏时 WorkBuddy 窗口会遮挡中部，这些点位于 ERP 独占区域，点击不抢焦点
SAFE_POINTS = [(1200, 1385), (2200, 900), (120, 1350)]

WORKDIR = os.environ.get("GJP_WORKDIR", os.getcwd())


def erp_window(title_kw="管家婆云工贸"):
    """用 UIA 后端查找 ERP 主窗口，返回窗口对象或 None。"""
    from pywinauto import Desktop
    d = Desktop(backend="uia")
    for w in d.windows():
        try:
            t = w.window_text() or ""
            if title_kw in t:
                return w
        except Exception:
            pass
    return None


def hwnd_of(win):
    return win.handle


def pid_of(hwnd):
    return win32process.GetWindowThreadProcessId(hwnd)[1]


def force_front(hwnd, retries=4):
    """反复置顶直到成功。每次点击/输入前必须调用。"""
    for _ in range(retries):
        user32.SetForegroundWindow(hwnd)
        time.sleep(0.35)
        if user32.GetForegroundWindow() == hwnd:
            return True
    return False


def click(x, y, dbl=False, hwnd=None):
    """真实鼠标点击。若传 hwnd 会先置顶（防止点击被遮挡窗口抢走）。"""
    if hwnd is not None and not force_front(hwnd):
        raise RuntimeError("ERP 置顶失败，点击已中止")
    user32.SetCursorPos(int(x), int(y))
    time.sleep(0.3)
    user32.mouse_event(0x0002, 0, 0, 0, 0); time.sleep(0.1)
    user32.mouse_event(0x0004, 0, 0, 0, 0)
    if dbl:
        time.sleep(0.03)
        user32.mouse_event(0x0002, 0, 0, 0, 0); time.sleep(0.05)
        user32.mouse_event(0x0004, 0, 0, 0, 0)
    time.sleep(0.5)


def dismiss_menu():
    """在 ERP 独占区点一下，关掉残留菜单/候选列表。"""
    for p in SAFE_POINTS:
        click(*p)
        time.sleep(0.4)


def dialogs(hwnd=None):
    """枚举 ERP 进程的所有可见顶层窗口（模态弹窗检测）。

    返回 [(hwnd, class_name, title, rect), ...]。
    关键判断：若 TfrmMain 之外出现 TfrmDSelector/TfrmKSelector/
    TfrmMessageBox/TfmPrintDialog 等，说明有弹窗在前台等处理。
    """
    pid = pid_of(hwnd) if hwnd else None
    res = []
    def cb(h, _):
        try:
            if pid is not None and win32process.GetWindowThreadProcessId(h)[1] != pid:
                return
            if not win32gui.IsWindowVisible(h):
                return
            c = win32gui.GetClassName(h)
            r = win32gui.GetWindowRect(h)
            if c != "TfrmMain" and r[2] - r[0] > 80 and r[3] - r[1] > 50:
                res.append((h, c, win32gui.GetWindowText(h), r))
        except Exception:
            pass
    user32.EnumWindows(ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)(cb), 0)
    return res


def main_enabled(hwnd):
    """主窗是否可交互。False 通常意味着有模态弹窗挡在后面。"""
    return bool(user32.IsWindowEnabled(hwnd))


def screenshot(name, crop=None, zoom=1):
    """全屏截图存到 WORKDIR，可裁剪放大。返回文件路径。

    crop=(l, t, r, b) 为屏幕像素区域。"""
    p = os.path.join(WORKDIR, name)
    img = ImageGrab.grab(all_screens=True)
    img.save(p)
    if crop:
        l, t, r, b = crop
        c = img.crop(crop)
        if zoom > 1:
            c = c.resize(((r - l) * zoom, (b - t) * zoom), Image.LANCZOS)
        cp = os.path.splitext(p)[0] + "_c.png"
        c.save(cp)
        return cp
    return p


def title():
    win = erp_window()
    return win.window_text() if win else None
