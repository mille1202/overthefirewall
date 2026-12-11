# -*- coding: utf-8 -*-
"""企业微信确认通道（wecom-cli 封装）。

依赖: wecom 连接器已连接（WorkBuddy 内自动提供 CLI 与 WECOM_CLI_CONFIG_DIR）。
用法:
    from wecom import send, read_replies
    send("这单送货人写什么？1 货拉拉 / 2 自提")
    replies = read_replies(since="2026-11-13 14:50:00")  # 读取该时刻之后的新消息
"""
import json, os, subprocess

# CLI 由 WorkBuddy wecom-unified 插件提供，按实际版本路径查找
def _find_cli():
    base = os.path.expanduser(r"~\.workbuddy\plugins\cache\workbuddy-wecom-unified")
    hits = []
    for root, dirs, files in os.walk(base):
        for f in files:
            if f == "wecom-cli.exe" and "win32-x64" in root:
                hits.append(os.path.join(root, f))
    if not hits:
        raise RuntimeError("未找到 wecom-cli.exe，请确认 wecom 连接器已安装")
    return sorted(hits)[-1]  # 取版本号最大的路径


def _find_config_dir():
    base = os.path.expanduser(r"~\.workbuddy\connectors")
    if not os.path.isdir(base):
        raise RuntimeError("未找到 wecom 连接器配置目录")
    for root, dirs, files in os.walk(base):
        if os.path.basename(root) == "wecom-cli" and "personal" in dirs:
            return os.path.join(root, "personal")
    raise RuntimeError("未找到 WECOM_CLI_CONFIG_DIR（personal 目录）")


CLI = _find_cli()
CONFIG_DIR = _find_config_dir()


def _run(args, timeout=60):
    env = dict(os.environ)
    env["WECOM_CLI_CONFIG_DIR"] = CONFIG_DIR
    p = subprocess.run([CLI] + args, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", env=env, timeout=timeout)
    if p.returncode != 0:
        raise RuntimeError("wecom-cli 失败: %s %s" % (p.stdout[-500:], p.stderr[-500:]))
    return p.stdout


def whoami():
    """返回 {'bot': 机器人名, 'user': 授权用户名, 'userid': 用户ID}。

    userid 仅内部使用（单聊 chat-id），不得在回复中展示。"""
    out = _run(["identity", "whoami"])
    txt = out[out.find("{"):] if out.find("{") >= 0 else out
    d = json.loads(txt)
    ctx = d.get("extra_identity_context", "")
    def grab(key):
        i = ctx.find(key)
        if i < 0: return None
        seg = ctx[i:i + 200]
        return seg.split("：")[1].split("\n")[0].strip()
    name = grab("授权真人用户身份")
    # 名字与 ID 分行解析
    lines = [l.strip() for l in ctx.splitlines() if l.strip()]
    user_name, user_id = None, None
    for i, l in enumerate(lines):
        if l.startswith("名字") and user_name is None:
            after = lines[i + 1] if i + 1 < len(lines) else ""
            if after.startswith("ID"):
                user_name = l.split("：")[1].strip()
                user_id = after.split("：")[1].strip()
    return {"user": user_name, "userid": user_id}


def send(chat_id, text):
    """向单聊（chat_id=对方 userid）或群聊发送文本消息。"""
    _run(["message", "send", "--chat-id", chat_id, "--msg-type", "text",
          "--text", json.dumps({"content": text}, ensure_ascii=False)])


def read_replies(chat_id, since, until=None):
    """拉取单聊消息列表（最近 7 天内）。since/until 格式 YYYY-MM-DD HH:MM:SS。

    返回 [{user_name, time, content}, ...]，按时间正序。"""
    import datetime
    until = until or datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    out = _run(["chat", "messages", "list", "--chat-id", chat_id,
                "--begin-time", since, "--end-time", until], timeout=120)
    txt = out[out.find("{"):] if out.find("{") >= 0 else out
    d = json.loads(txt)
    msgs = []
    for m in d.get("messages", []):
        if m.get("msg_type") == "text":
            msgs.append({
                "user_name": m.get("user_name"),
                "time": m.get("send_time"),
                "content": (m.get("text") or {}).get("content", ""),
            })
    msgs.sort(key=lambda x: x["time"] or "")
    return msgs
