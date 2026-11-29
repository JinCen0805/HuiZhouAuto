# 惠州项目 · 采购前置流程自动化（纯 UI）

本项目用 **Python + Playwright + Pytest** 在浏览器里完成惠州项目采购前置流程：
采购申请 → 纪检分配监督员 → 分包 → 调研公告 → 供应商响应 → 资格性审查 → 专家抽取 →
线下论证 → 采购需求书编制 → 审计 → 三方需求审查 → 采购方式分配 → 采购执行申请 →
执行审批。全链成功后采购申请单状态为 **采购中（status=9）**，采购执行项目离开审批中（A6）。

> **架构约定（2026-11-29 起）：纯 UI。**
> 登录、业务操作、状态断言、审批待办定位**全部通过页面完成**，自动化主链**不直调任何业务接口**
> （`BrowserSession.api()` 会直接抛错，防止链路里偷偷调接口）。`api/` 下只保留结果核对工具
> 用的只读封装。支持**本地全栈**与**线上测试环境**两种运行方式。

## 1. 关键特性

| 能力 | 实现方式 |
|---|---|
| 登录 | 登录页填账号/密码，验证码用 **ddddocr OCR**（失败自动换图重试），选平台卡片/角色进入；成功后缓存会话 47h |
| 业务操作 | 全部页面操作（列表行按钮、Layui 弹窗/下拉/单选、OnlyOffice 编辑器、WebUploader 上传） |
| 状态断言 | 读各模块列表「状态」列文案（如 待分保 / 待调研 / 待审计 / 采购中），不查接口 |
| 审批待办 | 审批工作台待办列表按「申请编号 + 流程名称 + 任务名称」定位行并办理 |
| 专家抽取 | 规划→勾选→**手工拨号登记**（无 mock 电话回调） |
| 需求书 / 审计报告 | OnlyOffice 真实在线编辑器保存（本地需 onlyoffice 容器） |
| 断点续跑 | 按页面状态文案自动定位起始步骤，或 `--from` 指定 |

## 2. 运行前提

- Windows 10/11，Python 3.12；
- 本地全栈：`D:\Desktop\HuiZhouProject`（用 `start-local-project.cmd` 启动，入口
  `http://127.0.0.1/HospitalProcurement/index.html`），其中 **OnlyOffice 容器**（18099）需启动；
- 或线上测试环境入口（如 `http://172.16.29.215`），并具备各角色测试账号；
- 依赖：Playwright Chromium、`ddddocr`（验证码 OCR）。

## 3. 安装

```powershell
git clone https://github.com/JinCen0805/HuiZhouAuto.git
cd HuiZhouAuto\automation_py
python -m pip install -r requirements.txt
python -m playwright install chromium
```

> 若使用系统 Python 且不希望装进全局环境，可单独用户级安装 OCR 依赖：
> `python -m pip install --user ddddocr`。

## 4. 配置账号密码

```powershell
cd D:\Desktop\HuiZhouAuto\automation_py
Copy-Item .env.local.example .env.local
```

密码键名规则：`HP_PASSWORD_<账号大写，- 换 _>`，例如 `HP_PASSWORD_CBBM1`、`HP_PASSWORD_ZHAOLIU`、
`HP_PASSWORD_SJYJ`、`HP_PASSWORD_SJBZR`、`HP_PASSWORD_YBJCSGYS1`。`.env.local` 已被 Git 忽略，
禁止提交、粘贴到文档或日志。

## 5. 本地环境运行

```powershell
# 1) 启动本地全栈（另开窗口；首次较慢）
D:\Desktop\HuiZhouProject\start-local-project.cmd

# 2) 启动 OnlyOffice（S15/S16 编辑器保存需要）
cd D:\Desktop\HuiZhouProject
powershell.exe -NoProfile -ExecutionPolicy Bypass -File '.\db\infra\local-stack\local-stack.ps1' restart-service -Service onlyoffice

# 3) 自检 + 页面冒烟（只读，不创建业务数据）
cd D:\Desktop\HuiZhouAuto\automation_py
python scripts/env_check.py
python -m pytest -q tests/smoke

# 4) 跑一条全链（默认本地：入口 127.0.0.1，无需 HP_* 环境变量）
python scripts/run_full_chain.py --purchase-method 2 --project-name "本地联调-比选采购-001"
```

本地没有真实业务数据时，预算计划可能被反复跑数消耗完（表现为 S01 报“首个储备项目不存在或
不可引用”），可用种子脚本恢复：

```powershell
python scripts/seed_local_plan.py --count 3     # 给承办部门种入可发起预算计划
```

## 6. 切换到线上环境

在**当前 PowerShell 窗口**执行：

```powershell
$env:HP_ENV='online'
$env:HP_BASE_URL='http://172.16.29.215'
$env:HP_ALLOW_ONLINE_WRITES='1'
```

| 变量 | 作用 |
|---|---|
| `HP_ENV` | `online` 表示线上环境（默认 local） |
| `HP_BASE_URL` | 线上入口地址 |
| `HP_ALLOW_ONLINE_WRITES` | 线上写操作授权开关；不设置时全链拒绝执行 |

切换后先跑只读检查（不会创建业务数据）：

```powershell
python scripts/env_check.py          # 环境/服务自检（工具脚本，走只读接口）
python -m pytest -q tests/smoke      # 页面冒烟（纯 UI 登录 + 16 个页面渲染）
```

## 7. 跑数流程（线上）

`run_full_chain.py` 一次只跑一条采购申请，跑完退出；多条请按顺序重复执行（**不要并发**）。

```powershell
# 1) 环境自检（只读）
python scripts/env_check.py

# 2) 跑前预检（只读）：名字未被占用、兼容预算计划够用、经办人在候选里
python scripts/probe_online_precheck.py --plan-count 3 --name "医院检验试剂及配套耗材年度框架采购项目"

# 3) 执行全链（每条约 8~9 分钟）
python scripts/run_full_chain.py `
  --project-name "医院检验试剂及配套耗材年度框架采购项目" `
  --purchase-method 1 --plan-count 3

# 4) 跑后核对（只读）：状态、唯一性、子包/计划数、采购方式、执行经办人
python scripts/verify_online_result.py --code "<申请单号>" --expect-method 1 --expect-plans 3
```

> 跑数不产生文档改动：不写 `PROGRESS.md`、不提交。结果以 `automation_py/reports/<runId>/`
> 下的 `report.json` / `report.html` 和运行输出为准。

默认行为：承办干事 `cbbm1`，采购执行经办人“采购办经办人”，失败重试 1 次。
每条全链约 **8~9 分钟**（纯 UI 需逐个账号走登录页），其中约 3~4 分钟是业务等待
（调研征集截止、论证开始时间、执行项目审批完成同步）。

### 常用参数

| 参数 | 作用 | 默认 |
|---|---|---|
| `--project-name` | 采购申请名称（每次必须**未被占用**） | 运行编号 + “全链” |
| `--purchase-method` | 采购方式：1/2/3/4/7 | 2 比选采购 |
| `--in-hospital-price-type` | 方式 7 的议比价方式：1 院内议价，2 院内比价 | 1 |
| `--uniqueness-attachment` | 方式 4 的唯一性论证会议纪要 PDF | 内置示例文件 |
| `--applicant` | 承办干事账号 | `cbbm1` |
| `--handler` | 采购执行经办人姓名或账号 | 采购办经办人 |
| `--run-id` | 运行编号，同时决定报告目录 | 自动生成 |
| `--plan-count` | 一条申请单使用的预算计划数；>1 时走“组合发起”并生成对应子包 | 1 |
| `--plan-keyword` | 组合发起前按预算计划名称过滤 | 不过滤 |
| `--from` | 指定起始步骤（如 `S13`、`S19`、`S20`） | `S01` |
| `--resume` | 按申请单当前状态自动定位起始步骤 | 关闭 |
| `--request-code` | 续跑用的申请单号 | 无 |
| `--retries` | 失败重试次数 | 1 |
| `--headed` | 显示浏览器窗口（调试） | 不显示 |

## 8. 按采购类型运行

```powershell
# 1 委托采购
python scripts/run_full_chain.py --purchase-method 1 --project-name "医院院区安保服务外包采购项目"

# 2 比选采购
python scripts/run_full_chain.py --purchase-method 2 --project-name "医院全院日常保洁及环境消杀服务项目"

# 3 竞争谈判采购
python scripts/run_full_chain.py --purchase-method 3 --project-name "医院智慧病案管理系统建设项目"

# 4 唯一来源谈判采购（正式测试请传真实会议纪要）
python scripts/run_full_chain.py --purchase-method 4 `
  --project-name "医院中心供氧系统维保及配件更换项目" `
  --uniqueness-attachment "D:\附件\唯一性论证会议纪要.pdf"

# 7 院内议价（议比价方式=1）/ 院内比价（=2）
python scripts/run_full_chain.py --purchase-method 7 --in-hospital-price-type 1 `
  --project-name "医院健康体检中心配套设备采购项目"
python scripts/run_full_chain.py --purchase-method 7 --in-hospital-price-type 2 `
  --project-name "医院临床教学模拟训练设备采购项目"

# 一条申请单使用 3 个预算计划（组合发起 + 3 个子包）
python scripts/run_full_chain.py --plan-count 3 --purchase-method 2 `
  --project-name "医院检验试剂及配套耗材年度框架采购项目"
```

组合发起（`--plan-count 3`）行为：
1. S01 自动选 3 个可组合预算计划（项目类型/政采标识/中小企业预留口径一致），走“组合发起申请”；
2. S05 自动生成 3 个子包，每个子包 1 个预算计划；
3. 审计阶段的数量/单价由页面按报审数据预填，自动化不修改；
4. 找不到 3 个兼容计划会直接报错，不会退回单计划；可用 `--plan-keyword` 先过滤。

| 值 | 方式 | 额外参数 |
|---|---|---|
| 1 | 委托采购 | 无 |
| 2 | 比选采购 | 无 |
| 3 | 竞争谈判采购 | 无 |
| 4 | 唯一来源谈判采购 | `--uniqueness-attachment` |
| 7 | 院内议（比）价采购 | `--in-hospital-price-type 1/2` |

## 9. 运行结果与报告

- 退出码：成功 `0`，失败 `1`；成功标准：日志出现 `全链完成：status=采购中`；
- 报告：`automation_py/reports/<runId>/report.json` + `report.html`（含每步耗时/状态/失败原因）；
- 需要保留控制台输出时：`| Tee-Object -FilePath reports/<runId>/console.log`。

运行中以下步骤较慢或会自动重试，属正常现象：

- S06 完善调研信息：偶发首次保存未生效，编排会自动重试；
- S10 资格性审查：必须等调研征集截止；
- S13 线下论证：必须等论证开始时间到达；
- S16 审计：打开 OnlyOffice 编辑器真实保存报告（本地需 18099 容器）；
- S20 执行申请：执行项目 A4→A6 由同步任务推进，可能滞后 1~3 分钟（脚本轮询等待）。

## 10. 续跑

按申请单当前状态从页面文案自动定位（也可显式指定）：

```powershell
# 自动定位：按状态文案映射起始步骤
python scripts/run_full_chain.py --resume --project-name "医院检验试剂及配套耗材年度框架采购项目" --purchase-method 1

# 显式指定：从某一步继续，并带上原申请单号
python scripts/run_full_chain.py --from S19 --request-code FW-YWB-CG20260108 `
  --project-name "医院检验试剂及配套耗材年度框架采购项目" --purchase-method 1
```

注意事项：
1. 续跑必须**重复传入采购方式参数**（方式 7 还要带 `--in-hospital-price-type`），否则回落默认比选；
2. 使用原申请单的 `--project-name` 和 `--request-code`，不要新建同名申请；
3. `--resume` 不带 `--request-code` 时，按名称前缀 `UI自动化-` 找最新一条申请；
4. 各步骤内部按页面状态幂等推进，已完成的动作会跳过。

## 11. 运行纪律

- **项目名称唯一**：名称已存在（含草稿）时 S01 会直接拦截，不会重复建单；
- **不要并发**：全链共用同一批审批账号与待办，并发会串单；
- **不要同时手工操作同一账号**：共享会话可能被顶掉（登录态失效会报菜单/元素找不到）；
- `HP_ALLOW_ONLINE_WRITES=1` 表示允许在线上测试环境创建/推进真实业务数据，确认授权后再设置；
- 页面状态文案是唯一断言依据，被测前端升级后先跑 `pytest -q tests/smoke` 复验；
- 线上测试数据不会自动清理；本地可用 `python scripts/cleanup_test_data.py --prefix "<前缀>" [--apply]`
  清理自动化数据（本地默认 dry-run，`--apply` 才软删除）；
- 密码只放在 `.env.local` 或环境变量中，禁止写入代码、文档、日志。

## 12. 常见问题

| 现象 | 处理 |
|---|---|
| 登录失败/toast 提示验证码错误 | 确认已安装 `ddddocr`；登录页 OCR 失败会自动换图重试，连续失败看 `reports/<runId>/console.log` |
| 菜单为空 / 跳回登录页 | 登录态失效：删除 `automation_py/.sessions/` 下对应缓存重新登录（脚本也会自动重登） |
| `env_check.py` 纪检接口 401 | 本地栈重启后纪检登录 key 未同步；`env_check` 会自动同步 Redis DB9→DB7 后复检 |
| S01 报“首个储备项目不存在或不可引用” | 本地可发起预算计划被消耗完：`python scripts/seed_local_plan.py --count 3` |
| S15/S16 卡在 OnlyOffice | 本地 onlyoffice 容器未启动或 `onlyoffice.jwtSecret` 不一致：见 `docs/环境修复手册.md` |
| 元素“不可见”超时 | 前端模块切换会隐藏旧 iframe：确认不是同账号多处操作；必要时重跑该步骤（页面对象会自动重开模块） |

## 13. 目录结构

```text
HuiZhouAuto/
├─ automation_py/            # 自动化代码与入口
│  ├─ core/                  # 配置、纯 UI 登录会话、验证码 OCR、浏览器、断言、报告
│  ├─ api/                   # 只读接口封装（仅供 env_check/预检/核对工具脚本）
│  ├─ pages/                 # PageObject（按模块拆分）
│  ├─ flows/                 # S01~S20 流程编排 + ui_state（列表状态文案）
│  ├─ tests/                 # unit / smoke / flows（pytest）
│  ├─ fixtures/files/        # 测试附件（纪要、论证报告等）
│  ├─ scripts/               # 全链入口、自检、预检、核对、种子/清理、本地基础设施脚本
│  └─ reports/               # 运行报告（gitignore）
├─ docs/                     # 环境切换、采购方式、已知限制、环境修复手册
├─ analysis/                 # 流程分析、开发计划、技术方案
└─ PROGRESS.md               # 能力/环境/已知问题（不含跑数明细）
```

更多说明：
- 采购方式细节：`docs/采购方式选择.md`
- 环境切换与限制：`docs/环境切换.md`
- 常见问题：`docs/环境修复手册.md`
- 已知限制：`docs/已知限制.md`
