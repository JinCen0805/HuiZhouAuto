# 惠州项目 · 采购前置流程自动化（纯 UI）

本项目用 **Python + Playwright + Pytest** 在浏览器里完成惠州项目采购前置流程：
采购申请 → 纪检分配监督员 → 分包 → 调研公告 → 供应商响应 → 资格性审查 → 专家抽取 →
线下论证 → 采购需求书编制 → 审计 → 三方需求审查 → 采购方式分配 → 采购执行申请 →
执行审批。全链成功后采购申请单状态为 **采购中（status=9）**，采购执行项目离开审批中（A6）。

> **架构约定（2026-11-29 起）：纯 UI。**
> 登录、业务操作、状态断言、审批待办定位**全部通过页面完成**，自动化主链**不直调任何业务接口**
> （`BrowserSession.api()` 会直接抛错，防止链路里偷偷调接口）。`api/` 下只保留结果核对工具
> 用的只读封装。
>
> **同一套代码可以跑本地 / 测试 / 生产，靠环境变量切换**（见 §4、§5）；
> 切换的完整细节与限制见 `docs/环境切换.md`。

## 1. 关键特性

| 能力 | 实现方式 |
|---|---|
| 登录 | 登录页填账号/密码，验证码用 **ddddocr OCR**（失败自动换图重试），选平台卡片/角色进入；成功后缓存会话 47h |
| 业务操作 | 全部页面操作（列表行按钮、Layui 弹窗/下拉/单选、OnlyOffice 编辑器、WebUploader 上传） |
| 状态断言 | 读各模块列表「状态」列文案（如 待分保 / 待调研 / 待审计 / 采购中），不查接口 |
| 审批待办 | 审批工作台待办列表按「申请编号 + 流程名称 + 任务名称」定位行并办理 |
| 专家抽取 | 规划→勾选→**手工拨号登记**（无 mock 电话回调） |
| 需求书 / 审计报告 | OnlyOffice 真实在线编辑器保存 |
| 断点续跑 | 按页面状态文案自动定位起始步骤，或 `--from` 指定 |

## 2. 运行前提

- Windows 10/11，本机已安装 Python 3.12+（只用来创建项目虚拟环境，脚本本身跑在 `.venv` 里）；
- **能访问其中一套环境**：
  - 本地：本机已被控系统全栈（启动方式见 `docs/环境切换.md` §1.1，默认入口 `http://127.0.0.1`）；
  - 测试 / 生产：能访问对应地址，并具备各角色账号（见 §4）；
- 浏览器由 Playwright 安装（`python -m playwright install chromium`），也可用 `HP_CHROMIUM` 指定已有的 Chrome。

## 3. 安装

```powershell
# 第 1 步：拿到代码（只有第一次需要）
git clone https://github.com/JinCen0805/HuiZhouAuto.git
cd HuiZhouAuto\automation_py

# 第 2 步：建项目自带虚拟环境并激活
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 第 3 步：装依赖和浏览器
python -m pip install -r requirements.txt
python -m playwright install chromium
```

说明：

- **为什么要激活**：执行 `.\.venv\Scripts\Activate.ps1` 后，命令行提示符前面会出现 `(.venv)`，
  这时 `python` 才是项目自己的那个解释器。**每开一个新窗口都要重新激活一次。**
- **不想激活也可以**：把命令里的 `python` 直接换成 `.\.venv\Scripts\python.exe`，
  例如 `.\.venv\Scripts\python.exe scripts\env_check.py`，效果完全一样。
- **`.venv/` 不要提交**：它已被 Git 忽略。
- **换电脑或重装时**：只需重跑**第 2、3 步的 4 条命令**（建 `.venv`、激活、装依赖、装浏览器）；
  第 1 步的 `git clone` 只有第一次需要。代码已经更新时也不必重新 clone。
- **浏览器**：默认用 `python -m playwright install chromium` 装的那个。想改用本机已装的 Chrome，
  先设置 `$env:HP_CHROMIUM='<Chrome 安装目录>\chrome.exe'`；
  这个路径写错会直接报错，不会悄悄换成别的浏览器。
- **提示"禁止运行脚本"**：Windows 默认策略会拦住 `Activate.ps1`，先执行
  `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` 即可（只对当前窗口生效）。

## 4. 配置账号与密码

账号和密码**都不写在代码里**，一个环境配一套文件（环境数量不限，见 §4.2）：

| 放什么 | 文件（以生产为例） | 是否入库 |
|---|---|---|
| 账号（16 个角色） | `fixtures/accounts.prod.json` | 否（gitignore） |
| 地址 + 密码 | `.env.prod` | 否（gitignore） |

**一个环境一套文件**，所以就算两个环境用同名账号（比如都叫 `cbbm1`）、密码不同，也不会冲突。

> 下文命令默认 **`.venv` 已激活**（§3）；没激活就把 `python` 换成
> `.\.venv\Scripts\python.exe`。

### 4.1 本地（最小配置）

```powershell
cd HuiZhouAuto\automation_py
Copy-Item .env.local.example .env.local     # 然后填入本地账号密码
```

账号可以用内置值，不必改；只填密码即可。

### 4.2 新增一个环境（线上测试 / 生产 / UAT 都一样）

**环境数量不限**，每个环境就两个文件。命名自己定，只要两处路径对得上：

| 环境 | 账号文件 | 配置文件 | 用的时候设 |
|---|---|---|---|
| 本地 | `fixtures/accounts.local.json`（可选，不建就用代码内置账号） | `.env.local` | 不设变量 |
| 线上测试 | `fixtures/accounts.online.json` | `.env.online` | `HP_ENV_FILE=...\.env.online` |
| 生产 | `fixtures/accounts.prod.json` | `.env.prod` | `HP_ENV_FILE=...\.env.prod` |
| 想再加一个 UAT | `fixtures/accounts.uat.json` | `.env.uat` | `HP_ENV_FILE=...\.env.uat` |

**第一步：写账号文件**。复制模板，把 16 个 `username` 换成该环境的账号：

```powershell
cd HuiZhouAuto\automation_py\fixtures
Copy-Item accounts.example.json accounts.prod.json
notepad accounts.prod.json
```

每个角色有三项：`username`（登录账号）、`platform`（平台卡片文字，要完全一致）、
`role`（角色显示名，子串匹配）。**只改 `username` 就行**，另两项是角色名称，通常不用动。

**第二步：写环境文件**。它是纯文本，不是命令，别粘到命令行执行（在 `automation_py` 目录下）：

```powershell
cd ..            # 回到 automation_py
notepad .env.prod
```

内容（把尖括号占位符换成真实值）：

```
HP_ENV=online
HP_BASE_URL=http://<环境地址>
HP_ACCOUNTS_FILE=fixtures\accounts.prod.json
HP_PASSWORD_CBBM1=密码
HP_PASSWORD_ZHAOLIU=密码
```

`HP_ACCOUNTS_FILE` 用相对路径（相对运行目录 `automation_py`）或绝对路径都行。

每行含义：

| 行 | 含义 |
|---|---|
| `HP_ENV=online` | 表示这不是本地环境（本地写 `local`） |
| `HP_BASE_URL` | 系统入口地址 |
| `HP_ACCOUNTS_FILE` | 账号文件路径；不写就用默认的 `accounts.local.json` |
| `HP_PASSWORD_<账号大写>` | 该账号的密码；账号名里的 `-` 换成 `_` |

注意事项：

- 等号两边**不要加空格**：`HP_ENV=online` 对，`HP_ENV = online` 会读错；
- 尖括号是占位符，必须换成真实地址；
- 这些文件都已被 gitignore，**不要提交，也不要把密码贴到文档/聊天/日志里**；
- 不确定密码键名时，用 §4.4 的命令直接打印出来。

### 4.3 环境判定规则（重要）

代码里只有「本地 / 非本地」两套分支，判定看的是**地址**，不是文件名叫什么：

```python
is_local = (HP_ENV != "online") and 地址是 127.0.0.1 或 localhost
```

由此两条硬性要求：

1. **远程环境一律写 `HP_ENV=online`**（生产、UAT、测试环境都写 `online`）。
   如果写 `HP_ENV=uat` 这类自定义值，**必须同时显式写 `HP_BASE_URL`**；否则地址会退回默认
   `127.0.0.1`，被当成本地，写保护就失效了。
2. 只要地址不是本机，自动化就当作线上处理（这是安全兜底）：
   - `run_full_chain.py` 必须 `HP_ALLOW_ONLINE_WRITES=1` 才允许写业务数据；
   - `env_check.py` 走线上分支（不检查 Docker 与本地 MQ）；
   - `probe_accounts.py` 必须显式 `--allow-online` 才肯登录。

### 4.4 验证账号和密码

```powershell
cd HuiZhouAuto\automation_py
python scripts\probe_accounts.py --print-password-keys   # 打印要填的密码键名
python scripts\probe_accounts.py                        # 逐个登录并核对角色
```

第二条会输出「角色键 → 账号 → 平台 → 期望角色 → 实际角色」；有 `[失败]` 时它会列出该平台
**真实可选的角色名**，照着改账号文件里的 `role` 即可。指向非本地环境时默认拒绝执行，
需要显式加 `--allow-online`（防止误触生产）。

## 5. 切换到线上 / 生产环境

**写在哪**：写在 **PowerShell 窗口里**，是一条命令，不是写进某个文件：

```powershell
cd automation_py        # 仓库根目录下

# 先切换（写在跑脚本之前）
$env:HP_ENV_FILE = ".\.env.prod"

# 再跑脚本，这个窗口内都生效
python scripts/env_check.py
```

**为什么要写**：程序默认只认识 `.env.local` 一个文件，它没法自己判断一个远程地址
属于测试还是生产，所以必须由这个变量告诉它读哪一份配置。

**三个特性**：

| 问题 | 答案 |
|---|---|
| 能写进文件里吗 | 不能。程序得先知道读哪个文件，才知道文件里写了什么（鸡生蛋） |
| 一直有效吗 | 不是，**只对当前窗口有效**；关窗口/开新窗口就回到本地 |
| 不写呢 | 就是本地：读 `.env.local`，连 `127.0.0.1` |

完整切换命令：

```powershell
# 线上测试
$env:HP_ENV_FILE = ".\.env.online"

# 生产
$env:HP_ENV_FILE = ".\.env.prod"

# 回本地（不设这个变量就是本地）
Remove-Item Env:HP_ENV_FILE -ErrorAction SilentlyContinue
```

写业务数据还需要单独授权，不设时全链会拒绝执行：

```powershell
$env:HP_ALLOW_ONLINE_WRITES='1'
```

切换后先跑只读检查（不会创建业务数据）：

```powershell
python scripts/env_check.py          # 环境/服务自检（工具脚本，走只读接口）
python -m pytest -q tests/smoke      # 页面冒烟（纯 UI 登录 + 16 个页面渲染）
```

## 6. 跑数流程（本地 / 测试 / 生产通用）

先用 §5 切好环境；对非本地环境写数据前，还要 `HP_ALLOW_ONLINE_WRITES=1`。

`run_full_chain.py` 一次只跑一条采购申请，跑完退出；多条请按顺序重复执行（**不要并发**）。

```powershell
# 1) 环境自检（只读）
python scripts/env_check.py

# 2) 跑前预检（只读）：名字未被占用、兼容预算计划够用、经办人在候选里
python scripts/probe_online_precheck.py --plan-count 3 --name "医院检验试剂及配套耗材年度框架采购项目"

# 3) 执行全链（每条约 12 分钟，见下方说明）
python scripts/run_full_chain.py `
  --project-name "医院检验试剂及配套耗材年度框架采购项目" `
  --purchase-method 1 --plan-count 3

# 4) 跑后核对（只读）：状态、唯一性、子包/计划数、采购方式、执行经办人
python scripts/verify_online_result.py --code "<申请单号>" --expect-method 1 --expect-plans 3
```

> 跑数不产生文档改动：不写 `PROGRESS.md`、不提交。结果以 `automation_py/reports/<runId>/`
> 下的 `report.json` / `report.html` 和运行输出为准。

默认行为：承办干事 `cbbm1`，采购执行经办人“采购办经办人”，比选采购的评标方式为综合评分法，失败重试 1 次。
每条全链约 **12 分钟**（纯 UI 需逐个账号走登录页），其中约 **6 分钟是业务等待**
（调研征集截止约 1 分钟、论证开始时间约 5 分钟、执行项目审批完成同步 1~3 分钟）。

### 必填参数

决定这条数据长什么样的参数。不传不会报错，但会回落默认分支（**续跑同样要重复传**，见 §9）：

| 参数 | 作用 | 不传时 |
|---|---|---|
| `--project-name` | 采购申请名称，每次必须**未被占用** | 用“运行编号 + 全链”自动生成；跑数时建议显式传有业务含义的名字 |
| `--purchase-method` | 采购方式：1 委托 / 2 比选 / 3 竞争谈判 / 4 唯一来源 / 7 院内议（比）价 | 回落默认 **2 比选采购** |
| `--in-hospital-price-type` | 方式 7 的议比价方式：1 院内议价，2 院内比价 | 方式=7 时默认 1（院内议价） |
| `--uniqueness-attachment` | 方式 4 的唯一性论证会议纪要 PDF | 方式=4 时用内置示例文件；正式测试请传真实纪要 |

### 可用参数

可选，不传按默认值：

| 参数 | 作用 | 默认 |
|---|---|---|
| `--bid-evaluation-form` | 采购办主任评标方式：0 综合评分法，1 最低评标价法。只有**方式 2 比选**（及政府采购六种方式）会在 BT6 主任节点出现该下拉，其余方式传了也不生效 | 0 综合评分法 |
| `--purchase-category` | 采购类别：0 政府采购 / 1 自主采购 | 按申请单政采标识自动判断 |
| `--applicant` | 承办干事账号 | 取账号配置里的 `applicant`（内置 `cbbm1`） |
| `--handler` | 采购执行经办人姓名或账号 | 采购办经办人 |
| `--run-id` | 运行编号，同时决定报告目录 | 自动生成 |
| `--plan-count` | 一条申请单使用的预算计划数；>1 时走“组合发起”并生成对应子包 | 1 |
| `--plan-keyword` | 组合发起前按预算计划名称过滤 | 不过滤 |
| `--from` | 指定起始步骤（如 `S13`、`S19`、`S20`） | `S01` |
| `--resume` | 按申请单当前状态自动定位起始步骤 | 关闭 |
| `--request-code` | 续跑用的申请单号 | 无 |
| `--retries` | 失败重试次数 | 1 |
| `--headed` | 显示浏览器窗口（调试） | 不显示 |

## 7. 按采购类型运行

> 下列命令本地 / 测试 / 生产通用，运行前先按 §5 切好环境（本地不用切）。

```powershell
# 1 委托采购
python scripts/run_full_chain.py --purchase-method 1 --project-name "医院院区安保服务外包采购项目"

# 2 比选采购（主任节点评标方式默认综合评分法）
python scripts/run_full_chain.py --purchase-method 2 --project-name "医院全院日常保洁及环境消杀服务项目"

# 2 比选采购，评标方式改为最低评标价法
python scripts/run_full_chain.py --purchase-method 2 --bid-evaluation-form 1 `
  --project-name "医院医用耗材配送服务采购项目"

# 3 竞争谈判采购
python scripts/run_full_chain.py --purchase-method 3 --project-name "医院智慧病案管理系统建设项目"

# 4 唯一来源谈判采购（正式测试请传真实会议纪要）
python scripts/run_full_chain.py --purchase-method 4 `
  --project-name "医院中心供氧系统维保及配件更换项目" `
  --uniqueness-attachment "fixtures\files\唯一性论证会议纪要.pdf"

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
| 2 | 比选采购 | 无必填项；主任节点评标方式默认综合评分法，可加 `--bid-evaluation-form 1` 改为最低评标价法 |
| 3 | 竞争谈判采购 | 无 |
| 4 | 唯一来源谈判采购 | `--uniqueness-attachment` |
| 7 | 院内议（比）价采购 | `--in-hospital-price-type 1/2` |

## 8. 运行结果与报告

- 退出码：成功 `0`，失败 `1`；成功标准：日志出现 `全链完成：status=采购中`；
- 报告：`automation_py/reports/<runId>/report.json` + `report.html`（含每步耗时/状态/失败原因）；
- 需要保留控制台输出时：`| Tee-Object -FilePath reports/<runId>/console.log`。

运行中以下步骤较慢或会自动重试，属正常现象：

- S06 完善调研信息：偶发首次保存未生效，编排会自动重试；
- S10 资格性审查：必须等调研征集截止（约 1 分钟）；
- S13 线下论证：必须等论证开始时间到达（规划时留 5 分钟余量，故约 5 分钟）；
- S16 审计：打开 OnlyOffice 编辑器真实保存报告；
- S20 执行申请：执行项目 A4→A6 由同步任务推进，可能滞后 1~3 分钟（脚本轮询等待）。

## 9. 续跑

按申请单当前状态从页面文案自动定位（也可显式指定）：

```powershell
# 自动定位：按状态文案映射起始步骤
python scripts/run_full_chain.py --resume --project-name "医院检验试剂及配套耗材年度框架采购项目" --purchase-method 1

# 显式指定：从某一步继续，并带上原申请单号
python scripts/run_full_chain.py --from S19 --request-code FW-YWB-CG20260108 `
  --project-name "医院检验试剂及配套耗材年度框架采购项目" --purchase-method 1
```

注意事项：
1. 续跑必须**重复传入采购方式参数**（方式 7 还要带 `--in-hospital-price-type`，方式 4 带 `--uniqueness-attachment`），否则回落默认比选；上次用过 `--bid-evaluation-form 1` 的，续跑也要带上，否则 BT6 主任节点按默认综合评分法办理；
2. 使用原申请单的 `--project-name` 和 `--request-code`，不要新建同名申请；
3. `--resume` 不带 `--request-code` 时，按名称前缀 `UI自动化-` 找最新一条申请；
4. 各步骤内部按页面状态幂等推进，已完成的动作会跳过。

## 10. 运行纪律

- **项目名称唯一**：名称已存在（含草稿）时 S01 会直接拦截，不会重复建单；
- **不要并发**：全链共用同一批审批账号与待办，并发会串单；
- **不要同时手工操作同一账号**：共享会话可能被顶掉（登录态失效会报菜单/元素找不到）；
- `HP_ALLOW_ONLINE_WRITES=1` 表示允许在**非本地环境（测试 / 生产）**创建/推进真实业务数据，
  确认授权后再设置；生产环境建议先不设，只跑只读检查；
- 页面状态文案是唯一断言依据，被测前端升级后先跑 `pytest -q tests/smoke` 复验；
- 测试/生产数据不会自动清理；如需清理请联系环境管理员；
- 密码只放在环境配置文件（`.env.*`，见 §4）或环境变量中，禁止写入代码、文档、日志。

## 11. 常见问题

| 现象 | 处理 |
|---|---|
| `No module named 'requests'` / `'playwright'` | venv 没激活或装到了别的 Python：`.\.venv\Scripts\Activate.ps1` 后重跑 `python -m pip install -r requirements.txt` |
| `Chromium 不存在` / 启动即报可执行文件缺失 | 在 venv 里跑 `python -m playwright install chromium`；或设置 `HP_CHROMIUM` 指向已有 chrome.exe |
| 角色选不到 / 登录后角色不对 | 跑 `python scripts/probe_accounts.py`；它会把该平台真实可选的角色名列出来，照着改账号文件里的 `role` |
| 配了地址/密码却不生效 | 确认写在 `HP_ENV_FILE` 指向的那个文件里；等号两边不要空格；文件第一行带 BOM 也能读 |
| 登录失败/toast 提示验证码错误 | 确认已安装 `ddddocr`；登录页 OCR 失败会自动换图重试，连续失败看 `reports/<runId>/console.log` |
| 菜单为空 / 跳回登录页 | 登录态失效：删除 `automation_py/.sessions/` 下对应缓存重新登录（脚本也会自动重登） |
| S15/S16 卡在 OnlyOffice | 检查 OnlyOffice 服务与 `onlyoffice.jwtSecret` 配置，见 `docs/环境修复手册.md` |
| 元素“不可见”超时 | 前端模块切换会隐藏旧 iframe：确认不是同账号多处操作；必要时重跑该步骤（页面对象会自动重开模块） |

## 12. 目录结构

```text
HuiZhouAuto/
├─ automation_py/            # 自动化代码与入口
│  ├─ core/                  # 配置、纯 UI 登录会话、验证码 OCR、浏览器、账号配置、断言、报告
│  ├─ api/                   # 只读接口封装（仅供 env_check/预检/核对工具脚本）
│  ├─ pages/                 # PageObject（按模块拆分）
│  ├─ flows/                 # S01~S20 流程编排 + ui_state（列表状态文案）
│  ├─ tests/                 # unit / smoke / flows（pytest）
│  ├─ fixtures/              # 测试附件 + 账号模板 accounts.example.json
│  ├─ scripts/               # 全链入口、环境自检、账号探针、预检、核对等工具脚本
│  ├─ .env.local.example     # 环境配置模板（复制为 .env.local / .env.prod …）
│  ├─ .venv/                 # 项目虚拟环境（gitignore）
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
