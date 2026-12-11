# -*- coding: utf-8 -*-
"""销售单填单分步工具。

用法（agent 每步执行后用截图核验再进行下一步）:
  python fill_bill.py field <字段名> <文本>   # 填表头字段，字段名为 config.json 表头字段坐标的键名（如 部门/送货人/摘要）
  python fill_bill.py customer <关键字>       # 客户：输入关键字后回车选第一条候选
  python fill_bill.py stock <完整存货编号>    # 双击明细行存货编号单元格输入编号
  python fill_bill.py cell <批号|数量> <值>   # 双击明细单元格填值
  python fill_bill.py dialog                  # 枚举当前弹窗及其列表行（含数量列）
  python fill_bill.py pickrow <序号|文本>     # 在弹窗列表中选行并回车确认
  python fill_bill.py print                   # 点打印按钮（不保存）
"""
import sys, os, time, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import erp
from pywinauto import keyboard
import win32gui
import ctypes

CONFIG = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                     "..", "assets", "config.json"), encoding="utf-8"))

HDR = CONFIG["销售单"]["表头字段坐标"]
COLS = CONFIG["销售单"]["明细列X区间"]
ROW1_Y = COLS["第1行Y"]
PRINT_BTN = CONFIG["销售单"]["打印按钮坐标"]


def field_center(name):
    x, y = HDR[name]
    return x + 40, y  # 点输入框中部（避开边角）


def col_center(col):
    a, b = COLS[col]
    return (a + b) // 2


def get_win():
    win = erp.erp_window()
    if win is None:
        print("ERR: ERP 主窗口未找到")
        raise SystemExit(1)
    hwnd = erp.hwnd_of(win)
    if not erp.main_enabled(hwnd):
        dlg = erp.dialogs(hwnd)
        print("ERR: 主窗被模态弹窗挡住: %r -> 先执行 dialog/pickrow 处理" % (dlg,))
        raise SystemExit(2)
    return win, hwnd


def type_text(text, submit=True):
    keyboard.send_keys("^a"); time.sleep(0.2)
    keyboard.send_keys("{BACKSPACE}"); time.sleep(0.3)
    if text:
        keyboard.send_keys(text, with_spaces=True)
    time.sleep(1.5)
    if submit:
        keyboard.send_keys("{ENTER}"); time.sleep(2.0)


def cmd_field(name, text):
    win, hwnd = get_win()
    x, y = field_center(name)
    erp.click(x, y, hwnd=hwnd)
    time.sleep(0.8)
    type_text(text)
    report(hwnd, "field %s=%s" % (name, text))


def cmd_customer(kw):
    win, hwnd = get_win()
    x, y = field_center("客户")
    erp.click(x, y, hwnd=hwnd)
    time.sleep(0.8)
    keyboard.send_keys(kw, with_spaces=True)
    time.sleep(2.5)  # 等候选列表 TCMPopupListbox
    erp.screenshot("customer_popup.png", crop=(0, 200, 900, 800), zoom=2)
    keyboard.send_keys("{ENTER}")  # 选第一条候选
    time.sleep(2.5)
    report(hwnd, "customer=%s" % kw)


def cmd_stock(code):
    win, hwnd = get_win()
    x, y = col_center("存货编号"), ROW1_Y
    erp.click(x, y, dbl=True, hwnd=hwnd)
    time.sleep(1.0)
    keyboard.send_keys(code, with_spaces=True)
    time.sleep(2.5)
    keyboard.send_keys("{ENTER}")
    time.sleep(3.0)
    report(hwnd, "stock=%s" % code)


def cmd_cell(col, val):
    win, hwnd = get_win()
    x, y = col_center(col), ROW1_Y
    erp.click(x, y, dbl=True, hwnd=hwnd)
    time.sleep(1.0)
    type_text(val)
    report(hwnd, "cell %s=%s" % (col, val))


def _dlg_windows(hwnd):
    return [d for d in erp.dialogs(hwnd) if "Selector" in d[1] or "选择" in (d[2] or "")]


def cmd_dialog():
    win, hwnd = get_win()
    dlgs = _dlg_windows(hwnd)
    if not dlgs:
        print("无选择框弹窗。全部弹窗: %r" % (erp.dialogs(hwnd),))
        return
    from pywinauto import Desktop
    for h, cls, t, r in dlgs:
        print("弹窗 class=%s title=%r rect=%r" % (cls, t, r))
        d = Desktop(backend="uia").window(handle=h)
        idx = 0
        for c in d.descendants():
            try:
                i = c.element_info
                if i.control_type in ("ListItem", "DataItem", "TreeItem", "Row"):
                    nm = (i.name or "").strip()
                    if nm:
                        rr = c.rectangle()
                        print("  [%d] %s %r rect=(%d,%d,%d,%d)" % (
                            idx, i.control_type, nm, rr.left, rr.top, rr.right, rr.bottom))
                        idx += 1
            except Exception:
                continue
        if idx == 0:
            print("  (UIA 未读到行，列表可能是自绘树，请看弹窗截图)")
    erp.screenshot("dialog.png")


def cmd_pickrow(key):
    """key 为序号（先跑 dialog 拿到编号）或行文本关键字。"""
    win, hwnd = get_win()
    dlgs = _dlg_windows(hwnd)
    if not dlgs:
        print("ERR: 无选择框弹窗")
        raise SystemExit(1)
    h, cls, t, r = dlgs[0]
    from pywinauto import Desktop
    d = Desktop(backend="uia").window(handle=h)
    rows = []
    for c in d.descendants():
        try:
            i = c.element_info
            if i.control_type in ("ListItem", "DataItem", "TreeItem", "Row") and (i.name or "").strip():
                rr = c.rectangle()
                rows.append((i.name.strip(), rr))
        except Exception:
            continue
    target = None
    if key.isdigit():
        idx = int(key)
        if 0 <= idx < len(rows):
            target = rows[idx]
    else:
        for nm, rr in rows:
            if key in nm:
                target = (nm, rr); break
    if target is None:
        print("ERR: 未找到匹配行。可选行: %r" % ([nm for nm, _ in rows],))
        raise SystemExit(1)
    nm, rr = target
    cx, cy = (rr.left + rr.right) // 2, (rr.top + rr.bottom) // 2
    # 弹窗可能被遮挡：先把它置顶
    win32gui.SetForegroundWindow(h); time.sleep(0.6)
    erp.click(cx, cy)  # 单击选中
    time.sleep(0.6)
    keyboard.send_keys("{ENTER}")  # 回车确认
    time.sleep(2.5)
    report(hwnd, "picked row %r" % nm)


def cmd_print():
    win, hwnd = get_win()
    erp.click(*PRINT_BTN, hwnd=hwnd)
    time.sleep(5.0)
    report(hwnd, "print clicked (未保存)")


def report(hwnd, tag):
    print("main_enabled=%s" % erp.main_enabled(hwnd))
    print("dialogs=%r" % (erp.dialogs(hwnd),))
    p = erp.screenshot("fill_%d.png" % (abs(hash(tag)) % 10000))
    print("screenshot=%s" % p)
    print("DONE: %s" % tag)


def main():
    a = sys.argv[1:]
    if not a:
        print(__doc__); return
    cmd = a[0]
    if cmd == "field": cmd_field(a[1], a[2])
    elif cmd == "customer": cmd_customer(a[1])
    elif cmd == "stock": cmd_stock(a[1])
    elif cmd == "cell": cmd_cell(a[1], a[2])
    elif cmd == "dialog": cmd_dialog()
    elif cmd == "pickrow": cmd_pickrow(a[1])
    elif cmd == "print": cmd_print()
    else: print(__doc__)

if __name__ == "__main__":
    main()
