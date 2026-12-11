# 管家婆T9 自动开单完整流程

## 前置条件

- Python 依赖：`pywinauto`、`pywin32`、`pillow`（本机 `D:\python\python.exe` 已装）
- WorkBuddy 的 `wecom` 连接器已连接（企业微信确认用）
- 配置文件：`assets/config.json`（坐标与规则；换机器/分辨率需重测坐标）

## 阶段 0：登录（若 ERP 未运行/未登录）

**铁律（2026-12-11 最终定论，务必遵守）：ERP 绝不能由 WorkBuddy 工具（本会话的 Bash/PowerShell 命令）启动。**
只要 ERP 是在某一轮 turn 内由工具间接启动的（无论 `subprocess.Popen`、`Start-Process`、`explorer.exe` spawn、还是加 `CREATE_BREAKAWAY_FROM_JOB`/`DETACHED_PROCESS` 脱离进程树），该轮 turn 结束时平台会回收这一轮创建的所有进程，ERP 必被连带杀掉——表现就是"登录后没多久闪退"。这是平台级进程回收，脚本层无法绕过。登录本身每次都成功，闪退与登录无关。

**正确做法：让用户自己双击一键脚本启动+登录**（在用户自己的操作里启动，不属于任何 turn 的任务进程，不会被回收）：
- 一键脚本：`scripts/ERP_login.bat`（工作区根目录也放了一份）
  内容 = `start "" D:\GraspServer\GMCloud\GraspCloudERP.exe` → 调 `login_only.py` 自动登录。
- 用户双击后自动完成「启动 → 填密码 → 回车带账套 → 点登录 → 进主界面」，无需手输密码（密码在 `login.json`）。
- 实测：用户双击后 ERP 稳定存活，跨多轮 turn、13 分钟以上无闪退。

**工具侧只做"对已运行 ERP 的操作"，不做启动。** 若发现 ERP 没开或没登录：
1. 先用 `Get-Process GraspStdT9` 确认；若未登录，请用户双击 `ERP_login.bat`。
2. 若用户不方便，可用 `login_via_explorer.py`（explorer spawn + 登录，见 scripts/）——但**仅能保证当轮可用，turn 结束仍可能被回收**，不作为稳定方案，仅应急。
3. `login_only.py`：只登录不启动，前提是 ERP 已在登录页。UIA 按 auto_id 后缀 `edtConfirmPassword3` 填密码 → `{ENTER}` 带出账套 → `btnLogOn2.invoke()` → 轮询标题含「管家婆云工贸T9」。结果看 `login_only.log` / `login_only_result.txt`。
4. 若卡在登录页：先 `Stop-Process` 清掉 Grasp 进程，再让用户重新双击 bat。

**遗留资产（勿用，`full_login.py` 会闪退）**：`full_login.py` 用 `subprocess.Popen` 启动 ERP，已证实会被 turn 回收，保留仅作历史参考。任务状态显示 failed 是 `raise SystemExit(0)` 误判。

## 阶段 1：打开销售单

```
python scripts/open_bill.py
```

成功标志：主窗标题含 `[销售单]`。失败时先查 `erp.dialogs()` 是否有弹窗。

## 阶段 2：收集开单信息（企业微信确认）

必需要素：客户简称、存货编号（短编号按对照表映射，缺映射时问用户）、数量。
需确认的点（按 `assets/config.json` 填写规则判断）：

- 送货人（货拉拉/自提）→ 未知则问
- 部门归属（唯亿公司/立邦公司）→ 客户简称含「唯亿」自动判唯亿公司，否则问
- 价格 → 用系统默认；若默认单价为空则停下问
- 库存 → 仓库选择框里看可发明细仓数量；不足时告知差额，用户确认后才照单开

企业微信交互（`scripts/wecom.py`）：

```python
from wecom import send, read_replies, whoami
uid = whoami()["userid"]            # 内部使用，不得在回复中展示
send("【开单确认】力通 A0755 200kg\n1) 送货人：货拉拉？ 2) 部门：唯亿公司？")
# 记录 send 前的时间戳，稍后：
replies = read_replies(uid, since="2026-11-13 14:50:00")  # 取该时刻后的新回复
```

注意事项：消息仅能拉取最近 7 天；`send` 与 `read_replies` 都走 wecom-cli，环境变量由封装自动处理。

## 阶段 3：逐项填单（每步截图核验后再进行下一步）

表头与明细都通过 `scripts/fill_bill.py` 分步执行：

| 顺序 | 命令 | 说明 |
|---|---|---|
| 1 | `customer <简称>` | 输入关键字回车选第一条候选，结算单位自动跟随 |
| 2 | `field 经办人坐标对应字段 ...` | 见 config.json 字段名映射 |
| 3 | `stock <完整编号>` | 自动带出全名/单位/默认单价 |
| 4 | 仓库：`cell 仓库全名 ''` + Enter 触发 TfrmKSelector → `dialog` 读行 → `pickrow <文本>` | 需下钻到明细仓；看数量列选有货的；排除待处理/半成品 |
| 5 | `cell 批号 <批号>` | 默认 888888-5 |
| 6 | `cell 数量 <n>` | |
| 7 | 部门/送货人/摘要 | 部门走 TfrmDSelector（`dialog`+`pickrow`）；摘要=单据编号最后两位 |

每条命令执行后检查输出：
- `main_enabled=False` → 有隐藏模态弹窗，必须先处理；
- `dialogs` 含 `TfrmMessageBox` → 读其文字（常为「不能选择一类基础资料」等），点确定按钮关闭（**禁用 ESC**，会连单据一起关）；
- 截图人工核验值是否真正填入（输入静默失效是常见现象）。

## 阶段 4：核对与打印（不保存）

1. 全屏截图核对：表头、明细行、合计金额 = 数量×单价。
2. `python scripts/fill_bill.py print` → TfmPrintDialog 弹出。
3. 打印机切换为 **EPSON LQ-635K ESC/P2**：Delphi TComboBox **不支持键入匹配**，必须展开下拉后按列表项坐标点选。
4. 点「确定」前向用户确认（或按用户指示直接打印）。

**绝对禁止点击「保存」按钮——用户要求一律不保存，仅打印。**
