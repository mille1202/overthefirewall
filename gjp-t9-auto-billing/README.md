# 管家婆云工贸T9 自动开单 Skill

把「管家婆云工贸T9」（GraspStdT9 / GraspCloudERP 桌面客户端）的自动化能力封装成一个 WorkBuddy Skill：自动登录、Shift+F7 开销售单、逐字段填单、企业微信确认、打印不保存。

> 本仓库是**脱敏分发版**：登录密码、公司/操作员等个人信息已用占位符替换，实际使用时需本地配置。脚本里的实测坐标基于 2560×1440 全屏 ERP，换机器/分辨率需重测。

---

## 一、这是什么 / 能做什么

- **自动登录**：识别内嵌 IE 登录页，填密码 → 回车带出账套 → 点登录。
- **自动开销售单**：打开单据、填客户/经办人/部门/仓库/批号/数量/单价/摘要。
- **企业微信确认**：送货人、部门、编号映射、库存不足等通过企微问答确认。
- **打印不保存**：停在打印对话框，选 EPSON LQ-635K ESC/P2 出纸，**一律不点保存**。

典型用法：在 WorkBuddy 里说「力通 A0755 200kg 唯亿公司」，机器人自动完成开单并停在打印对话框。

---

## 二、最重要的一条原理：ERP 绝不能由工具启动（闪退根因）

这是整个项目调试最久、也最容易踩的坑，务必先看懂：

**现象**：自动化登录后，ERP 用得好好的，过一会儿（往往在我方一轮任务结束时）就闪退消失。

**根因**：本环境（WorkBuddy 工具会话）在每一轮任务（turn）结束时，会回收这一轮内由工具间接创建的所有进程。只要 ERP 是在某一轮里由工具通过 `subprocess.Popen` / `Start-Process` / `explorer.exe` spawn 启动的，无论是否加 `CREATE_BREAKAWAY_FROM_JOB` / `DETACHED_PROCESS` 脱离进程树，都会被连带杀掉。**这是平台级进程回收，脚本层无法绕过。** 登录本身每次都成功，闪退与登录无关。

**结论（铁律）**：
- ERP 必须由**用户手动双击脚本**启动（在用户自己的操作里启动，不属于任何 turn 的任务进程），才能稳定存活。实测跨多轮、13 分钟以上无闪退。
- 工具侧只做「对已运行 ERP 的操作」（登录、开单、填单、打印），**绝不自行启动 ERP**。
- `watcher.py` 也已遵守此律：ERP 不在时只提示用户双击 `ERP_login.bat`，不自行拉起。

**已废弃**：`full_login.py`（早期版本，内部 Popen 启动 ERP，会闪退）——仓库不收录，仅在此说明避免重蹈覆辙。

---

## 三、目录结构

```
gjp-t9-auto-billing/
├── SKILL.md                  # WorkBuddy Skill 定义（触发词、约束）
├── README.md                 # 本文件：原理 + 使用
├── references/
│   └── workflow.md           # 完整四阶段流程 + 登录铁律
├── assets/
│   ├── config.json           # 坐标、字段映射、填写/业务规则、已知坑
│   └── login.example.json    # 登录信息模板（复制为 login.json 后填写）
└── scripts/
    ├── ERP_login.bat         # ★ 一键启动+登录（用户双击，唯一稳定方案）
    ├── login_only.py         # 只登录不启动（bat 内部调用）
    ├── login_via_explorer.py # explorer spawn+登录，仅应急（turn 结束可能仍被回收）
    ├── erp.py                # 公共方法：窗口查找/置顶/点击/弹窗枚举/截图
    ├── fill_bill.py          # 分步填单 CLI
    ├── open_bill.py          # Shift+F7 开销售单
    ├── wecom.py              # 企业微信 CLI 封装（发送/读回复/身份）
    └── watcher.py            # 企微群 @机器人 即时开单守护（15 秒轮询）
```

---

## 四、安装与配置（下次调用步骤）

### 1. 安装为 WorkBuddy Skill
把整个仓库目录放到用户级 Skill 目录：
```
C:\Users\<你的用户名>\.workbuddy\skills\gjp-t9-auto-billing\
```
（或项目级 `<workspace>/.workbuddy/skills/`）。之后 WorkBuddy 会根据 SKILL.md 的触发词自动加载。

### 2. 配置登录信息
```
复制 assets/login.example.json 到仓库根目录，改名为 login.json，填入真实信息：
{
  "password": "你的ERP密码",
  "company": "你的公司",
  "operator": "操作员",
  "account_set": "账套号"
}
```
`login.json` 已在 `.gitignore` 中，不会被提交。

### 3. 配置环境
- Python 依赖：`pywinauto`、`pywin32`、`pillow`（脚本默认用 `D:\python\python.exe`，也可在 bat 里改为 `python`）。
- ERP 可执行文件：`D:\GraspServer\GMCloud\GraspCloudERP.exe`（路径写在 bat 里，按需改）。
- 打印机：EPSON LQ-635K ESC/P2。
- 企业微信：WorkBuddy 的 `wecom` 连接器需已连接（wecom.py 自动定位 CLI）。
- 坐标：`assets/config.json` 基于 2560×1440 全屏；换分辨率需重测各坐标。

### 4. 日常使用
1. **双击 `scripts/ERP_login.bat`** 启动并登录 ERP（这是稳定的入口）。
2. 在 WorkBuddy 里发开单指令，如：`力通 A0755 200kg 唯亿公司`。
3. 机器人按 `references/workflow.md` 的流程开单；需要确认时通过企微提问。
4. 停在打印对话框，核对后打印，**不保存**。

---

## 五、技术原理拆解

### 登录页为什么特殊
ERP 登录页是 Delphi 程序内嵌的 IE 控件，DOM 读取返回 `E_NOINTERFACE`，无法用浏览器自动化。改用 **UIA（pywinauto uia 后端）**，按 `automation_id` **后缀**匹配控件（`edtConfirmPassword3` 密码框、`btnLogOn2` 登录按钮）——前缀每次启动会变，只能按后缀找。

密码框是安全控件，`get_value()` 恒为空，不能用它判断是否填入，以截图圆点数为准。填密码后 **`{ENTER}`** 才会带出账套，再 `invoke()` 登录按钮。

### 模态弹窗是万恶之源
`TfrmDSelector` / `TfrmKSelector` / `TfrmMessageBox` 这类弹窗经常**弹在 WorkBuddy 窗口后面**，此时主窗 `enabled=False`，所有点击/输入静默失效（看起来像"没反应"）。对策：任何操作前用 `erp.dialogs()` 枚举弹窗，先处理；每次点击前 `force_front()` 置顶 ERP。禁用 ESC 关弹窗（会连销售单标签一起关），一律点确定按钮。

### 填单的坐标法
存货编号、仓库、批号、数量等单元格在表格里，**必须双击**才能输入；列定位用实测 X 区间（见 config），单击+TAB 走位不可靠。存货编号输入完整编号后自动带出全名/单位/默认单价。仓库/部门选择框要下钻到明细行，选顶层一类节点会报「不能选择一类基础资料」。

### 打印
Delphi `TComboBox` 不支持键入匹配，必须展开下拉后按列表项坐标点选 `EPSON LQ-635K ESC/P2`。

### 企业微信通道
`wecom.py` 自动定位 wecom-cli.exe 与配置目录，封装了 `whoami` / `send` / `read_replies`。注意：只能拉最近 7 天消息；单聊 userid 等内部 ID 不得出现在给用户的回复里。watcher.py 用 15 秒轮询群消息，识别 `@开单机器人` + 指令触发开单。

---

## 六、已知坑清单（详见 config.json 的「坑」字段）

1. 模态弹窗藏在 WorkBuddy 窗口后 → 主窗 enabled=False 时输入静默失效 → 先 `dialogs()` 处理。
2. ERP 中部被 WorkBuddy 窗口遮挡 → 每次点击前 `force_front`。
3. ESC 会直接关销售单标签 → 禁用，点确定按钮。
4. 明细单元格必须双击才能输入。
5. 列定位用实测 X 区间，不要用 Tab 走位。
6. 打印机下拉不支持键入匹配，必须点选。
7. 仓库/部门选择框必须下钻到明细行。
8. **ERP 绝不能由工具启动**（见第二节闪退根因）。

---

## 七、约束（违反会污染正式账套）

- **禁止点保存**，一律只打印。
- 价格用系统默认，无默认值时停下问用户，不自行定价。
- 仓库只选有库存的明细仓，排除待处理/半成品；库存不足需用户确认后才照单开。
- 部门指我司主体（非客户），无法判断时问用户。

---

## 八、免责与隐私

- 本仓库为个人自动化工具，密码与业务信息已脱敏；请勿把填好的 `login.json` 提交或分享。
- 自动化操作有风险，首次使用建议空跑核对截图，确认无误再打印。
