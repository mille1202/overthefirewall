---
name: gjp-t9-auto-billing
description: 管家婆云工贸T9 自动开单助手。当用户要求在管家婆云工贸T9（GraspStdT9/GraspCloudERP 桌面客户端）里自动登录、开销售单、填表头与明细、选仓库/批号、打印单据，或要求通过企业微信确认开单信息（送货人/部门/数量/价格）时使用。触发词：管家婆、云工贸、T9、开单、销售单、自动登录、企微确认。
agent_created: true
---

# 管家婆云工贸T9 自动开单

## 概述

本技能封装了在本机（2560x1440）实测跑通的「管家婆云工贸T9」桌面客户端自动化能力：UIA 登录、Shift+F7 开销售单、pywinauto 逐字段填单、企业微信双向确认、打印不保存。适用于销售开单场景；**铁律：一律不点保存，只打印**。

## 核心资产

- `scripts/ERP_login.bat` — **一键启动+登录（唯一稳定方案）**：让用户双击，在 turn 之外启动 ERP 并自动登录
- `scripts/login_only.py` — 只登录不启动（配合已打开的登录页）
- `scripts/login_via_explorer.py` — explorer spawn+登录，仅应急（turn 结束可能被回收）
- `scripts/erp.py` — 公共方法：窗口查找、force_front 置顶、真实点击、模态弹窗枚举（`dialogs()`）、截图裁剪
- `scripts/fill_bill.py` — 分步填单 CLI：`customer`/`stock`/`cell`/`field`/`dialog`/`pickrow`/`print`
- `scripts/wecom.py` — 企业微信确认通道：`send`/`read_replies`/`whoami`
- `assets/config.json` — 实测坐标、字段映射、填写规则、已知坑（**换机器/分辨率必须重测坐标**）
- `references/workflow.md` — 完整四阶段流程（登录 → 开单 → 企微确认填单 → 核对打印）

## 使用流程

0. **登录铁律**：ERP 绝不能由本会话工具启动——凡本轮 turn 内由工具启动的 ERP，turn 结束必被平台回收（闪退）。若 ERP 未开/未登录，请用户双击 `scripts/ERP_login.bat`；工具只操作已运行的 ERP。详见 workflow.md 阶段 0。
1. **先读 `references/workflow.md`**，按四阶段顺序执行；每一步操作后用截图核验，不要连续盲跑。
2. 任何操作前检查 `erp.main_enabled()`；为 False 时必有模态弹窗藏在 WorkBuddy 窗口后面，先 `erp.dialogs()` 找到并处理，否则所有点击输入静默失效。
3. 每次点击/输入前必须 `force_front` 置顶 ERP（`erp.click(hwnd=...)` 已内置）。
4. 缺少对照表（短编号→完整存货编号）或需要确认送货人/部门/库存不足时，用 `scripts/wecom.py` 发到用户企业微信，读取回复后继续。
5. 结束时停在打印对话框，打印机选 EPSON LQ-635K ESC/P2（展开下拉按位置点选，不支持键入匹配），确认后才出纸。

## 关键约束（违反会污染正式账套）

- **禁止点击保存**；ESC 会直接关闭销售单标签，禁用 ESC 关弹窗，改点确定按钮。
- 价格用系统默认售价，无默认值时停下询问，不得自行定价。
- 仓库只选有库存的明细仓，排除待处理/半成品；库存不足需用户确认后才允许负库存开单。
- 单聊 userid 等内部 ID 不得出现在给用户的回复中，只用可读名称。
