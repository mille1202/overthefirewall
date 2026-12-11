# -*- coding: utf-8 -*-
"""企微群聊 @开单机器人 即时开单守护进程。

轮询周期 15 秒。在任意群里 @开单机器人 + 开单指令即触发。
指令格式: @开单机器人 客户简称 短编号 数量 [单价] [部门] [送货人]
辅助指令: @开单机器人 映射 短编号=完整编号   （追加编号对照表）
          @开单机器人 状态                    （回报当前状态）
          @开单机器人 继续                     （继续挂起的单）

状态文件: watcher_state.json（与脚本同目录）
日志: watcher.log
"""
import sys, os, time, json, re, traceback, subprocess, ctypes
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import erp
import wecom
from pywinauto import keyboard
import win32gui

BASE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(BASE)  # 仓库根目录
CONFIG = json.load(open(os.path.join(SKILL, "assets", "config.json"), encoding="utf-8"))
STATE_FILE = os.path.join(BASE, "watcher_state.json")
LOG_FILE = os.path.join(BASE, "watcher.log")
POLL_SEC = 15
BOT_NAME = "开单机器人"

def log(msg):
    line = "[%s] %s" % (time.strftime("%Y-%m-%d %H:%M:%S"), msg)
    print(line, flush=True)
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(line + "\n")

def load_state():
    try:
        return json.load(open(STATE_FILE, encoding="utf-8"))
    except Exception:
        return {"seen": {}, "pending": None}

def save_state(st):
    json.dump(st, open(STATE_FILE, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

HDR = CONFIG["销售单"]["表头字段坐标"]
COLS = CONFIG["销售单"]["明细列X区间"]
ROW1_Y = COLS["第1行Y"]
PRINT_BTN = CONFIG["销售单"]["打印按钮坐标"]

# ---------------- ERP 流程（确定性脚本化） ----------------

def erp_win(title_kw="管家婆云工贸"):
    return erp.erp_window(title_kw)

def find_by_suffix(win, suffix):
    for c in win.descendants():
        try:
            if (c.element_info.automation_id or "").endswith(suffix):
                return c
        except Exception:
            pass
    return None

def click_center(ctrl, hwnd=None):
    r = ctrl.rectangle()
    erp.click((r.left + r.right) // 2, (r.top + r.bottom) // 2, hwnd=hwnd)

def ensure_login():
    """确保 ERP 已登录进主界面。返回 True/False。
    铁律：本进程绝不启动 ERP（由工具启动必被 turn 回收而闪退）。
    ERP 不在时只提示用户双击 ERP_login.bat。"""
    win = erp_win("T9")
    if win is None:
        win = erp_win("云工贸")
    if win is None:
        log("ERP 未运行：请双击 ERP_login.bat 启动并登录（本进程不自行启动）")
        return False
    hwnd = erp.hwnd_of(win)
    erp.force_front(hwnd)
    title = win.window_text() or ""
    if "T9" in title:  # 已在主界面
        return True
    # 登录页：从 login.json 读密码 -> 填密码->回车->点登录
    pwd = find_by_suffix(win, "edtConfirmPassword3")
    if pwd is None:
        time.sleep(5)
        pwd = find_by_suffix(win, "edtConfirmPassword3")
    if pwd is None:
        return False
    try:
        password = json.load(open(os.path.join(SKILL, "login.json"), encoding="utf-8"))["password"]
    except Exception:
        log("读取 login.json 密码失败，请先配置")
        return False
    pwd.click_input(); time.sleep(0.5)
    keyboard.send_keys("^a{BACKSPACE}"); time.sleep(0.3)
    keyboard.send_keys(password, with_spaces=True); time.sleep(0.8)
    keyboard.send_keys("{ENTER}")
    time.sleep(5)  # 等账套带出
    btn = find_by_suffix(win, "btnLogOn2")
    if btn is None:
        return False
    try:
        click_center(btn, hwnd)
    except Exception:
        r = btn.rectangle()
        erp.click((r.left + r.right) // 2, (r.top + r.bottom) // 2, hwnd=hwnd)
    for _ in range(30):
        time.sleep(2)
        t = (erp_win("云工贸").window_text() or "") if erp_win("云工贸") else ""
        if "T9" in t:
            return True
    return False

def open_bill():
    win = erp_win("云工贸")
    hwnd = erp.hwnd_of(win)
    if not erp.main_enabled(hwnd):
        raise RuntimeError("主窗被模态弹窗挡住: %r" % (erp.dialogs(hwnd),))
    erp.dismiss_menu()
    erp.force_front(hwnd)
    keyboard.send_keys("+{F7}")
    time.sleep(3)
    t = erp.title() or ""
    if "销售单" not in t:
        raise RuntimeError("销售单未打开，标题=%r" % t)
    return erp_win("云工贸")

def type_into(x, y, text, dbl=True, hwnd=None, submit=True, wait=2.0):
    erp.click(x, y, dbl=dbl, hwnd=hwnd)
    time.sleep(0.8 if dbl else 0.5)
    keyboard.send_keys("^a{BACKSPACE}"); time.sleep(0.3)
    if text:
        keyboard.send_keys(text, with_spaces=True)
    time.sleep(1.5)
    if submit:
        keyboard.send_keys("{ENTER}")
    time.sleep(wait)

def dump_dialog_rows():
    """枚举当前选择框弹窗的行。返回 (dlg_hwnd, [(name, rect), ...])。"""
    from pywinauto import Desktop
    win = erp_win("云工贸")
    dlgs = [d for d in erp.dialogs(erp.hwnd_of(win))
            if "Selector" in d[1] or "Msg" in d[1] or "选择" in (d[2] or "")]
    if not dlgs:
        return None, []
    h, cls, t, r = dlgs[0]
    d = Desktop(backend="uia").window(handle=h)
    rows = []
    for c in d.descendants():
        try:
            i = c.element_info
            if i.control_type in ("ListItem", "DataItem", "TreeItem", "Row") and (i.name or "").strip():
                rows.append((i.name.strip(), c.rectangle()))
        except Exception:
            continue
    return h, rows

def msgbox_text():
    """读取消息框文字；存在则返回文字，否则 None。"""
    from pywinauto import Desktop
    win = erp_win("云工贸")
    for h, cls, t, r in erp.dialogs(erp.hwnd_of(win)):
        if "Msg" in cls or "MessageBox" in cls:
            d = Desktop(backend="uia").window(handle=h)
            texts = []
            for c in d.descendants():
                try:
                    if c.element_info.control_type == "Text" and (c.element_info.name or "").strip():
                        texts.append(c.element_info.name.strip())
                except Exception:
                    pass
            return " ".join(texts), h
    return None, None

def close_msgbox():
    txt, h = msgbox_text()
    if h:
        win32gui.SetForegroundWindow(h); time.sleep(0.5)
        d = None
        from pywinauto import Desktop
        d = Desktop(backend="uia").window(handle=h)
        for c in d.descendants():
            try:
                if c.element_info.control_type == "Button":
                    click_center(c)
                    time.sleep(1.0)
                    return txt
            except Exception:
                continue
        keyboard.send_keys("{ENTER}")
        time.sleep(1.0)
    return txt

def pick_selector(send, chat_id, prefer, exclude=("待处理", "半成品"), ask_context=""):
    """在选择框中选行。prefer 为关键字（优先含数量>0的行）。
    失败时向群发候选列表并等待用户回复序号（最多等 5 分钟）。返回所选行名。"""
    for attempt in range(4):
        h, rows = dump_dialog_rows()
        # 关消息框（如"不能选择一类基础资料"）
        mb = close_msgbox()
        if mb:
            time.sleep(1.0)
            continue
        if not rows:
            time.sleep(1.5)
            continue
        # 解析数量：行名中最后一个数字
        def qty(nm):
            nums = re.findall(r"[\d.]+", nm)
            return float(nums[-1]) if nums else -1
        leaves = [(nm, rr) for nm, rr in rows
                  if not any(x in nm for x in exclude)]
        cands = [(nm, rr) for nm, rr in leaves if qty(nm) > 0]
        target = None
        if prefer:
            for nm, rr in leaves:
                if prefer in nm:
                    target = (nm, rr); break
        if target is None and cands:
            target = cands[0]
        if target:
            nm, rr = target
            win32gui.SetForegroundWindow(h); time.sleep(0.6)
            erp.click((rr.left + rr.right) // 2, (rr.top + rr.bottom) // 2)
            time.sleep(0.6)
            keyboard.send_keys("{ENTER}")
            time.sleep(2.5)
            # 若仍报一类错误，展开（按 Down+Right）重试
            mb = close_msgbox()
            if mb and "一类" in mb:
                keyboard.send_keys("{DOWN}{RIGHT}")
                time.sleep(2.0)
                continue
            return nm
        # 没有可判断的行：问用户
        listing = "\n".join("[%d] %s" % (i, nm) for i, (nm, _) in enumerate(rows))
        send(chat_id, "【开单】%s\n选择框里是这些行（序号+名称），回复序号选择：\n%s" % (ask_context, listing))
        ans = wait_reply(send, chat_id, timeout=300)
        if ans and ans.strip().isdigit() and int(ans.strip()) < len(rows):
            nm, rr = rows[int(ans.strip())]
            win32gui.SetForegroundWindow(h); time.sleep(0.6)
            erp.click((rr.left + rr.right) // 2, (rr.top + rr.bottom) // 2)
            time.sleep(0.6)
            keyboard.send_keys("{ENTER}")
            time.sleep(2.5)
            close_msgbox()
            return nm
        return None
    return None

def wait_reply(send, chat_id, timeout=600):
    """等待群里用户下一条回复。"""
    st = load_state()
    since = st.get("_wait_since") or time.strftime("%Y-%m-%d %H:%M:%S")
    end = time.time() + timeout
    while time.time() < end:
        time.sleep(10)
        try:
            msgs = wecom.read_replies(chat_id, since=since,
                                      until=time.strftime("%Y-%m-%d %H:%M:%S"))
        except Exception as e:
            log("read_replies err: %s" % e); continue
        new = [m for m in msgs if m["user_name"] != BOT_NAME and not m["content"].startswith("【")]
        if new:
            st["_wait_since"] = new[-1]["time"]
            save_state(st)
            return new[-1]["content"]
    return None

def get_bill_no(win):
    """从只读单据编号位置截图 OCR 不可用，改为读 UIA 文本。失败返回 '??'。"""
    try:
        for c in win.descendants():
            try:
                nm = (c.element_info.name or "").strip()
                if re.match(r"^[A-Z]{2,4}-\d{2}-\d{2}-\d{2,4}$", nm):
                    return nm
            except Exception:
                continue
    except Exception:
        pass
    return "??"

def do_billing(send, chat_id, order):
    """完整开单流程。order: dict(customer, stock, qty, price, dept, sender, warehouse, batch)"""
    cust = order["customer"]; stock = order["stock"]; qty = order["qty"]
    price = order.get("price"); dept = order.get("dept"); sender = order.get("sender")
    wh = order.get("warehouse"); batch = order.get("batch", "888888-5")

    if not ensure_login():
        send(chat_id, "【开单】ERP 启动/登录失败，请人工检查后重发指令")
        return False
    win = open_bill()
    hwnd = erp.hwnd_of(win)

    # 客户（含部门判定）
    if not dept:
        dept = "唯亿公司" if "唯亿" in cust else None
    # 明细：存货
    x, y = (COLS["存货编号"][0] + COLS["存货编号"][1]) // 2, ROW1_Y
    type_into(x, y, stock, hwnd=hwnd, wait=3.0)
    # 仓库（明细行仓库单元格回车打开选择框）
    xw = (COLS["仓库全名"][0] + COLS["仓库全名"][1]) // 2
    erp.click(xw, ROW1_Y, dbl=True, hwnd=hwnd); time.sleep(0.8)
    keyboard.send_keys("{ENTER}"); time.sleep(2.5)
    picked = pick_selector(send, chat_id, prefer=wh, ask_context="选择发货仓库")
    if picked is None:
        send(chat_id, "【开单】仓库选择失败/超时，单据停留在填写中，请人工检查")
        return False
    # 批号
    xb = (COLS["批号"][0] + COLS["批号"][1]) // 2
    type_into(xb, ROW1_Y, batch, hwnd=hwnd)
    # 数量
    xq = (COLS["数量"][0] + COLS["数量"][1]) // 2
    type_into(xq, ROW1_Y, str(qty), hwnd=hwnd)
    # 单价（指令给了价格才覆盖；系统默认价保留）
    if price:
        # 单价列在数量右侧，用 UIA 找列头不可行，按数量右侧 +101px（列宽实测）
        type_into(xq + 101, ROW1_Y, str(price), hwnd=hwnd)
    # 表头：经办人/部门/送货人
    # 经办人从 config 的填写规则读取（若为空则留空）
    agent = CONFIG.get("填写规则", {}).get("经办人默认值", "")
    if agent and "示例" not in agent and "按你公司" not in agent:
        xo, yo = HDR["经办人"]; type_into(xo + 40, yo, agent, hwnd=hwnd, dbl=False, wait=2.5)
    xd, yd = HDR["部门"]
    erp.click(xd + 40, yd, hwnd=hwnd, dbl=False); time.sleep(0.8)
    keyboard.send_keys(dept or "公司", with_spaces=True); time.sleep(2.0)
    keyboard.send_keys("{ENTER}"); time.sleep(2.0)
    picked_dept = pick_selector(send, chat_id, prefer=dept, ask_context="选择部门")
    if picked_dept is None:
        send(chat_id, "【开单】部门选择失败/超时，请人工检查")
        return False
    xs, ys = HDR["送货人"]
    if sender:
        type_into(xs + 40, ys, sender, hwnd=hwnd, dbl=False)
    # 摘要 = 单据编号最后两位
    bill_no = get_bill_no(win)
    if bill_no != "??":
        xm, ym = HDR["摘要"]
        type_into(xm + 40, ym, bill_no[-2:], hwnd=hwnd, dbl=False)
    # 打印对话框
    erp.click(*PRINT_BTN, hwnd=hwnd)
    time.sleep(5)
    amount = "单价%s" % (price or "默认")
    send(chat_id, "【开单完成】单号 %s\n客户 %s｜存货 %s｜数量 %s｜%s｜仓库 %s\n已停在打印对话框（未保存）。\n回复「打印」出纸，回复「取消」放弃。"
         % (bill_no, cust, stock, qty, amount, picked))
    # 等打印确认
    ans = wait_reply(send, chat_id, timeout=600)
    if ans and ("打印" in ans or "确定" in ans or "是" in ans):
        # 打印机已是 LQ-635K 时直接确定；此处点打印对话框确定按钮（回车）
        erp.force_front(hwnd); time.sleep(0.5)
        keyboard.send_keys("{ENTER}")
        time.sleep(3)
        send(chat_id, "【打印】已发送到打印机")
        return True
    else:
        send(chat_id, "【开单】未打印。单据停在打印对话框（未保存），可人工处理")
        return True

# ---------------- 指令解析 ----------------

def parse_order(text, send, chat_id):
    # 去掉 @机器人 前缀
    t = re.sub(r"@[\S]+", " ", text).strip()
    parts = t.split()
    if len(parts) < 3:
        send(chat_id, "【用法】@开单机器人 客户 短编号 数量 [单价] [部门] [送货人]")
        return None
    cust, code, qty = parts[0], parts[1], parts[2]
    mapping = CONFIG.get("业务规则", {}).get("编号映射", {})
    full = mapping.get(code)
    if not full:
        send(chat_id, "【开单】编号 %s 不在对照表里。请回复：映射 %s=完整存货编号" % (code, code))
        ans = wait_reply(send, chat_id, timeout=300)
        m = re.search(r"=\s*(\S+)", ans or "")
        if not m:
            return None
        full = m.group(1)
        mapping[code] = full
        save_config_mapping(mapping)
        send(chat_id, "【开单】已记录映射 %s → %s" % (code, full))
    order = {"customer": cust, "stock": full, "qty": qty}
    rest = parts[3:]
    if rest:
        if re.match(r"^[\d.]+$", rest[0]):
            order["price"] = rest.pop(0)
    if rest:
        order["dept"] = rest.pop(0)
    if rest:
        order["sender"] = rest.pop(0)
    return order

def save_config_mapping(mapping):
    CONFIG.setdefault("业务规则", {})["编号映射"] = mapping
    json.dump(CONFIG, open(os.path.join(SKILL, "assets", "config.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)

# ---------------- 主循环 ----------------

def handle_message(send, chat_id, m, st):
    text = m["content"]
    t = re.sub(r"@[\S]+", " ", text).strip()
    if t.startswith("映射"):
        m2 = re.search(r"(\S+)\s*=\s*(\S+)", t)
        if m2:
            mapping = CONFIG.get("业务规则", {}).get("编号映射", {})
            mapping[m2.group(1)] = m2.group(2)
            save_config_mapping(mapping)
            send(chat_id, "已记录映射 %s → %s" % (m2.group(1), m2.group(2)))
        return
    if t.startswith("状态"):
        win = erp_win("云工贸")
        send(chat_id, "ERP: %s" % ((win.window_text() if win else "未运行"),))
        return
    if t.startswith("继续") and st.get("pending"):
        # 挂起单重跑
        order = st["pending"]; st["pending"] = None; save_state(st)
        send(chat_id, "【开单】继续处理: %s %s %s" % (order["customer"], order["stock"], order["qty"]))
    elif t.startswith("取消"):
        st["pending"] = None; save_state(st)
        send(chat_id, "已取消挂起的单")
        return
    else:
        order = parse_order(text, send, chat_id)
        if not order:
            return
    try:
        do_billing(send, chat_id, order)
    except Exception as e:
        log("billing error: %s\n%s" % (e, traceback.format_exc()))
        st["pending"] = order; save_state(st)
        send(chat_id, "【开单】执行出错: %s\n已挂起，回复「继续」重试，或人工处理" % str(e)[:200])

def main():
    st = load_state()
    if "seen" not in st:
        st = {"seen": {}, "_wait_since": time.strftime("%Y-%m-%d %H:%M:%S")}
        save_state(st)
    log("watcher started, bot=%s" % BOT_NAME)
    uid = wecom.whoami()["userid"]
    while True:
        try:
            now = time.strftime("%Y-%m-%d %H:%M:%S")
            # 群聊列表（有近期消息的群）
            out = subprocess.run([wecom.CLI, "chat", "groups", "list",
                                  "--begin-time", (time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(time.time() - 3600))),
                                  "--end-time", now],
                                 capture_output=True, text=True, encoding="utf-8",
                                 errors="replace",
                                 env=dict(os.environ, WECOM_CLI_CONFIG_DIR=wecom.CONFIG_DIR), timeout=60)
            txt = out.stdout[out.stdout.find("{"):] if out.stdout.find("{") >= 0 else out.stdout
            groups = json.loads(txt) if txt.strip().startswith("{") else {}
            for g in groups.get("chats", []):
                gid = g.get("chat_id") or g.get("id")
                if not gid:
                    continue
                since = st["seen"].get(gid) or st.get("_wait_since") or now
                msgs = wecom.read_replies(gid, since=since, until=now)
                for m in msgs:
                    if m["user_name"] == BOT_NAME or m["content"].startswith("【"):
                        continue
                    if BOT_NAME not in m["content"]:
                        continue  # 只响应 @机器人
                    st["seen"][gid] = m["time"]
                    save_state(st)
                    log("group cmd from %s: %s" % (m["user_name"], m["content"]))
                    handle_message(lambda t, cid=gid: wecom.send(cid, t), gid, m, st)
        except Exception as e:
            log("loop error: %s" % e)
        time.sleep(POLL_SEC)

if __name__ == "__main__":
    main()
