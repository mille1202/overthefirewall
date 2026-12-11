# -*- coding: utf-8 -*-
"""打开销售单（Shift+F7）。

前置：ERP 已登录进入主界面（TfrmMain，标题含 管家婆云工贸T9）。
用法: python open_bill.py
成功标志: 主窗标题变为 管家婆云工贸T9 Vxx.x [销售单]。
"""
import sys, os, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import erp
from pywinauto import keyboard

win = erp.erp_window()
if win is None:
    print("ERR: ERP 主窗口未找到，请先启动并登录")
    raise SystemExit(1)

hwnd = erp.hwnd_of(win)
if not erp.main_enabled(hwnd):
    dlg = erp.dialogs(hwnd)
    print("ERR: 主窗被模态弹窗挡住: %r" % (dlg,))
    raise SystemExit(1)

# 先点掉残留菜单/候选（避免 F7 被菜单吞掉），再按 Shift+F7
erp.dismiss_menu()
if not erp.force_front(hwnd):
    print("ERR: ERP 置顶失败")
    raise SystemExit(1)
keyboard.send_keys("+{F7}")
time.sleep(3.0)

t = erp.title() or ""
print("title=%s" % t)
print("dialogs=%r" % (erp.dialogs(hwnd),))
erp.screenshot("open_bill.png")
if "销售单" not in t:
    print("WARN: 标题不含[销售单]，请查看 open_bill.png 确认")
else:
    print("OK: 销售单已打开")
