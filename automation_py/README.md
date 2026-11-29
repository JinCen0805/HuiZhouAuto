# automation_py · 采购前置自动化代码（纯 UI）

本目录是采购前置流程的 Python + Playwright + Pytest 实现。**运行方式统一见
[根目录 README](../README.md)**，本文只保留代码结构、开发约定与测试说明。

> **架构约定（2026-11-29 起）：纯 UI。**
> 登录、业务操作、状态断言、审批待办定位全部走页面；自动化主链**禁止直调业务接口**，
> `BrowserSession.api()` 会直接抛错。`api/` 只保留结果核对工具脚本用的只读封装。
> 依赖：`ddddocr`（登录验证码 OCR）、OnlyOffice 18099（S15/S16 编辑器保存，本地）。

## 1. 目录

```text
automation_py/
├─ conftest.py           # pytest 全局配置（run_id/config/playwright）
├─ core/                 # 配置、纯 UI 登录会话、验证码 OCR、浏览器、断言、报告
├─ api/                  # 只读接口封装（仅供 env_check/线上预检/结果核对工具脚本）
├─ pages/                # PageObject（按模块：申请/分包/调研/论证/编制/审计/审查/方式/执行/工作台）
├─ flows/                # S01~S20 流程编排；ui_state.py 读列表状态文案；approval_ui.py 待办办理
├─ tests/                # unit / smoke / flows
├─ fixtures/files/       # 测试附件（会议纪要、论证报告 PDF 等）
├─ scripts/              # 全链入口、自检、预检、核对、计划种子/数据清理、本地基础设施
└─ reports/              # 运行报告（gitignore）
```

## 2. 快速开始

```powershell
cd HuiZhouAuto\automation_py
python -m pip install -r requirements.txt
python -m playwright install chromium

# 本地：先启动 D:\Desktop\HuiZhouProject\start-local-project.cmd（含 onlyoffice 服务）
python scripts/env_check.py                 # 环境自检（只读）
python -m pytest -q tests/unit              # 单元测试（无需环境）
python -m pytest -q tests/smoke             # 页面冒烟（纯 UI 登录 + 页面渲染，只读）
python scripts/run_full_chain.py --purchase-method 2 --project-name "本地联调-001"
```

线上环境变量与跑数流程见根目录 README 第 6~7 节；密码键名见 `.env.local.example`。

## 3. 核心模块

| 模块 | 作用 |
|---|---|
| `core/session.py` | 纯 UI 登录（登录页填表 + 验证码 OCR + 选平台/角色）；storageState/落地 URL/角色 sidecar 缓存 47h；`api()` 直调即抛错 |
| `core/captcha.py` | ddddocr 验证码识别（懒加载模型，单张 ~5ms） |
| `core/browser.py` | 启动 Chromium、`changeView` 打开模块、`get_frame`（**优先返回可见 iframe**）、弹窗/遮罩/提示辅助 |
| `core/config.py` | 环境变量 / `.env.local` / 线上写授权、账号与角色映射（`env_profile.py`） |
| `flows/orchestrator.py` | 步骤编排、按页面状态文案续跑、失败重试、JSON/HTML 报告 |
| `flows/ui_state.py` | 列表状态文案读取（采购申请/调研项目）+ 页面对象缓存（iframe 隐藏后自动重开） |
| `flows/approval_ui.py` | 审批工作台：`todo_node` / `wait_todo` / `approve_task`（按行内容定位） |
| `pages/` | 各模块 PageObject；Layui 单选/下拉点渲染节点，表格固定列用原生 click |
| `api/` | **仅工具脚本**：`hp_api`（用户/申请列表）、`document_api`（审计列表/查审计）、`audit_api`（审计详情）、`execution_api`（执行项目/经办人） |

## 4. scripts/

| 脚本 | 用途 |
|---|---|
| `run_full_chain.py` | 全链入口（`--purchase-method/--plan-count/--from/--resume/--request-code` 等） |
| `env_check.py` | 环境/服务自检（只读接口；本地会自愈纪检 Redis 登录 key） |
| `probe_online_precheck.py` | 线上跑前预检（名字占用、预算计划、执行经办人候选） |
| `verify_online_result.py` | 线上跑后核对（状态/方式/子包/审计/执行项目） |
| `seed_local_plan.py` | 本地种入可发起预算计划（计划耗尽时恢复） |
| `cleanup_test_data.py` | 按名称前缀清理本地自动化数据（默认 dry-run，`--apply` 软删除） |
| `local_env.py` / `local_draw_bridge.py` | 本地基础设施：纪检登录 key 同步、HP→professor 抽取建项 MQ 桥接 |

## 5. 开发约定

- **不越界调接口**：主链只做页面操作与页面状态断言；不要新增 `BrowserSession.api()` 调用，
  接口只允许出现在 `scripts/` 工具脚本（用 `login_http` 独立登录）。
- **选择器实测**：新选择器必须在真实页面验证；Layui 表格/单选/下拉、OnlyOffice 弹窗按现有
  PageObject 的既有模式处理。
- **断言用页面文案**：状态断言读列表「状态」列（`flows/ui_state.py`），不要以“HTTP 200/页面打开”为准。
- **密码零落地**：从环境变量或 `.env.local` 读取，禁止写入代码、配置、日志、文档、提交。
- **小步提交**：改动 `flows/`、`core/`、`pages/` 后先跑 `pytest -q tests/unit`，
  再跑全量 `pytest -q`；提交信息用中文，附运行证据；能力/环境变化同步更新根目录 `PROGRESS.md`。

## 6. 测试

```powershell
python -m pytest -q tests/unit          # 单元（无浏览器/环境依赖）
python -m pytest -q tests/smoke         # 页面冒烟（纯 UI 登录 + 16 个页面 + 关键列表）
python -m pytest -q tests/flows         # 流程用例（P0/P1 默认开启；全链用例需显式开关）
python -m pytest -q                     # 全量
```

- 标记：`smoke` / `p0`（S01~S05）/ `p1`（S06~S13）/ `p2`（S15~S20）/ `full`（全链回归）；
- 需显式开启的用例：`HP_ARGUMENT_MQ_BRIDGE=1`（调研论证相关）、
  `HP_FULL_CHAIN=1`（`test_p2_requirement_audit.py` / `test_p3_procurement.py` 长全链）；
- 本地基线（2026-11-29）：`pytest -q` **49 passed / 3 skipped**（3 个为上述显式开关用例）。

## 7. 常见坑（开发向）

- **模块 iframe 会被隐藏而非销毁**：`changeView` 切换模块后旧 iframe 仍在 DOM 中（`display:none`），
  页面对象缓存按“frame 未销毁 + 模块 iframe 可见”判定失效；`get_frame` 优先取可见 iframe。
- **Layui 渲染后原生控件不可见**：单选/下拉要点渲染节点（`.layui-form-radio` / `.layui-select-title`），
  提交前校验原生 `input/select` 值。
- **表格数据是快照**：轮询某行状态时必须每轮重新搜索/刷新列表，不能只重复读单元格。
- **验证码**：登录验证码走 OCR，识别为空/错误会自动换图重试（最多 4 次）；本地/测试环境另有
  服务端测试万能码 `qwe!@#`（仅作兜底说明，代码不使用）。
- **OnlyOffice**：`DocsAPI` 会用跨域 iframe 替换挂载点（`#onlyoffice-editor` 会消失），
  就绪判定为“18099 编辑器 frame + 页面状态文案/按钮 enabled”。
- **本地计划耗尽**：表现为 S01 报“首个储备项目不存在或不可引用”——跑 `scripts/seed_local_plan.py`。
