# 进度

> 代码/能力/环境发生变化时更新本文件，用于跨会话交接；单次验证不逐条记录。
> **当前状态：WP0~WP9 全部完成；S01~S20 全部改为 UI 操作（S15/S16 依赖 OnlyOffice，v2 分支）。
> 2026-12-21 被控系统同步后：本地重新验证，S01~S20 全链跑通（方式 2 + 六方式回归，见文末「2026-12-21」一节）；
> S13 的 txt/csv 白名单缺陷已由 `f3cfde3` 根治（`upload.types` 放行 `txt,csv,html`；本地 local-stack 不自动
> 构建 filemanagerservice，需按该节命令重建后生效）。
> 上传展示名：S08=`企业名称`+`调研响应测试文件.pdf`，S13=`线下论证测试报告.pdf`，
> S19 方式 4=`唯一性论证测试会议纪要.pdf`（内容仍是 `wjc测试文件.pdf`）。**

## 总览

| 工作包 | 内容 | 状态 |
|---|---|---|
| WP0 | 环境/骨架/自检 | ✅ 完成 |
| WP1 | 会话/浏览器核心 + 冒烟 | ✅ 完成 |
| WP2 | S01/S04/S05 | ✅ 完成 |
| WP3 | 审批通用 + 调研信息/公告 | ✅ 完成 |
| WP4 | 供应商响应 + 资格性审查（state=4） | ✅ 完成 |
| WP5 | 专家抽取 + 线下论证（state=6 / status=15） | ✅ 完成 |
| WP6 | 需求编制 + 审计（status=20） | ✅ 完成 |
| WP7 | 终稿确认 + 三方审查 + 方式分配 + 执行申请（status=9） | ✅ 完成 |
| WP8 | 全链编排/断点续跑/重试/报告 | ✅ 完成 |
| WP9 | 稳定性/清理/交付文档 | ✅ 完成 |

## 最终验收（2026-11-19）

- **单入口全链**：`python scripts/run_full_chain.py` → **success / status=9 采购中 / 273.5s**
- **稳定性连续 3 次全链**：4:51、4:50、4:56，**3/3 成功**
- **断点续跑**：`--resume` 从 status=20 自动续跑 S17→S20 成功
- **默认回归**：`pytest -q` → **41 passed, 4 skipped（237.09s）**
- **编排单元测试**：5 passed
- **环境自检**：`env_check.py` → **PASS 40 / WARN 0 / FAIL 0**
- **测试数据清理**：`cleanup_test_data.py --apply` 软删除 431 条 `UI自动化-*` 数据，
  清理后预览为 0

## 交付物

- 代码：`automation_py/`（api/core/flows/pages/scripts/tests）
- 文档：
  - `README.md`
  - `docs/环境切换.md`
  - `docs/采购方式选择.md`
  - `docs/环境修复手册.md`
  - `docs/已知限制.md`
- 分析：`analysis/`（可行性评估、开发计划、技术方案、手工步骤拆解）
- 报告样例：`automation_py/reports/<runId>/report.html`（不入库）

## 关键实现

- 15 个角色会话、多平台（采购交易系统 / 纪检监察平台）；
- 页面操作以 `changeView` 打开模块、iframe 定位，弹窗/遮罩统一清理；
- **纯 UI 架构（2026-11-29 起）**：登录、业务操作、状态断言、待办定位全部走页面；
  `BrowserSession.api()` 已禁调（`api/` 仅留给 env_check / 线上预检 / 核对工具脚本）；
- 登录：登录页填表（验证码 **ddddocr OCR**，失败换图重试）→ 选平台卡片/角色 → 进入 → 菜单就绪；
  storageState + 落地 URL 缓存 47h；HP/纪检两平台同一套流程；
- 状态断言：读各模块列表“状态”列文案（`flows/ui_state.py` 统一封装，模块 iframe 隐藏/切换后自动重开）；
- 待办定位：审批工作台待办行按“申请编号 + 流程名称 + 任务名称”匹配，不依赖 taskId 接口；
- 专家抽取：全 UI（规划→勾选→拨号登记），通知方式**手工拨号**（无 mock 回调）；本地需 MQ 桥接；
- 审计报告/需求书：真实 OnlyOffice 在线编辑器保存（本地 OnlyOffice 18099）；
- 全链编排：状态文案→步骤映射续跑、失败重试、JSON/HTML 报告。

## 本地环境适配（不属业务代码）

1. `local-stack.ps1`（本机 untracked）：
   - professor 共用 HP vhost、开启 draw listener、恢复 rabbit auto-startup；
   - business-approval 回调：HP `17825`、PE `8088/ProcurementExecution`。
2. `discipline application-local.yml`：文件下载端口 7707 → 17707。
3. OnlyOffice 容器启动（18099）。
4. 本地脚本：`scripts/local_draw_bridge.py`（outbox→MQ + 结果绑定）、
   `scripts/local_env.py`（纪检账号 Redis DB9→DB7）。
5. `.env.local` 本地测试密码（gitignored，未进仓库）。

## 常见问题（详见 docs/环境修复手册.md）

- 登录“服务异常” → ZK provider 为空 → `restart-service -Service baseserver`；
- 抽取卡住 → 检查 professor listener / MQ 桥接；
- 审批后状态不动 → 检查回调端口（17825 / 8088）；
- 纪检接口 401 → 同步 Redis DB9→DB7 key；
- 审计报告 7707 连接拒绝 → 确认下载端口 17707；
- 长时间空闲后先跑 `env_check.py`。

## Git

- 分支：`main`
- 提交：WP0~WP9 每包独立提交 + 本地环境/踩坑记录；仓库不含密码。

## 本地增强（产品需求变更后，线上暂缓）

- 环境切换：`HP_ENV=local/online` + `HP_BASE_URL`；账号分组、cookie/redirect 适配、线上只读冒烟`online_smoke.py`。
- 供应商账号修正：线上/本地统一使用 `ybjcsgys1~3`。
- S16 线上编辑器保存路径本地验证：`HP_AUDIT_SAVE_MODE=editor` 下 P3 全链通过（302.90s）。
- S15/S16 曾做过 OnlyOffice 正文填充，已按人工操作口径删除。模板生成的正文保持原样。

## 采购方式可选择（本地增强）

- 支持自主采购方式：1 委托采购 / 2 比选采购（默认）/ 3 竞争谈判采购 /
  4 唯一来源谈判采购（需唯一性论证会议纪要附件）/ 7 议（比）价采购（需议比价方式）。
- 配置方式：环境变量 `HP_PURCHASE_METHOD`、`HP_IN_HOSPITAL_PRICE_TYPE`、
  `HP_UNIQUENESS_ATTACHMENT`、`HP_BID_EVALUATION_FORM`；或单入口参数
  `--purchase-method/--in-hospital-price-type/--uniqueness-attachment/--bid-evaluation-form`。
- 已本地全链验证：2（历史）、3（292.34s）、7/院内议价（292.47s）、4（293.41s），均 status=9；
  1 委托采购（293.05s）均 status=9。
- 新增单测 `tests/unit/test_procurement_method.py`。
- 本地计划耗尽时用 `scripts/seed_local_plan.py` 克隆种子计划；默认回归 50 passed / 4 skipped。

## 本地取证（2026-11-20）

- OnlyOffice 正文不填：人工走前置流程时不在编辑器里改正文，自动化已删除对应填充代码。
  需求书和审计报告保持模板生成结果；审计报告仍按原流程标记已保存。
- 默认回归基线在删除前为 51 passed / 4 skipped。提交：`fa18499`。

## 2026-11-24 ~ 11-26 能力与适配变化

- S11 专家抽取改按科室：优先 `listDepartments`，用 `departmentNodeId` 规划/勾选，科室目录不可用时回落专业模式。
- S16 审计初稿新增承办部门主任复核链路（HP `/hospitalPurchaseAudit/{id}/report/*`、`draft/*`）；
  线上由 OnlyOffice 在线编辑器真实保存审计初稿。
- S06 幂等跳过、等待放宽到 60s、列表操作前清理残留遮罩；`survey_result.py` 多轮初审兜底、
  提交按钮定位到 detail frame。
- S01 组合发起支持自动翻页查找；保存超时后按项目名查 status=0 草稿兜底；新增同名申请防重。
- 新能力：`--plan-count`（组合发起 N 个预算计划 → N 个子包 → 审计逐计划填数量/单价）、
  `--plan-keyword`、采购方式参数（1 委托 / 2 比选 / 3 竞争谈判 / 4 唯一来源 / 7 议比价）；
  `scripts/probe_online_precheck.py`（跑前预检）、`scripts/verify_online_result.py`（跑后核对）。
- `env_check.py` 线上分支改“服务健康（匿名）+ 业务接口（登录态）”探测并复用登录会话。
- 已知口径：项目属性统一用“1 新增项目”（按项目类型映射为维修/维保会触发设备字段校验）；
  议比价（方式 7）执行项目审批后状态为 A7，其他方式为 A6。
- 线上验证覆盖：六种方式（1/2/3/4/7 议价/7 比价）均跑通"一单三计划三子包"到 status=9；
  跑数明细不入库，需要时按项目名在线上查询或用 `verify_online_result.py` 核对。

## 2026-11-28 被控系统同步后的适配与验证（本地）

- 被控系统两次 `sync-repos`：11-27 01:45、11-28 02:51（hospital-procurement 44 个提交、openresty 64、
  professor / business-approval / procurement-execution / discipline / notify / baseserver / db 若干）；
  本地库 Liquibase 记录已到 `20261127-004`（前置链路新增列全部存在），本地栈 11-28 17:14 于新代码重启。
- 代码适配（静态 diff 分析 + 本地实测得出，接口路径/字段/申请单状态枚举均未变）：
  - S05：分包列表行"确认"按钮被前端 `f0a6274f` 删除，改为编辑器底部 `#confirmBtn`
    （`PackageManagementPage.confirm_in_editor`，旧版前端同样有该按钮，线上兼容）。
  - S16：审计状态分发补入 9「主任复核通过，待推送」（HP `605a2d5e`，`workflow_mode=3`），
    主任复核后、推送前失败时重试/续跑不再报"未识别的审计状态"。
  - `env_check.py` 纪检鉴权 401 时本地先自动同步 Redis DB9→DB7 再判定；pytest smoke/flows 夹具
    登录后同步（`local_env.sync_discipline_keys_if_local`），栈重启后回归不再成批 401。
  - `run_full_chain.py` 输出重定向到文件时 UTF-8 编码兜底（`errors="replace"`），console.log 可完整落盘。
  - S11 改为**全 UI**（默认 `HP_EXTRACT_MODE=ui`）：调研论证列表 → 规划页（线下论证 / 手动抽选 /
    通知方式）→ 勾选页 → 拨号登记页；通知方式默认**手工拨号**（`HP_DIAL_MODE=MANUAL`），在拨号登记页
    逐人点「参与」即 `extractStatus=2`，**不再依赖 mock 电话回调**；以 `getDetail.dialMode` 回读为准，
    旧后端仍为 AUTO 时自动回落 mock 路径；`HP_EXTRACT_MODE=api` 保留接口直调。S11 支持断点续跑
    （已抽齐/已规划/名单已够分别跳过，只登记未确认专家）。
  - S13：`--from S13` 续跑时 ctx 无 `survey_project_uuid` 会走页面「设为组长」，该按钮有二次确认弹窗，
    原兜底未处理导致“指定组长”假成功、论证结果提交被拦“请先指定专家组长”；现缺 uuid 时按项目名
    补齐走接口，页面兜底也补上确认。

## 2026-11-29 接口步骤 UI 化（v2 分支）

按“审批工作台 → S04 → S19/S18 → S20 → S15/S16 评估”的顺序把剩余接口直调步骤改为 UI 操作，
（接口回退开关已在随后的“纯 UI 改造”中移除，见下一节）。

- 新增页面对象：
  - `pages/approval_workbench.py`：审批工作台（三层 iframe：工作台 → 任务中心 → 待办列表；办理弹窗挂 top），
    BT14/BT6/BT13 通用办理；BT6 采购办节点选评标方式、BT13 采购办节点选执行经办人（候选异步加载）；
  - `pages/jjjc_project.py`：纪检监察平台监察项目列表 → 分配监督员弹窗（监督员 Layui 下拉、监督范围全流程）；
  - `pages/procurement_method.py`：采购方式分配（类别按政采标识锁定、方式/议比价方式下拉、唯一来源纪要
    走页面 WebUploader 上传、推送主任审批 + 二次确认）；
  - `pages/demand_review.py`：采购需求审查（干事发起 → 选类型弹窗勾一般性审查 → 审查页一键通过 → 保存 →
    确认通过；5 个角色复用）；
  - `pages/execution_apply.py`：采购执行申请（草稿行提交审批 → 确定）。
- 通用改进：`pages/common.py` 增加 `js_click`（原生 click 触发，绕开 Layui 固定列遮挡/滚动抖动的可点性超时）
  与 `confirm_or_msg`（同时等待确认框/3 秒提示，能报出前端校验文案）；`core/step_mode.py` 统一步骤开关；
  `flows/approval_ui.py` 统一审批节点办理（UI/接口切换）。
- 幂等与续跑：S19 读方式分配详情，`approvalStatus=1`（审批中）时跳过提交；BT6/BT13 用 ctx 记录已完成节点，
  重试/续跑时跳过；节点待办消失且后续节点已出现时视为已办（避免重试从第一个节点找起而失败）。
- 验证（本地，2026-11-29）：
  - 全链 `HW-YWB-CG20260230`（方式 2）一次通过：S04 UI + 9 个审批节点全 UI（BT14×1、BT6×3、BT13×5），status=9；
  - `HW-YWB-CG20260231`（方式 2）续跑：S19 分配方式 UI + S20 执行申请提交 UI + BT13 五节点 UI，status=9；
  - 方式 4 `HW-YWB-CG20260235`：页面纪要上传被“附件正在上传”拦下 → 加短等重试后推送成功，续跑至 status=9；
  - 方式 7 议价：BT13 固定列点击超时（Layui 隐藏固定列）→ 改 `js_click` + 节点幂等后复验；
  - 六方式最终回归（全 UI，顺序执行、均 0 次重试、每条 19 处 UI 操作日志）：
    1 委托 `FW-YWB-CG20260151`（421s）、2 比选 `HW-YWB-CG20260237`（365s）、3 竞争谈判
    `FW-YWB-CG20260152`、4 唯一来源 `FW-YWB-CG20260153`（纪要页面上传）、7 议价 `FW-YWB-CG20260154`（A7）、
    7 比价 `GC-YWB-CG20260038`（A7），全部 success / status=9；报告目录
    `automation_py/reports/UI自动化-20261129-M{1,2,3,4,7Y,7B}-FU02/`。
- S15/S16（OnlyOffice）也已改为 UI（2026-11-29 晚，本地 OnlyOffice 已启动 18099）：
  - 新增 `pages/procurement_requirement.py`：列表编辑 → 文件行「选择模板编辑」→ 模板弹窗 → OnlyOffice
    （DocsAPI 会用跨域 iframe 替换 #onlyoffice-editor，就绪判定为 18099 frame + frameEditorId）→
    「保存并继续」→ 推送主任审批；政采多一份「采购实施计划」；
  - 新增 `pages/audit_management.py`：HP 审计管理【编辑送审报告】（模板弹窗 → OnlyOffice → #draftSave
    就绪后保存）→【推送主任复核】→ 主任【复核】#draftApprove 通过 →【推送审计】选审计员
    （候选接口取 userId，按值选单选，避免选错审计员）；
  - 新增 `pages/jjjc_purchase_audit.py`：纪检【审理】→ 审计报告模板/编辑器（reportEditor.html）保存 →
    填审计建议数量/单价与意见 →【提交主任审批】→ 主任【办理】#directorPassBtn 通过；
  - S16 按审计状态幂等推进（0/3/6 全流程、8 只复核+推送、9 只推送、1/2 跳过），重试不再重复编辑；
  - 验证：全新方式 2 链 `HW-YWB-CG20260240`（S15 UI 14s）→ 续跑 S16：HP 报告保存→推送复核→主任复核→
    推送审计（审计员甲）→ 纪检审理（OnlyOffice）→ 提交主任 → 主任通过 → 申请单 19，后续 S17~S20
    全 UI → status=9。
- 六方式最终回归（**全 UI，含 S15/S16 OnlyOffice**，顺序执行、均 0 次重试，每条 25 处 UI 操作日志）：
  1 委托 `HW-YWB-CG20260241`（420s）、2 比选 `GC-YWB-CG20260042`（重跑）、3 竞争谈判
  `GC-YWB-CG20260043`（重跑）、4 唯一来源 `HW-YWB-CG20260243`（439s，纪要页面上传）、
  7 议价 `GC-YWB-CG20260040`（426s，A7）、7 比价 `GC-YWB-CG20260041`（426s，A7），
  全部 success / status=9；S15 每条约 14s、S16（HP 报告保存/复核/推送审计 + 纪检审理/主任办理）约 37s。
  说明：首轮 M2/M3 在 S05 分包偶发失败（前后方式均通过、单独重跑通过），判定为本地栈瞬时抖动。
  报告目录 `automation_py/reports/UI自动化-20261129-M{1,4,7Y,7B}-ALL01/`、`-M{2,3}-ALL02/`。
- 验证：`env_check.py` PASS 39 / WARN 1（OnlyOffice 可选）/ FAIL 0；`pytest -q` 50 passed / 4 skipped；
  六种方式全链均 success / status=9（0 次重试）：
  1 委托 FW-YWB-CG20260136（332s）、2 比选 FW-YWB-CG20260135、3 竞争谈判 FW-YWB-CG20260137、
  4 唯一来源 HW-YWB-CG20260222、7 院内议价 FW-YWB-CG20260138（终态 A7）、7 院内比价 HW-YWB-CG20260223（终态 A7）。
  报告目录 `automation_py/reports/UI自动化-20261128-M{1,2,3,4,7Y,7B}-R01/`。
- S11 全 UI 复验（2026-11-28 晚）：全新全链 `FW-YWB-CG20260140`（方式 2）success / status=9，
  S11 规划→勾选→登记 12.8s、0 次重试，步骤合计 302s；另一条 `GC-YWB-CG20260037` 经续跑亦到 status=9。
  库内核对：`extract_mode=MANUAL / dial_mode=MANUAL / argument_mode=OFFLINE`，3 位专家 `draw_status=2`。
  报告目录 `automation_py/reports/UI自动化-20261128-M2-UI0{1,2}/`。
- S11 全 UI 下**六种方式复验**（2026-11-28 晚，顺序执行、均 0 次重试、S11 各 13～14.5s）：
  1 委托 `HW-YWB-CG20260226`（292s）、2 比选 `FW-YWB-CG20260143`、3 竞争谈判 `FW-YWB-CG20260144`、
  4 唯一来源 `HW-YWB-CG20260227`、7 院内议价 `HW-YWB-CG20260228`（A7）、7 院内比价 `FW-YWB-CG20260145`（A7），
  全部 success / status=9。报告目录 `automation_py/reports/UI自动化-20261128-M{1,2,3,4,7Y,7B}-UI01/`（M2 为 UI03）。

## 2026-11-29 纯 UI 改造 + 兼容代码清理（v2 分支）

### 1. 纯 UI 改造

按“一个接口都不调”的要求，自动化主链从“UI 操作 + 接口断言/定位”改为**纯 UI**：

- 登录：`BrowserSession.open()` 改为登录页填表（验证码用 **ddddocr OCR**，识别为空/错误自动
  换图重试 ≤4 次）→ 选平台卡片/角色 → 点【进入】；成功后缓存 storageState + 落地 URL + 角色
  sidecar（47h），旧缓存缺角色信息时自动重登；`BrowserSession.api()` 改为直接抛错，
  防止链路内直调接口。
- 状态断言：新增 `flows/ui_state.py`，统一读列表状态列文案（采购申请/调研项目）；模块 iframe
  被 `changeView` **隐藏而非销毁**，页面对象缓存按“frame 未销毁 + 模块 iframe 可见”判定失效；
  `core/browser.get_frame` 优先返回可见 iframe（避免拿到同 URL 的隐藏旧模块页）。
- 待办定位：`pages/approval_workbench.py` 按行内容定位（申请编号精确 + 流程名称/任务名称包含），
  `flows/approval_ui.py` 改为 `todo_node/wait_todo/approve_task`，不再依赖 `list_todo` 的 taskId。
- 业务步骤：
  - S01/S04/S05：同名防重、监督员（弹窗下拉按文案选）、分包确认、状态断言改页面；
  - S06/S07/S10/S13：调研信息/公告/资格性审查/论证完成改为读调研项目列表状态；
  - S11：抽取条件从规划页候选 DOM 选（文本“（N人）”），勾选/拨号登记全页面，
    通知方式固定**手工拨号**（去掉 mock 回调与接口条件）；
  - S15/S16/S17/S18/S19/S20：编制、审计、需求审查、方式分配、执行申请全部改页面；
    S16 审计状态读 HP/纪检审计列表文案、推送审计按候选人卡片文案选“审计员甲”、
    纪检审理不再回填数量单价（页面已预填）；
  - S19 增加“分配单管理页签是否已提交”幂等判定（限定表格作用域，避免命中待分配表误判）；
  - S20 执行项目 A4→A6 改为每轮**重新搜索**列表轮询（表格数据是快照）。
- 编排/脚本：orchestrator 续跑与最终状态改为读采购申请列表状态文案；`run_full_chain` 去掉
  `get_user_info`/`find_latest_request`；`seed_local_plan.py` 同时写 `budget_plan_read_model`、
  到期日设为 1 天后（种子计划排在可发起列表最前，本地计划耗尽时恢复）。
- 测试同步：`tests/unit/test_orchestrator.py`、`test_s01_guard.py`、`tests/smoke/test_smoke.py`
  改为纯 UI（登录、页面加载、关键列表渲染、续跑映射、S01 防重、审批待办只读）。
- 环境依赖：ddddocr（`python -m pip install --user ddddocr`）、OnlyOffice 18099（S15/S16
  真实编辑器保存）；本地 MQ 桥接 / Redis key 同步属环境基础设施，不是业务接口。

### 2. 纯 UI 验证（本地）

- 全链（方式 2，全新）：S01~S20 全绿，status=采购中；S15 20.9s、S16 43.9s（OnlyOffice 真保存）、
  S19 28.7s、S20 41.3s。
- **六方式回归（纯 UI）** 均 0 次重试、OnlyOffice 保存成功、执行项目 A6 确认、final_status=采购中：
  1 委托 `FW-YWB-CG20260167`（518s）、2 比选 `FW-YWB-CG20260168`（489s）、
  3 竞争谈判 `FW-YWB-CG20260169`（485s）、4 唯一来源 `FW-YWB-CG20260170`（487s，纪要页面上传）、
  7 议价 `FW-YWB-CG20260171`（490s）、7 比价 `FW-YWB-CG20260172`（485s）；
  报告目录 `automation_py/reports/UI自动化-20261129-M{1,2PURE03,3,4,7Y,7B}-PURE/`，
  汇总 `reports/impact-verify-20261128/chain-summary-pureui.txt`。
- 全量 pytest：**49 passed / 3 skipped**（3 个为需显式开启的全链/MQ 桥接用例）。
- 登录 OCR：ddddocr 单张 ~5ms；多角色账号（bailu/采购执行部门主任、sjbzr/审计部主任）
  显式选角色均成功。

### 3. 兼容/回落代码清理（保持代码干净）

审计结论：链路里已没有任何 api 回落/兼容分支；`api/` 只剩结果核对工具用的只读封装。
共删除 27 个文件（-1130 行）：

| 类别 | 删除内容 | 原因 |
|---|---|---|
| 执行方式开关 | `core/step_mode.py`（`HP_STEP_MODE` / `HP_<STEP>_MODE` 的 api 回落） | 纯 UI 唯一实现，`use_ui()` 已无调用方 |
| 旧接口旁路 | `core/office_files.py`（纪要接口上传）、`pages/audit_draft.py`（旧接口审计编辑器路径）、`pages/survey_project.publish_now_by_api`、`pages/survey_argument` 的“接口指定组长”分支 | 对应 UI 路径已替代，分支不可达 |
| 旧只读冒烟 | `scripts/online_smoke.py` | 直调接口、与纯 UI 冲突；能力由 `env_check.py` + `pytest tests/smoke` 覆盖 |
| 仅旧链路使用的 api | `approval_api`、`argument_api`、`audit_report`、`demand_review_api`、`jjjc_api`、`method_api`、`professor_mock`、`survey_api` | 无任何引用 |
| 本地 mock 残留 | `local_draw_bridge.ensure_result_bindings`、`config.professor_mock_base`（`HP_PROFESSOR_MOCK_BASE`） | 语音自动通知 mock 路径已移除（固定手工拨号） |
| 测试同步 | `tests/flows/test_approval_api.py` → `test_approval_todo.py` | 名称与实现一致（已是 UI 待办只读校验） |

- `api/` 现仅保留 4 个**只读**模块（供工具脚本，不进主链）：`hp_api`（用户信息/申请列表）、
  `document_api`（审计列表/查审计）、`audit_api`（审计详情）、`execution_api`（执行项目详情/
  经办人）；写操作函数（`commit_audit`、`save_review`、`push_audit`、`create_by_template` 等）已删。
- 引用关系自检：`flows/` 内无 `from api.` / `session.api(`；`core/`、`pages/`、`scripts/` 对
  被删模块引用为 0；`BrowserSession.api()` 保留为“直调即抛错”的护栏。
- 文档同步：根目录 `README` / `docs` 去掉已删除的 `online_smoke`、`HP_AUDIT_SAVE_MODE`、
  `api/method_api`、`api/audit_report` 引用；历史章节提到的 `HP_*_MODE` / online_smoke 均已不存在。
  子目录 `automation_py/README.md` 已删除，运行方式、代码结构、开发约定统一收敛到根目录 README；
  根 README 只保留线上/通用运行说明，本地环境专属内容（本地栈启动、OnlyOffice、计划种子/数据清理、
  本地排障）移入 `docs/环境切换.md` §1.1。
- 清理后验证：全量 pytest 49 passed / 3 skipped；一条全新全链（方式 2）S01~S20 全绿、
  status=采购中、执行项目 A6（含 S13 页面指定组长路径）；`pytest tests/smoke` 25 passed。

### 4. 保留的非页面依赖（边界）

本地基础设施脚本：`scripts/local_env.py`（纪检登录 key Redis 同步）、
`scripts/local_draw_bridge.py`（HP→professor 抽取建项 MQ 桥接）、计划种子/数据清理。
它们不调业务接口，属环境模拟；`env_check.py` / `probe_online_precheck.py` /
`verify_online_result.py` 三个工具脚本用独立 `login_http` + 只读接口做核对，不进主链。

### 5. v2 线上验证（2026-11-29，172.16.29.215）

用 v2 纯 UI 在线上跑一条 **委托采购**，申请名「医院检验试剂集中采购项目」：

- 跑前：`env_check.py` online 分支 **PASS 28 / WARN 0 / FAIL 0**；`probe_online_precheck.py`
  名字**空闲**、兼容预算计划 49 个（足够）、经办人候选含“采购办经办人”；
- 结果：申请单 **`HW-YWB-CG20260218`** → `status=9 采购中`，执行项目 `EP-202611133` **state=A6**，
  1 子包 / 1 计划，审计通过（HP auditStatus=2、纪检 auditStatus=3），经办人 `cy-cgb-jbr`；
  `verify_online_result.py` **PASS（未通过检查项 0）**；
- 过程中发现并修复两个线上适配问题：
  1. S15/S16 的 OnlyOffice 就绪判定写死了本地端口 `:18099`，线上编辑器实际在
     `http://172.16.29.214:8099` → 改为按跨域编辑器 frame `web-apps/apps/…` +
     `frameEditorId=` 判定（主机/端口无关），S15/S16 续跑通过；
  2. 审批弹窗经办人下拉“包含关键字”会命中「采购办经办人1」→ 改为优先
     “关键字后非数字”的选项、再取最短文本，并新增单测 `tests/unit/test_approval_options.py`；
  3. `run_full_chain.py` 的“本地 Redis key 同步”漏了 `is_local` 守卫，线上跑时会误调本机 Docker
     同步本地 Redis（对线上无效）→ 已加守卫；线上日志不再出现该同步（`ONLINE-V2-03` 实测）。
- 脚本环境边界：本地基础设施脚本（`local_env` / `local_draw_bridge` / `seed_local_plan` /
  `cleanup_test_data`）仅本地使用（前者有 `is_local` 守卫，后两者直连本地 Docker MySQL）；
  工具脚本 `env_check`（有 online 分支）、`probe_online_precheck`、`verify_online_result` 线上要用，
  `run_full_chain` 两端通用。
- 数据：线上遗留 1 条测试申请（`HW-YWB-CG20260218`，已推进到采购中），按需由环境管理员清理；
- 报告：`reports/UI自动化-20261129-ONLINE-V2-01`（首次 S15 失败）、
  `reports/UI自动化-20261129-ONLINE-V2-02`（续跑成功）、
  核对日志 `reports/online-20261129-v2-verify/`（env_check/precheck/verify/截图/探针）。

### 6. v2 线上验证补全：六种采购方式（2026-11-29 晚）

继续在线上跑方式 2/3/4（均 `--plan-count 3`，3 子包/3 计划），全部到 `status=9 采购中`、
`verify_online_result.py` PASS：

| 方式 | 申请单 | 项目名 | 结果 |
|---|---|---|---|
| 2 比选采购 | `FW-YWB-CG20260130` | 医院病案数字化扫描及归档服务采购项目 | 501s，执行项目 EP-202611136 A6 |
| 3 竞争谈判采购 | `FW-YWB-CG20260131` | 医院第三方临床检验外送服务采购项目 | 481s，执行项目 EP-202611137 A6 |
| 4 唯一来源谈判采购 | `HW-YWB-CG20260220` | 医院电梯日常维护保养服务采购项目 | 首跑 S11 失败→修复后续跑 S13 起完成，EP-202611138 A6 |

- 方式 4 首跑失败点：S11 拨号登记后等“已抽名单”时**没有重新刷新列表**（列表是快照，且后台
  settle 依赖 getPage 触发）→ 45s 超时；重试时候选已被锁定（0 人可选）导致失败。
  修复：①抽取完成轮询每轮重新搜索（150s）；②断点续跑若列表已显示“拨号登记”则跳过勾选直接登记，
  勾选页候选全锁定时也回落拨号登记；③拨号登记等待放宽到 120s。修复后 S13 起续跑一次通过
  （22s/20s/44s/1.3s/37s/31s/67s）。
- 唯一来源用的纪要：仓库内置 `fixtures/files/唯一性论证会议纪要.pdf`（线上正式测试建议换真实纪要）。
- 至此 v2 纯 UI 在线上覆盖：**1 委托、2 比选、3 竞争谈判、4 唯一来源、7 议价、7 比价**，
  均为 3 计划/3 子包（方式 1 为 1 计划）。
- 线上测试数据（6 条申请 + 各自执行项目）：`HW-YWB-CG20260218/219/220`、
  `FW-YWB-CG20260129/130/131`，按需由环境管理员清理。

## 2026-12-01 被控系统同步后的本地验证（v2 分支）

- 同步范围：12-01 15:26～15:59 各仓库 fast-forward（hospital-procurement 40 提交、openresty 45、
  GovernmentProcurement 3、professor 7、procurement-execution 7、db 5、ebiddingnotify 2 等），
  本地栈 16:14～16:30 已在新代码上重启。新增 DB 补丁（`gov-20261201-survey-continue-draw`）
  明确"无 SQL / 无 DDL / 无 Liquibase 变更"，本地库无需迁移。
- 静态比对结论：链路相关页面只有三处改动，**均未破坏现有选择器**，业务代码无需改动。
  - S11 抽取三页（`extract.html` / `pick.html` / `manualDial.html`）改动最大：新增科室容量校验
    `validateDepartmentCapacity`、科室下拉按层级缩进并标「本级 N 人」、文案「补抽/再抽」→
    「继续抽取」、「待手工联系」→「待手动拨号通知」、拨号登记加请求序号丢弃过期轮询 + 乐观置位。
    自动化依赖的 `#saveExtract`、`#condBody .cond-row`、`.major-suggest-item[data-code]`、
    `#candBody input[name=cand]`、`#savePick`、`#dialBody button[data-act=AGREE]`、`#dialNotice`、
    `#closeDial` 全部保留；抽取完成文案仍是「已抽名单」；下拉人数口径仍是含下级合计，
    与后端 `assertDepartmentCapacity` 一致，`choose_condition` 的 `（N人）` 解析不受「本级」标记影响。
  - S19 采购方式分配、S16 审计管理：只有字段文案改名（「子包审定金额」→「子包审定建议金额」、
    「审定建议金额」→「审计建议金额」），代码不依赖这些文案。
  - S01 申请单列表：只有附件 OnlyOffice 预览的缓存版本号与预览接口路径变化，链路不涉及。
  - 纪检平台（DisciplineSupervision 前端、discipline-supervision 后端）本次无改动。
- 环境（本地，均非代码问题）：
  - 3.12 解释器缺 playwright/pytest（`requests` 也缺），按 `requirements.txt` 用户级重装恢复；
    `requirements.txt` 里 `PyMySQL==2.2.8` 是**不存在的版本**，`pip install -r` 会直接失败，已改为 `1.2.4`。
  - professor 的 `professor.draw.create.queue` 消费者在 16:34 因队列声明失败被 Spring 终止且不自愈，
    S11 勾选页因此候选 0 人；`local-stack.ps1 -Action restart-service -Service professor` 后恢复
    （队列消费者挂上、积压消息消费、建项成功）。
  - 本地预算计划耗尽：GP 存量计划 `valid_from` 在未来，后端判不可引用（页面仍展示），
    `seed_local_plan.py` 补种子计划后 S01 恢复。
- 六方式全链复验（全新单、顺序执行、均 0 次重试、S01～S20 全绿）：
  1 委托 `FW-YWB-CG20260137` / `EP-2026123` A6；2 比选 `FW-YWB-CG20260136` / `EP-2026122` A6；
  3 竞争谈判 `FW-YWB-CG20260138` / `EP-2026124` A6；4 唯一来源 `FW-YWB-CG20260139` / `EP-2026125` A6；
  7 议价 `FW-YWB-CG20260140` / `EP-2026126` A7；7 比价 `FW-YWB-CG20260141` / `EP-2026127` A7；
  申请单全部 `status=9 采购中`。报告目录 `reports/UI自动化-20261201-M{1,2,3,4,7Y,7B}-R01`（方式 2 为 `M2-R06`）。
- 已知问题（本次暴露，未改代码）：
  - `--resume` 按申请单状态续跑时，调研阶段申请单状态恒为 7（待调研），续跑会落到 S06 而不是
    S11/S13；调研中途续跑需显式 `--from S11`（抽取）或 `--from S13`（论证）。
  - S11 失败重试时若「论证开始时间」已过，调研论证列表不再给「规划抽取/勾选专家/拨号登记」入口
    （只剩查看/时间规划/延期），重试无法自愈。**已缓解（2026-12-01 晚）**：
    `flows/s11_extract.GATHER_LEAD_MINUTES` 由 2 分钟放宽到 5 分钟，
    `flows/s13_argument` 等待论证开始的上限由 240s 提到 420s（否则 5 分钟余量会被自己等超时）；
    S11 在"既无规划入口、也非已规划"时改为抛可操作报错（提示用列表「延期」或换新单），
    不再只报"未找到按钮"。单测 `tests/unit/test_s11_guard.py`。
    代价：每条全链多等约 3 分钟（S13 等论证开始从 ~120s 变为 ~280s）。
    残留：`state=8`（论证结束）的调研项目不在列表默认页签，按名称搜索也搜不到，
    续跑这类旧单需要先切页签或换单。
  - 本次遗留一条卡住的本地单：`FW-YWB-CG20260135`（S11 抽取失败，`extract_status=3`），
    如需清理按本仓库 `cleanup_test_data.py` 口径处理。

### 依赖安装收敛到项目 venv（2026-12-01 晚）

- 背景：依赖原先装在"当前 PATH 上的 Python"（本机实为 DSH 运行时自带的 3.12 解释器），
  该运行时 11-30 00:42 重建后 playwright/pytest/requests 全部丢失，链路起不来；
  同时 `requirements.txt` 的 `PyMySQL==2.2.8` 是不存在的版本，`pip install -r` 必然失败，
  说明 README 的安装步骤此前从未被真实执行验证。
- README §2/§3 改为项目内虚拟环境：`python -m venv .venv` → 激活 → `pip install -r requirements.txt`
  → `python -m playwright install chromium`；`.venv/` 已在 `.gitignore`。§11 常见问题补
  "No module named requests" 与 "Chromium 不存在" 两条。
- `AGENTS.md`（环境固定值、常用命令）与 `docs/环境修复手册.md` 的 `$py` 统一改为
  `automation_py\.venv\Scripts\python.exe`。
- `core/config.py`：`DEFAULT_PYTHON` 指向 venv 解释器；新增 `chromium_from_env`，
  `Config.load()` 读 `HP_CHROMIUM` 做显式覆盖。
- `core/browser.py`：`chromium_path()` 在"未显式指定且本机默认路径不存在"时返回空串，
  `launch()` 不再传 `executable_path`，改用 Playwright 自带浏览器 —— 别人 clone 后无需改代码；
  `HP_CHROMIUM` 指定了错误路径则直接报错，不静默回落。`scripts/env_check.py` 的 Chromium
  检查同步支持该回落（未配置时报 Playwright 自带浏览器）。
- 单测：新增 `tests/unit/test_chromium_path.py`（4 例）。
- 验证（全部在 venv 内执行）：`pytest -q` **58 passed / 3 skipped**；`tests/smoke` 25 passed；
  `env_check.py` **PASS 40 / WARN 0 / FAIL 0**；六方式全新单顺序全链 0 重试、均 `status=9`：
  1 委托 `FW-YWB-CG20260148`/`EP-2026128` A6、2 比选 `FW-YWB-CG20260149`/`EP-2026129` A6、
  3 竞争谈判 `FW-YWB-CG20260150`/`EP-20261210` A6、4 唯一来源 `FW-YWB-CG20260151`/`EP-20261211` A6、
  7 议价 `FW-YWB-CG20260152`/`EP-20261212` A7、7 比价 `FW-YWB-CG20260153`/`EP-20261213` A7；
  报告目录 `reports/UI自动化-20261201-M{1,2,3,4,7Y,7B}-V01/`。

## 2026-12-02 账号配置外部化（为切生产环境做准备）

- 背景：准备切生产，16 个账号全都要换；原先账号散在 4 处（`core/env_profile.py` 两份字典、
  `scripts/env_check.py` 两份清单、`flows/s10_review.py` 与 `pages/survey_result.py` 写死 `"zhaoliu"`），
  换一套账号要改多个文件，漏一处就是"角色选不到/401"。
- 新增账号配置文件 `automation_py/fixtures/accounts.local.json`（已 gitignore）+ 模板
  `fixtures/accounts.example.json`（入库）。优先级：`HP_ACCOUNT_<角色键>` > 账号文件 > 内置值；
  角色值支持对象和三元数组两种写法；文件带 UTF-8 BOM 也能读（Windows 记事本/PowerShell 常见）。
- `core/env_profile.py`：新增 `accounts_file()` / `load_accounts_file()` / `extra_accounts()`，
  `FLOW_ROLES` 固定 16 个流程角色（顺序稳定）；`expert`（专家评委）归入 extra，不参与流程编排。
- `scripts/env_check.py`：账号清单改为从配置读取（自检项 40 → 43）。
- `pages/survey_result.py` / `flows/s10_review.py`：主任账号不再写死 `"zhaoliu"`，
  改为取配置里的 `director`。
- 新增只读探针 `scripts/probe_accounts.py`：打印「角色键 → 账号 → 平台 → 期望角色 → 实际角色」，
  角色不匹配时列出该平台可选角色名；`--list-roles` 登录后列可用角色；
  **指向非本地环境时默认拒绝执行**，需显式 `--allow-online`（防止误触生产）。
- 文档：`docs/环境切换.md` §3 重写，新增「3.1 切换到生产环境（账号迁移步骤）」。
- 验证（**全部本地，未触碰线上**）：单测 33 passed；全量 `pytest -q` 68 passed / 3 skipped；
  `env_check.py` PASS 43 / WARN 0 / FAIL 0；`probe_accounts.py` 17 个账号全部登录且角色匹配；
  故意写错角色名能报出该平台可选角色；全链「UI自动化-20261202-账号配置验证」到采购中
  （S13 等论证 297.3s，0 次重试），报告目录 `reports/UI自动化-20261202-M2-ACCT/`。

### 环境配置改为"一个环境一个文件"（2026-12-02）

- 背景：切生产时账号名会和测试环境重名（都叫 cbbm1 等）但密码不同，一个 `.env.local`
  存不下两套密码；此前切换要分别设 `HP_ENV` / `HP_BASE_URL` / `HP_ACCOUNTS_FILE` 三个变量，容易漏。
- 新增 `HP_ENV_FILE`：指向该环境的配置文件（默认 `.env.local`）。文件里写该环境的
  `HP_ENV` / `HP_BASE_URL` / `HP_ACCOUNTS_FILE` / `HP_PASSWORD_*`，**切换只设这一个变量**。
- `core/config.py`：新增 `env_file_path()`；`load_env_file()` 改用 `utf-8-sig`（BOM 容错，否则第一行键名
  会变成 `\ufeffHP_ENV`）；`Config.load()` 取 HP_ENV / HP_BASE_URL 时按「进程环境变量 > 配置文件 > 默认」。
- `core/env_profile.py`：新增 `_setting()`（环境变量 > 配置文件），`environment()` /
  `accounts_file()` / `HP_ACCOUNT_<ROLE>` 全部走它。
- `.gitignore`：忽略 `automation_py/.env.*`，保留 `.env.local.example`。
- 文档：`docs/环境切换.md` §1 改为单变量切换 + 配置文件示例；§3 拆清
  「账号 json / 密码 env / 角色显示名」三者关系；§3.1 生产迁移步骤改为 `HP_ENV_FILE` + `--allow-online`。
- 验证（本地，未触碰线上）：单测 39 passed；全量 `pytest -q` **74 passed / 3 skipped**；
  `env_check.py` PASS 43 / WARN 0 / FAIL 0；用临时 profile 实测"设 `HP_ENV_FILE` 即同时切换
  环境/地址/密码"，且 `probe_accounts.py` 的安全闸门按新环境判定后拒绝执行。

## 2026-12-07 被控系统同步后的本地验证（v2 分支）

- 同步范围（12-07 14:55～14:57 fast-forward，相对 12-01 同步点）：openresty 62 提交、
  hospital-procurement 51、db 19、procurement-execution 11、GovernmentProcurement 9、registers 6、
  discipline-supervision 4、ebidding-business-approval 3、ebiddingnotify 3、professor 2、baseserver 2、
  usercenter 1、datacenter 1。本地栈 16:51～17:07 已按新代码重启；OnlyOffice 容器此前 Exited，
  验证前手动 `docker start`（18099 healthy）。
- 代码适配（1 处）：**BT6「评标方式」口径变更**（12-02 17:46）。前端
  `HospitalProcurement/view/businessApproval/personal/toCompletePage.js`
  （`isBidEvaluationRequiredMethod`）与后端 `ebidding-business-approval`
  `WorkflowServiceImpl.BID_EVALUATION_REQUIRED_METHODS`、`hospital-procurement` `ProcurementMethodEnum`
  及契约测试 `Bt6BidEvaluationRequiredMethodsContractTest` 一致：自主采购只有**比选(2)** 需要评标方式，
  **竞争谈判(3) 不再需要**；政采六种（0/10/11/12/13/14）全部需要。
  原 `core/procurement_method.py` 仍把自主 3 标为需要（S19 BT6 会等一个已不存在的下拉 10s 超时）、
  政采 11/13/14 标为不需要。已同步：`SELF_METHODS["3"].needs_bid_evaluation_form=False`、
  `GOV_METHODS[11/13/14]=True`；单测新增两例（方式 3 不需要 / 政采六种都需要）；
  `docs/采购方式选择.md` 同步口径。
- 无需改代码的已核对项（选择器/文案/状态断言逐项复核，全部在位）：
  - S11 `surveyArgument/*`：`#saveExtract`、`#condBody .cond-row`、`.cond-major-search`、
    `.major-suggest-item[data-code]`、`.cond-count`、`#candBody input[name="cand"]`、`#pickedCount`、
    `#savePick`、`#dialBody button[data-act="AGREE"]`、`#dialNotice`、`#closeDial` 保留；
    抽取状态文案「待手动拨号通知」→「待人工联系」，自动化只断言「已抽名单」，不受影响；
    `manualDial` 完成判定改「已确认口径」（`pendingCount` → `extractStatus`/`confirmedGap`），
    实测 3 人逐个「参与」后仍落「已抽名单」（六条全链 `extract_status=2`、`dial_mode=MANUAL`、
    `argument_mode=OFFLINE`、3 位专家）。
  - S06/S07/S08/S10/S13（surveyProject / surveyResult / situation / result）自基线零改动，
    S06 实测 7.9～8.0s 通过。
  - S15（procurementRequirement 零改动）、S16（auditManagement / purchaseAudit 只有新增「审计员退回」
    按钮、退回意见横幅与 `?v=` 版本号，既有锚点未动）、S17/S18（仅 review CSS）、S19 分配页、
    S20（executionApply 零改动）、审批工作台/todoTaskList 均未破坏既有锚点。
  - S01 申请页仅新增「空内容附件」上传守卫（链路不传附件）；登录页仅验证码输入框 placeholder
    文案变化，`#username/#password/#code/#codeImg/#loginBtn` 未变。
- 本地 DB 前置对象（只读核对，均已就绪）：`baseserver.B_organization.isFunctionalDept` 列、
  `baseserver.JJJC_supervisorChangeLog` 表、`hospital_procurement.hp_survey_argument_continue_condition`
  表及 `delete_user/delete_time` 列；Liquibase `20261204-001/002` 已执行（12-04/12-05）。
- 验证（**全部本地，未触碰线上**）：
  - `env_check.py`：PASS 43 / WARN 0 / FAIL 0（OnlyOffice 已启动）；
  - `pytest -q tests/unit`：41 passed；全量 `pytest -q`：**76 passed / 3 skipped（265.25s）**；
  - 六种方式全链（全新单、顺序执行、均 0 次重试、S01～S20 全绿）：

    | 方式 | runId | 申请单 | 执行项目 | 结果 |
    |---|---|---|---|---|
    | 1 委托采购 | `UI自动化-20261207-M1-V02` | GC-YWB-CG20260039 | EP-2026129 A6 | success / 采购中（697s） |
    | 2 比选采购 | `UI自动化-20261207-M2-V01` | HW-YWB-CG20260224 | EP-2026128 A6 | success / 采购中（686s） |
    | 3 竞争谈判采购 | `UI自动化-20261207-M3-V02` | GC-YWB-CG20260040 | EP-20261210 A6 | success / 采购中（658s，验证评标方式修复） |
    | 4 唯一来源谈判采购 | `UI自动化-20261207-M4-V02` | GC-YWB-CG20260041 | EP-20261211 A6 | success / 采购中（658s，纪要页面上传） |
    | 7 院内议价 | `UI自动化-20261207-M7Y-V02` | GC-YWB-CG20260042 | EP-20261212 A7 | success / 采购中（657s） |
    | 7 院内比价 | `UI自动化-20261207-M7B-V02` | GC-YWB-CG20260043 | EP-20261213 A7 | success / 采购中（657s） |

    报告目录 `automation_py/reports/UI自动化-20261207-M{1,2,3,4,7Y,7B}-V0*`
    （每条含 console.log / report.json / report.html）。
- 14:22 那条失败单（`UI自动化-20261207-142150-sva`，S06 两次「保存调研信息后列表未出现编辑公告」）：
  发生在 14:55 同步**之前**，跑在旧栈/旧数据上；`surveyProject` 目录自基线零改动，新栈复跑 S06 通过，
  且 15:51 本地库有过一次 `bak_hpr_survey_state_20261207` 数据修复，判定为同步前环境问题，
  **非本次同步影响**。
- 已知残留风险（未改代码）：S11 断点续跑/重试时「已抽/应抽」按新「已确认口径」展示，
  叠加满额闸可能出现新的跳过/拦截分支；需要时再单独实测（本次六条全链均为全新单，不受影响）。

## 2026-12-07 线上跑数 S06 失败根因与修复（v2 分支）

- 现象：dev1（`HP_ENV_FILE=.env.dev1` / `http://172.16.29.215`）跑方式 1（`--plan-count 3`，一条三子包），
  S01/S04/S05 通过后 S06 连续两次失败「保存调研信息后列表未出现“编辑公告”（信息未完善）（60s）」，
  申请单 `FW-YWB-CG20260138` 停在 `status=7 待调研`（报告 `reports/UI自动化-20261207-142150-sva/`）。
- 只读诊断（线上只读，未写数据）：
  1. 该调研项目 `state=1`、`infoComplete=0`、`modifyTime=createTime`，列表行只有「查看/完善信息」→ 保存未生效；
  2. 线上 `surveyProject/{list.js,edit.html}` 与本地逐字节一致（仅换行差异），排除前端版本差异；
  3. 按自动化同样顺序复现「打开编辑弹窗→填表→只调用页面自身 `validateRequired()`」：
     `getOneById` 详情回调晚于弹窗出现约 130ms，回填把「联系电话/项目概况」覆盖为空，
     校验返回「请填写联系电话」→ 保存被前端拦住、弹窗不关闭；30s 等 iframe 关闭 + 60s 等列表
     ≈ 实测 96～98s，与报告时长吻合；
  4. 线上响应比本地慢（本地详情回调几毫秒内到），因此本地一直没暴露、线上今天必现。
- 修复（`pages/survey_project.py`）：
  - 新增 `SurveyProjectPage.wait_edit_ready`（等 `[idname=projectName]` 有值并核对项目名），
    `fill_edit` 填表前先调用；`flows/s06_survey_info.py` 传入项目名；
  - `save_edit` 改为「点击保存后 iframe 未关闭即失败」，并把可见 Layui 提示一起抛出
    （原来静默等 30s 再报“列表未出现编辑公告”，拿不到真实原因）。
- 验证：
  - 线上只读复核（不点保存）：修复顺序下 `handlerPhone=13800138000`、三类评审指标 3 行、
    `validateRequired()` 返回空串；旧顺序返回「请填写联系电话」；
  - 本地：`env_check.py` PASS 43 / WARN 0 / FAIL 0；`pytest -q tests/unit` 41 passed；
    全量 `pytest -q` **76 passed / 3 skipped（262.67s）**；
    方式 2 全链 `UI自动化-20261207-M2-S06FIX`：success / **采购中**
    （申请单 GC-YWB-CG20260047，S06 7.9s、S13 301s，0 次重试）。
- 待跟进：线上失败单 `FW-YWB-CG20260138`（status=7，三子包已建）可用
  `--from S06 --request-code FW-YWB-CG20260138 --project-name "医院院内绿化养护服务采购项目"` 续跑，
  或换新单重跑；注意 `--resume` 只按 `UI自动化-` 前缀找单，自定义项目名时不会命中。
  线上跑数按 AGENTS 约定把输出重定向到 `reports/{runId}/console.log`，便于复盘。

## 2026-12-07 线上「确认后不再待分配监督员」→ S01 断言与续跑映射修复

- 现象：线上（`http://172.16.29.215`）跑 `--purchase-method 1 --plan-count 3`，S01 在「确认」后固定等满
  40s 失败：`采购申请状态未进入 ('待分配监督员',)（S01 确认后）（40s）；最后结果：None`
  （报告 `reports/UI自动化-20261207-215614-wto/`，申请单 `HW-YWB-CG20260224`）。
- 根因（线上代码核对 + 只读查单）：
  1. 线上 `HospitalPurchaseRequestServiceImpl.confirm()` 已改为**恒置 `待分包(8)`**，注释「主流程不再等待
     纪检分配：确认后直接待分包；需要监督员时仅站内信通知主任」；BT8 审批通过 / 指定承办干事末节点同样
     直接 `8`；`待分配监督员(22)` 降级为「历史兼容、仅给在途数据纠正」
     （`HospitalPurchaseRequestStatusEnum`、`JjjcSuperviseService`、`JjjcSupervisorAssignMapper.xml`、
     前端确认弹窗文案均已同步）。
  2. 旧栈（本地参考源码 `D:\Desktop\HuiZhouProject`）`confirm()` 仍是
     `skipSupervisorAssignment ? 8 : 22`，普通采购返回 22，所以此前本地/线上都能过 S01；
     线上这次发布后 S01 必然超时。
  3. 只读核对该单：`status=8`、`planType=1`、`urgentType=0/spotType=0`，`completedAt` 已在确认时刻写入
     → 确认本身成功，失败点只在自动化的状态断言口径。
  4. 纪检前端已同步放行新流程：`isPendingSupervisorAssignment()` 明确接受 `requestStatus=8`/`completedAt`，
     列表 `待分配` 只按「非 0/1/2/4/6」判定 → S04 在 status=8 上仍可分配。
- 修复（`automation_py/`，未改线上）：
  - `flows/s01_apply.py`：确认后接受 `待分包`（新流程）或 `待分配监督员`（旧栈），并按实际状态打印；
  - `flows/orchestrator.py`：续跑映射 `待分包 → S04`（新流程到待分包时监督员可能尚未分配；S04 幂等，
    已「监察中」会跳过），`待分配监督员 → S04` 保留；
  - `flows/common.py` + `flows/ui_state.py`：`wait_until` 新增 `describe` 钩子，状态等待超时报错带**实际状态
    文案**（原来只有 `最后结果：None`，看不到真实现场）；
  - 单测：`tests/unit/test_orchestrator.py` 映射更新；新增 `tests/unit/test_ui_state_wait.py`
    （待分包/旧状态均可通过、超时消息带实际状态）。
- 验证（**全部本地，未触碰线上**）：
  - `env_check.py`：PASS 43 / WARN 0 / FAIL 0；
  - `pytest -q tests/unit`：44 passed（基线 41 + 新增 3）；
  - 全量 `pytest -q`：**79 passed / 3 skipped（263.26s）**。
- 待跟进：线上需重跑确认 S01→S04→S05 行为；`D:\Desktop\HZonline` 22:06 同步的这批改动还涉及
  S13/S16/S18 相关前端（surveyArgument、auditManagement、purchaseAudit 等），锚点尚未逐页复核。
- 续跑既有单实测（`reports/UI自动化-20261207-RESUME02`）：续跑解析正确（`待分包` → S04），但 S04 被
  线上环境卡住：**纪检服务后端仍是旧版**，监察项目列表对 `status=8` 且无监督员的单显示「未到分配阶段」。
  只读核对（`/jjjc/supervise/projectPageList`，未写数据）：本单 `requestStatus=8 / supervisionStatus=未到分配阶段`；
  另有 `requestStatus=22` 的单仍显示「待分配」且未被纠正为 8 —— 说明部署中没有新 mapper 的
  `completed_at` 口径，`advanceSkippedSupervisorAssignments()`（22→8）也未生效。
  已确认 HP 侧写入了 `completed_at`（HP page 接口返回非空），因此是纪检侧未随本次发布升级，不是自动化问题。
- 续跑入口顺带修好两处（同日）：`--resume --request-code` 不再先按 `UI自动化-` 前缀搜（自定义中文项目名会被
  搜成空表）；`open_applications_tab()` 改为「有行或已显示暂无数据」都算渲染完成（`wait_table_settled`），
  避免上一次搜空后按单号再搜必然超时。
- 编排日志改为行缓冲（`scripts/run_full_chain.py`）：管道 / `Tee-Object` 下 `console.log` 边跑边写。
  此前 Python 对管道是块缓冲，一条 11 分钟的全链期间看不到任何进度（日志只在结束时落盘），
  排查时只能靠 CPU/进程间接判断；实测 3 秒探针首行已即时落盘，`--help` 退出码 0。

## 2026-12-08 线上 BT13 改 6 节点 + 纪检审计主任审批改版适配

- 现象（`reports/UI自动化-20261208-124303-nmu`，申请单 `FW-YWB-CG20260139`）：
  1. S20 失败：`Locator.wait_for: #handlerUserSelect 15000ms 超时`；重试又因上一轮遗留的
     `layui-layer-shade17` 遮罩把 `#searchBtn` 挡住而 30s 点击超时；
  2. S16 首轮失败：`.layui-layer-prompt` 等不到，重试因“申请单已到待审查与方式分配”跳过。
- 根因（线上代码 + 线上静态文件核对）：
  1. BT13 流程改为 6 节点，`采购办主任指定采购办干事` 独立成末节点（`process_purchaseExecutionApproval.bpmn20.xml`），
     「选采购办干事」的位置随类别不同：紧急短链(<3万) 在`采购办主任审批`，普通/紧急≥3万 在末节点
     （`WorkflowServiceImpl#isPurchaseExecutionHandlerSelectionTask`）；旧的 5 节点写法把选人挂在
     `采购办主任审批`，普通采购因此等不到 `#handlerUserSelect`。
  2. 纪检审计主任审批改版：意见从 `layer.prompt` 改为详情页内 `#directorOpinionInput`，点【通过】直接
     调 `pass` 并 msg 提示（部署版 `detail.js` 已无 prompt）；本轮实际已审批通过（`auditStatus=3`），
     只是 `directorOpinion` 为空（脏数据），重试靠状态推进跳过。
- 修复（`automation_py/`）：
  - `flows/s20_execution.py`：节点表改 6 节点，`mode=approve/assign_handler` + `handler=none/optional/required`；
    末节点“只选人无通过驳回”，采购办主任审批的选人改为可选（紧急短链才出现）；旧流程缺末节点时
    按“申请单已到采购中”跳过；
  - `pages/approval_workbench.py`：`complete_ui` 支持 `assign_only`/`handler_required`、失败 `finally` 关弹层；
    `submit_dialog` 兼容“无二次确认直接提示成功”；新增 `match_todo_row`（任务名精确优先）避免
    「分管院领导审批」串到「承办部门分管院领导审批」；
  - `pages/jjjc_purchase_audit.py`：`pass_director` 先填 `#directorOpinionInput`，点通过后同时兼容旧 prompt
    与新 msg；遇到“请先完成签名”时尝试复用本人常用签名（无常用签名则明确报错）；
  - 单测：新增 `tests/unit/test_bt13_nodes.py`；`test_approval_options.py` 补 `match_todo_row`（精确优先/包含兜底/过滤）。
- 验证：`pytest -q tests/unit` **51 passed**（含新增的 6 节点表、跨单拒绝、执行项目号兜底用例）；
  本地全量未跑通（12-08 本地栈未启动，`127.0.0.1` 连接被拒，smoke 全 ERROR，与本次改动无关）；
  线上 `--from S20` 续跑 `FW-YWB-CG20260139` **success**：BT13 六节点全部通过（含新末节点
  「采购办主任指定采购办干事」→ 采购办经办人 cy-cgb-jbr），申请单 `status=9 采购中`；
  只读复核 PASS（purchaseMethod=1、子包 3、预算计划 3、approvalStatus=3、执行项目 EP-20261211 A6）。
- 续跑中另修一处旧缺陷：`_wait_bt13` 的兜底只按“流程+任务名”搜索，会命中**别人单据**的同名待办
  （实测命中 `HW-YWB-CG20260092` 的「承办部门主任审批」）。现改为单号/执行项目号双码匹配，
  给了单号就不退化成只按任务名（`find_todo_index(request_codes=…)`）。

### 2026-12-08 下午：纪检审计双签名 + 需求审查行滞后

- 现象 1（`reports/UI自动化-20261208-144334-ftl`，单 `HW-YWB-CG20260226`）：S16 报
  `提交主任审批未成功：请先完成审计员签名`；审计员审理能过，主任审批又被签名拦下。
  线上 12-08 下午起，纪检审计**审计员提交审理**与**主任审批**都改为强制签名
  （`review.html` 新增 `#auditorScanSignBtn`，后端 `/jjjc/purchaseAudit/{id}/auditor/accountSignature` 返回 `saved=false`）。
- 修复（`pages/jjjc_purchase_audit.py`）：抽通用 `_ensure_signature`，审计员/主任共用：
  1) 有常用签名 → 点「复用签名」；2) 没有 → 监听页面自身的 `{role}/signQr` 响应取 token，
  在**第二个标签页**打开 `directorScanSign.html?token=…` 用鼠标手写并确认（勾“保存为常用签名”），
  PC 端轮询自动收到；签名后等提示变为“已选用常用签名/签名已上传”再提交。
- 现象 2（同报告后续 S18）：`需求审查列表 20s 找不到本单`；只读查 `/hospitalPurchaseDemandReview/page`
  确认记录存在（`reviewStatus=0 待发起审查`），用同一账号打开页面也能搜到 → 是**行生成滞后 + 只等 20s**。
- 修复（`pages/demand_review.py`）：`initiate` 最长等 180s、`review` 最长等 45s，中途反复搜索；
  超时输出当前列表前几行（`row_texts`），不再只抛定位器超时。
- 验证：`pytest -q tests/unit` 51 passed；线上 `--from S18` 续跑 `HW-YWB-CG20260226` **success**：
  S18（发起+五方审查）48.6s、S19 51.0s、S20 79.5s，`status=9 采购中`；只读复核 PASS
  （purchaseMethod=1、子包 3、预算计划 3、approvalStatus=3、执行项目 EP-20261213 A6、经办人 cy-cgb-jbr）。

### 2026-12-08 傍晚：复用签名的弹层在审理 iframe 内

- 现象（`reports/UI自动化-20261208-154344-qkn`，方式 7 院内议价，单 `HW-YWB-CG20260227`）：
  S16 报 `auditor 签名弹窗未出现：既没有可复用的常用签名，也没拿到扫码 token`。
- 根因：审计员账号在上一轮“扫码页手写”时勾了“保存为常用签名”，这次 `auditor/accountSignature`
  返回 `saved=true`，页面走「复用常用签名」分支；该弹层开在**审理 iframe 内部**
  （实测：顶层 `.layui-layer` 只有审理弹窗，iframe 内才有 `.auditor-account-sign-dialog` +
  按钮「复用签名/重新扫码/取消」）。`_try_reuse_signature` 只在顶层找，于是既点不到复用，
  也不会触发 signQr，20s 后报错。
- 修复：`_try_reuse_signature(frame)` 先查传入的审理/详情 iframe，再回退顶层页面。
- 验证：`pytest -q tests/unit` 51 passed（干净环境；在同一条 shell 里设了 `HP_ENV=online` 会让
  `test_env_file` 两个用例失败，是环境变量污染，不是回归）；线上 `--from S16` 续跑
  `HW-YWB-CG20260227`（方式 7 / 院内议价 / 3 子包）**success**：S16 25.8s、S18 37.8s、
  S19 60.8s、S20 87.6s，`status=9 采购中`；只读复核 PASS（purchaseMethod=7、
  inHospitalPriceType=1、子包 3、预算计划 3、执行项目 EP-20261215 A7、经办人 cy-cgb-jbr）。
- 已知偶发：S19 首轮 `审批提交未成功：无提示信息`（BT6 承办部门主任节点的确认框点了但 8s 内没等到
  “办理成功”提示），重试走“已在审批中/已办理过”分支后通过；重试机制已覆盖，暂不单独处理。

### 2026-12-08 晚：纪检审计改三段式（主审 → 复核审计员 → 主任）

- 现象（`reports/UI自动化-20261208-190015-cow`，方式 3，单 `FW-YWB-CG20260141`）：S16 报
  `提交主任审批未成功：请选择复核审计员`。此前 17:33 的方式 2 单能过，是**改版前**跑的：
  线上 `review.html` 16:33 还是 3115 字节（只有审计员签名），18:52 同步进来的是 5934 字节
  （新增复核审计员下拉、按钮改“提交复核”、新增驳回主审/审批历史）。
- 新流程（后端 `JjjcPurchaseAuditService`，与采购方式无关，方式 1/2/3/4/7 统一）：
  1. 主审：选复核审计员（`#reviewerUserId`，必选、不能自审、必须是审计员角色）+ 审计意见 +
     审计员签名 → 提交后状态 6「待审计复核」，提示「已提交复核」；
  2. 复核审计员（列表 `lay-event="reviewer"`「复核办理」，仅 `reviewerUserId=本人` 且状态 6）：
     复核意见 + 复核人签名 → 状态 2「待主任审批」，提示「已提交主任审批」；
  3. 主任：办理通过 → 状态 3「已通过」。
- 账号侧：候选接口只给「审计员角色且排除主审」。本次用 `sjyy`（显示名 **审计员乙**，
  userId `a7b1e223…`）做复核人，主审仍是 `sjyj`（审计员甲，本单推送时指定的审计员）。
  同时修正了 `fixtures/accounts.dev1.json` 里**重复的 `auditor` 键**（sjyj/sjyy 两行，JSON 后者覆盖前者）。
- 代码：
  - `core/env_profile.py`：新增 `OPTIONAL_FLOW_ROLES = ("auditorReviewer",)`，账号文件里配了才加载/登录
    （`accounts()` = 16 必需 + 可选；`extra_accounts()` 不再把它当自检账号）；
  - `pages/jjjc_purchase_audit.py`：`review()` 增加选复核审计员（`_select_reviewer`，按
    `HP_AUDIT_REVIEWER_KEYWORD` 匹配候选文案，缺省“审计员乙”）并兼容新旧成功文案；
    新增 `reviewer_pass()`（列表「复核办理」→ 复核意见 + 复核人签名 → 提交）；
  - `flows/s16_audit.py`：按「主审 →（待审计复核）复核 →（待主任审批）主任」推进，
    没配 `auditorReviewer` 时给出明确报错；`flows/orchestrator.py` 传入 `S.get("auditorReviewer")`；
  - 配置（gitignored）：`fixtures/accounts.dev1.json` 增加 `auditorReviewer: sjyy`；
    `.env.dev1` 增加 `HP_AUDIT_REVIEWER_KEYWORD=审计员乙`。
- 验证：`pytest -q tests/unit` 51 passed；线上 `--from S16` 续跑 `FW-YWB-CG20260141` **success**：
  主审选「审计员乙」→ 待审计复核 → 复核通过 → 待主任审批 → 主任通过，S16 32.4s、S19 31.6s、
  S20 107.3s，`status=9 采购中`；只读复核 PASS（purchaseMethod=3、子包 3、预算计划 3、
  执行项目 EP-20261218 A6、经办人 cy-cgb-jbr）。

### 2026-12-08 夜：S01 预算计划「可选」口径与后端不一致

- 现象（`reports/UI自动化-20261208-205802-ztr`、`VALIDPLAN01/02/03`）：S01 保存草稿被拒
  `储备项目不可引用或已被占用：<uuid>`；逐个排除重试仍失败（每次换一个 uuid 被拒），
  且重试时上一轮已勾选的计划仍被一起提交。
- 根因：
  1. 后端 `ProjectReserveServiceImpl.quoteLocked()` 校验 `status/approvalStatus/quoted/占用/有效期起止`
     （[:686-698](D:/Desktop/HZonline/hospital-procurement/src/main/java/com/hecheng/app/reserveproject/service/impl/ProjectReserveServiceImpl.java#L686-L698)），
     而发起页勾选框只看“是否过期”（`isReserveExpired`）：**未到生效日期**（GP2026-086~090，
     起始 12-11/12-15/12-19/12-23/12-27）和**审批未通过**（如 `7b4be212` `approvalStatus=PENDING`）
     的计划照样可勾选 → 保存必被后端拒。
  2. 组合发起失败后 `selectedReserveIds` 残留，重试会把旧计划一起提交（同一 uuid 连续被拒两次）。
- 修复：
  - `pages/procurement_apply.py::selectable_plan_groups` 从**页面自身表格数据**
    （`layui.table.cache['reserveLaunchTable']` / `selectableReserveRows`）补齐
    `status/approval_status/valid_start/valid_end`，按后端口径算 `eligible`（不额外调接口）；
  - `flows/s01_apply.py`：`_pick_group` 改成“边翻页边选”（找到干净组就在该页勾，不回翻）；
    保存被拒时解析 uuid 排除并重试（最多 6 次）；每轮先 `clearLaunchSelection`；
  - `scripts/probe_online_precheck.py`：预检区分“已生效”组大小，并提示未生效计划页面上仍可勾选。
- 验证：`pytest -q tests/unit` **56 passed**（新增 uuid 解析、排除、优先已生效、兜底 4 例）；
  线上全链 `FW-YWB-CG20260142`（方式 4、3 子包）**success**：S01 12.7s（第 3 页选中 3 个已生效计划）、
  S13 297s、S16 57.6s（三段式）、S20 113.4s，`status=9 采购中`；只读复核 PASS
  （purchaseMethod=4、子包 3、预算计划 3、执行项目 EP-20261219 A6、经办人 cy-cgb-jbr）。
- 单条发起（`--plan-count 1`）同口径：`selectable_plan_entries()` 也带 `uuid/eligible`，
  优先点后端会放行的计划；被拒时把该计划加入排除集继续下一条（不再“打开弹窗→被拒→换下一个”白跑）。
  实测（只读页面）：第 2 页 `GP2026-086~089` 标为 `eligible=False`、第 3 页 `7b4be212`（PENDING）同样不选；
  单测补 2 例（优先 eligible、被拒后换下一条）。


## 2026-12-11 被控系统同步后的本地验证（v2 分支）

- 同步范围：12-11 12:04～12:06 fast-forward（相对 12-07 同步点）：openresty 106 提交、
  hospital-procurement 48、discipline-supervision 24、procurement-execution 18、
  GovernmentProcurement 11、db 21（部署补丁包，非 Liquibase）、ebidding-business-approval 15、
  professor 3 等；本地栈 12:58～13:15 已在新代码上重启。
- 环境自检：PASS 44 / WARN 0 / FAIL 0；`pytest -q tests/unit` 58 passed；本地库 Liquibase 到
  `20261209-001`，纪检审计新增列/操作记录表、需求审查 skip 4 列、调研公告/线下名单表均已在位（无需补迁移）。
- 代码适配（本次改动，未提交前的工作区）：
  - **S06/S07**：调研「设置时间」从编辑弹窗移出（新增 `setTime.html`），S06 不再填起止时间；
    S07 改为「编辑公告 → 保存并提交主任审核 → 主任审核调研公告 → 设置时间发布」，
    新增 `submit_notice_for_audit` / `approve_notice_audit` / `set_time_and_publish`，
    调研项目新增状态「待主任审核内容」；征集截止时间改由 S07 写入 `ctx["survey_end_time"]`。
  - **S10**：送主任审批不再弹选人框（`submit_to_director` 改为直接确认）；按项目状态驱动、
    可续跑；主任评审按钮缺失时报出 `canDirectorReview=false` 与页面提示。
  - **S11/S13**：线下论证改版（不再抽取专家、不再指定组长、`result.html` 已删除）——
    S11 改为线下论证规划（只填论证起止+地点）；S13 改为 `offline.html` 手填名单
    （行内标记组长）+ 上传论证报告 + 提交并完成论证。
  - **审批扫码签名必填**（BT6/BT8/BT13/BT14/BT25）：`approval_workbench.complete_ui/complete`
    增加 `ensure_signature`（优先复用常用签名；无常用签名时解码二维码→扫码页手写并勾选保存）；
    新增 `core/qr.py`（cv2 解码）；`requirements.txt` 增加 opencv-python/numpy。
  - **S15**：政采三文件（需求书+实施计划+项目市场调查表）按编制页实际文件行判断；
    单文件保存判据改为「该行下载按钮可用」；**S18** 支持「跳过需求审查」（状态=待分配采购方式直接跳过）；
    HP 推送审计兼容「沿用原审计员、不弹选择框」分支。
  - **通用加固**：模块 iframe 隐藏/文档 body 被压成 0 宽时用唯一 nodeId 重新激活
    （`core/browser.open_module` + `content_ready`）；`find_row_by_text` 增加 DOM 兜底定位、
    `click_row_event` 在零尺寸布局下改用原生 click；调研论证列表搜索加目标行校验与重试。
- 本地实测（方式 2，单 `HW-YWB-CG20260230`，报告 `reports/UI自动化-20261211-M2-R0*`）：
  S01/S04/S05/S06/S07/S08/S10/S11 全绿（S07 23.7s、S10 15.8s、S11 5.3s）。
- **被控系统缺陷 1（阻塞 S10）**：12-10 提交 `554e7b64`「送主任审批去点名」删除了
  `hp_survey_round.director_user_id` 的写入，但结果列表过滤（`HpSurveyProjectMapper.selectResultPage`）、
  `canDirectorReview` 判定仍依赖它 → 全新调研单的主任在「调研结果管理」看不到本单、详情页没有
  【一键通过/提交评审结论】。实测该 round `director_user_id=NULL`（12-08 老 round 均有值）。
  本地临时补写该字段后 S10 通过（仅本地验证用，未写进代码）。
- **被控系统缺陷 2（阻塞 S13）**：`offline.html`「提交并完成论证」→ `saveOfflineResult(submit=true)`
  返回 500「系统异常，请联系技术人员」，事务回滚（`report_status` 仍为草稿、无审计记录）。
  请求体正常（名单 3 人含组长、报告已上传）；该路径 12-09 提交 `5f0883f3` 重写了
  「论证完成→过程材料打包→建审计」（`promoteRequestAfterArgumentDone`→`createAudit`→`ensureAttached`），
  12-08 的历史单同路径均有 `workflow_mode=3` 审计记录，说明此前可用，属本次同步引入/本地环境不兼容。
- 结论：**六种采购方式当前无法端到端跑通**，卡在上述两处被控系统缺陷，与自动化选择器无关；
  S01~S13 的适配已就绪，待被控系统修复后可继续 S15~S20 与六方式回归。
- 待跟进：
  - 厂商修复后重跑方式 2 全链，再跑六方式（1/2/3/4/7议价/7比价）。
  - S16 纪检三段式（主审选复核审计员+签名、复核、主任意见）本地未验证（依赖 S13 通过）。
  - 4 个全链 flow 用例（`test_p1_review`/`test_p2_requirement_audit`/`test_p3_procurement`/
    `test_p1_argument`）在当前新代码上会卡 S10（厂商缺陷），修复后应回绿。

## 2026-12-15 被控系统同步后的本地验证（v2 分支）

- 同步范围：12-15 02:14～02:16 fast-forward（相对 12-11 同步点）：openresty 36 提交、
  hospital-procurement 28、ebidding-business-approval 18、GovernmentProcurement 9、
  procurement-execution 3、discipline-supervision 1、db 3（部署补丁包）、registers 2、
  serviceplatform 1。本地栈 02:59～03:16 已在新代码上重启；Liquibase 到 `20261214-002`
  （`event_type`、技术参数 `brand/spec/model` 两批迁移已执行）。
- 环境：`env_check.py` PASS 44 / WARN 0 / FAIL 0；`pytest -q tests/unit` **60 passed**。
- 上轮两处被控系统缺陷进展：
  - **S10（已修）**：`95923866`（12-11 14:53）读侧改归口判定——结果列表按 `owner_dept_code` 过滤、
    详情 `canDirectorReview = 主任角色 + assertResultAccess + state=10`，不再比对已停写的
    `round.director_user_id`。12-15 同步已带上；本地实测**无需补任何字段**，S10 90.7s 通过。
  - **S13 500（根因查明，仍属被控系统缺陷）**：过程材料包 `HpSurveyArchivePackService.writeQccSection`
    在未生成背调报告（QCC）时写 `说明.txt`，线下论证名单还会写 `.csv`；12-10 `5f0883f3` 起
    `HpSurveyProcessPackAttachService.ensureAttached` 逐文件上传，第二个文件起走
    `saveGeneratedFreeFile → doUploadBytes`；filemanagerservice 的 `upload.types` 白名单
    无 `txt/csv` → 拒绝 `禁止上传该类型文件('txt')` → 500、整单回滚。影响所有未生成背调的调研单
    （自动化链不主动发起背调）与所有线下论证。**线上 215 已核查（12-15 只读）**：线上同路径实际成功、
    `说明.txt`/`.csv` 可下载，问题只在本地默认 filemanager 配置（详见下「线上 215 只读核查」）。
    **本地验证临时**在 runtime overlay 的 `upload.types` 追加 `txt,csv` 并重启 filemanagerservice
    （未改仓库；备份 `reports/sync-20261215/fileserver-app.properties.bak`，验证后恢复原值），S13 即通过。
- 代码适配（本次，v2）：
  - **S08**：货物类（D01）供应商技术参数每行必填「品牌/规格/型号」（12-14 `7f6a7621`/`bee121eb`；
    前端「货物类调研第N行必须填写品牌、规格、型号」+ 后端 `validateGoodsBrandSpecModel`）。
    `fill_supplier_reply` 检测 `.tech-table.show-goods` 后逐行填 `.js-brand/.js-spec/.js-model`；
    发起人侧不强制（S06 不受影响）。
  - **S13**：提交成功后页面约 0.6s 自动关窗，旧 `submit_offline_result` 在轮询里对 iframe 调
    `wait_for_timeout` 抛 `Frame was detached`；改用 page 轮询 + 收集提示，失败文案才报错。
  - **S16 本地环境**：纪检复核审计员（`auditorReviewer`=sjyy）登录 key 未同步 Redis DB7 →
    `/jjjc/purchaseAudit/page` 401「登录已过期」→ 列表空、复核步骤 20s 超时。新增
    `scripts/local_env.discipline_usernames()`：按账号配置动态取平台为「纪检监察平台」的角色
    （含可选复核审计员）；`run_full_chain`/`flows/s16_audit`/`env_check`/pytest 夹具统一使用；
    新增单测 `tests/unit/test_discipline_usernames.py`（2 例）。
  - **S10**：`director_pass_all` 先判 `is_enabled()` 再点（避免按钮已灰仍等确认框）；错误提示与
    注释改为归口口径。
  - **S11**：`GATHER_LEAD_MINUTES` 5→2 分钟——线下论证开始后列表仍保留「完善线下论证」，失败重试
    可自愈，每条全链省约 3 分钟；`S13` 首跑 155～156s（含约 2 分钟等待）。
  - **审批工作台**：新「退回上一节点」可选、驳回改「驳回发起人」、确认文案改「确定通过？」、
    点【办理】前先查 `/workflow/task/backoff/tasks/{taskId}`；实测与自动化兼容（按 `value=1` 选通过、
    只等 `.layui-layer-btn0` 与「办理成功」），无需改选择器。
  - **BT13 节点 1/2 候选人收紧**（12-11 `15e71cf0`）：按承办干事部门管辖解析；本地 cbbm1 部门=医务部，
    zhaoliu/libai 均有 NGR 角色 + 医务部 manageorg（SP），S20 六节点实测通过。
  - 顺带核对无需改动的项：S06 编辑页货物类三列表单（不强制）、S07 公告审核通过后清旧时间（利好）、
    S10 防重复审核闸/按钮显隐、调研结果「记录」时间线、`fill.html`/`situation.html` 新增展示、
    S15/S16/S17/S18 锚点、BT6 评标方式口径、采购申请状态枚举与 `STATUS_TO_STEP`、
    `procurementApply` 仅附件下载方式变化、S20 待办列与三层 iframe。
- 验证（**业务数据全部本地，未触碰线上数据**；线上仅做只读核查，见下）：
  - **方式 2 全链**：`HW-YWB-CG20260231` → `EP-20261223` A6，`status=9 采购中`；分三段完成
    （`M2-R01` S01~S13 首次 S13 500；放行后 `M2-R02` S13~S16；`M2-R03` S16~S20，S16 22.5s、
    S19 56.5s、S20 117.8s），报告 `reports/UI自动化-20261215-M2-R0{1,2,3}/`。
  - **六方式全新单回归**（放行文件服务 txt/csv 后，顺序执行、均 0 次重试；详见下表）。
  - 单测 60 passed；`env_check` PASS 44；本地库核对采购申请 status=9、审计 audit_status=2/
    workflow_mode=3、执行项目 A6。
- 待跟进：
  - 厂商修 S13 的 `说明.txt`/`.csv` 上传问题（跳过/转换这些文件，或各环境 filemanager 放行类型）；
    修前本地跑 S13 需临时放行：在 `%LOCALAPPDATA%\HuiZhouProject\local-stack\generated\runtime\filemanagerservice-*\appConf\app.properties`
    的 `upload.types` 末尾追加 `,txt,csv` 并重启 filemanagerservice（runtime overlay，不属仓库文件；详见
    `docs/问题台账.md` §8/§9，仅本机维护）。
  - **线上 215**：12-15 下午用户线上实跑方式 2 全链通过（`HW-YWB-CG20260231`，3 子包，审计含 `说明.txt`/CSV，
    `EP-20261224` A6，`verify_online_result.py` PASS）→ 当前线上不触发。仍建议厂商把放行持久化/或代码侧根治，
    并确认 215 的 `upload.types` 含 `txt,csv`，避免重部署回归；`HW-YWB-CG20260232`（16:55 起）像是一条未跑完的线上单。
  - 4 个全链 flow 用例未逐条重跑（单条约 10 分钟）；S10/S16/S08 修复后应能通过，但默认配置下仍会卡 S13 500。
  - 慢环境可把 `survey_end_minutes` 1.5 分钟调大（货物类 S08 需填三列，本地 24s 安全）。
  - 既有项未动：`STATUS_TO_STEP` 缺 20/21、BT13 紧急分支节点表、`state=8` 调研单续跑。

### 六方式回归（2026-12-15，本地，放行 txt/csv 后）

| 方式 | runId | 申请单 | 执行项目 | 结果 |
|---|---|---|---|---|
| 1 委托采购 | `UI自动化-20261215-M1-REG` | HW-YWB-CG20260232 | EP-20261224 A6 | success / 采购中 |
| 2 比选采购 | `UI自动化-20261215-M2-REG` | HW-YWB-CG20260233 | EP-20261225 A6 | success / 采购中 |
| 3 竞争谈判采购 | `UI自动化-20261215-M3-REG` | HW-YWB-CG20260234 | EP-20261226 A6 | success / 采购中 |
| 4 唯一来源谈判采购 | `UI自动化-20261215-M4-REG` | HW-YWB-CG20260235 | EP-20261227 A6 | success / 采购中 |
| 7 院内议价 | `UI自动化-20261215-M7Y-REG` | HW-YWB-CG20260236 | EP-20261228 A7 | success / 采购中 |
| 7 院内比价 | `UI自动化-20261215-M7B-REG` | HW-YWB-CG20260237 | EP-20261229 A7 | success / 采购中 |

报告目录：`automation_py/reports/UI自动化-20261215-M{1,2,3,4,7Y,7B}-REG/`（每条含 console.log / report.json / report.html）。
六条均 0 次重试、约 11.4 分钟/条（S13 约 156s 含 2 分钟等论证开始、S16 约 52～55s、S19 约 53～55s、
S20 约 128～148s）；库内核对 6 条申请单 `status=9 采购中`、执行项目 1/2/3/4 为 A6、7 议价/比价 为 A7。

### 线上 215 只读核查（2026-12-15 下午，未写线上业务数据）

最终结论：**线上 215 没有 S13 的 txt/csv 白名单问题，线上全链已实测通过**；该 500 只在本地栈默认配置
（以及任何未放行 txt/csv 的环境）出现。依据：

- **线上版本**：215 的 5 个静态页（`participate.html`/`list.html`/`offline.html`/`setTime.html`/
  `todoTaskList.html`）与 `D:\Desktop\HZonline` 快照（12-15 15:29 同步）逐字节一致（SHA256 相同），
  说明 215 已含 12-11/12-14/12-15 前端改动；`HZonline\hospital-procurement` 12-11 16:21 同步点
  `c4e8161a` 已含 `5f0883f3`（逐文件上传）。
- **12-15 16:20～16:32 用户线上实跑全链通过（只读核对）**：`HW-YWB-CG20260231`
  （医院档案整理及数字化保管服务采购项目，**方式 2 比选、3 子包各 1 计划**，含货物类计划）：
  调研 16:21 创建 → 16:26:25 论证完成（线下，QCC=NONE）→ 16:26:26 审计创建
  （`HW-YWB-SQ20260060`，HP `auditStatus=2`、纪检 `auditStatus=3` 已通过）→ 申请单 `status=9 采购中`、
  执行项目 `EP-20261224` A6、经办人 cy-cgb-jbr；审计过程材料 10 个**逐文件**，含 `说明.txt` 与
  `…线下论证参加人员名单.csv`（在线可下载）→ **12-15 同步后线上 S13 与全链正常**。
  另 `HW-YWB-CG20260232`（医院第三方医疗质量评价督导服务采购项目）16:55 起在跑，未见异常。
  `verify_online_result.py --code HW-YWB-CG20260231 --expect-method 2 --expect-plans 3` → **PASS**
  （审批状态 3、子包 [1,1,1]、审计已通过、执行项目 A6）。
- **线上只读预检（12-15 下午）**：`env_check.py` 线上 **PASS 29 / WARN 0 / FAIL 0**（含 sjyy 等全部账号）；
  PE 接口 200；可组合且已生效的预算计划最大组 **20 个 ≥ 3**（另有 3 个未生效会被过滤）；
  `UI自动化-20261215-线上-方式2-01/02` 名称空闲；执行经办人候选可读。
- **12-11 16:43 同路径成功实证**：线上审计 `a33621a0…`（申请单 `HW-YWB-CG20260230` / 项目「医务部货物类采购项目」，
  论证方式=线下、QCC=NONE，触发条件与本地 500 完全相同）创建于 **12-11 16:43:50**（线上 16:21 同步之后），
  其过程材料为**逐文件**共 12 个（`5f0883f3` 新路径格式，非旧 ZIP），其中：
  - `说明.txt`（fileId `2933EF3E…`）线上可下载，内容「本轮尚未生成背调报告。」；
  - `医务部货物类采购项目线下论证参加人员名单.csv`（fileId `908310D8…`）线上可下载，内容为真实名单。
- **12-11 16:43 那次成功是线上而非本地**：本地 FileService 日志 12-11 活动止于 14:21:24（本地栈当时已停，
  `ebidding-goverment-procurement.log.2026-12-11` 末条同为 14:21:24），且上述 fileId 的物理文件不在本地
  `fileserver\storage`、却在 215 可下载；本地库里的这条审计/附件记录来自 12-15 02:14 从线上恢复的库快照。
- **差异来源**：仓库 `filemanagerservice/confs` 21 套环境配置与 `src` 默认均无 `txt,csv`；线上 215 的部署配置
  额外放行了这两类（部署层/运维配置，不在仓库 confs 里）。本地 local-stack 每次启动按
  `filemanagerservice/target/classes/appConf/app.properties`（无 txt/csv）生成 runtime overlay，故必现 500。
- **仍建议**：厂商把 215 的 `upload.types` 放行 `txt,csv` 持久化到部署配置/仓库，或按代码侧方案
  （跳过/转换 `说明.txt`、名单 CSV→xlsx）根治，本地/线上/重部署都不再依赖环境配置；否则线上重部署
  filemanagerservice 若回到默认白名单仍可能回归。


## 2026-12-21 被控系统同步后的本地验证（v2 分支）

- 同步范围：12-15→12-21 大批量更新：openresty 122 提交、hospital-procurement 64、ebidding-business-approval 37、
  GovernmentProcurement 21、db 12、discipline-supervision 8、procurement-execution 7、templateservice 3、
  registers 2、filemanagerservice 1（`f3cfde3` 上传白名单放行 `txt,csv,html`）；professor 0。
  本地栈 12-21 16:47～17:05 重启；Liquibase 到 `20261220-002`。
- 环境：`env_check.py` PASS 44 / WARN 0 / FAIL 0（先重建 filemanagerservice，见下）；`pytest -q tests/unit` **60 passed**。
  **未触碰线上**。
- 关键发现与改动：
  - **S13 的 txt/csv 500 已由 `f3cfde3` 根治**（`upload.types` 追加 `txt,csv,html`）。但本地 `local-stack` 的
    `filemanager-jar` **只运行既有 `target` jar + 用 `target/classes/appConf` 生成 runtime overlay，不自动构建**；
    本地旧 `target`（10-29 构建 / 11-02 classes）仍无 txt/csv → 需手动重建（Maven 3.9 下 pom 的 shade 1.2.1 不可用）：
    ```
    set JAVA_HOME=C:\Users\Grayson\.jdks\corretto-1.8.0_512
    cd D:\Desktop\HuiZhouProject\filemanagerservice
    mvn -o -DskipTests clean compile
    mvn -o -DskipTests jar:jar org.apache.maven.plugins:maven-shade-plugin:3.2.4:shade
    # 再 local-stack.ps1 start-service -Service filemanagerservice（会新建 runtime overlay）
    ```
    **必须 JDK8 + clean compile**：第一次残留的编译产物 `ResponseUtils.class` 带 `Unresolved compilation problems:
    MimetypesFileTypeMap cannot be resolved` → 下载任务在 `setContentTypeHeader` 抛 `java.lang.Error`，被
    `BusinessExecutor.submit` 的 Future 吞掉（无日志无响应）→ filemanager **17707 下载全部挂起**（`/health` 正常）→
    新版 `HpSurveyArchivePackService.downloadFile`（`fileservice.downLoadServerUrl.internal`，S13 过程材料挂接时按
    fileId 下载原件）卡死、事务持 `hp_survey_argument` 行锁 → S13 提交/后续保存请求超时（`无提示信息`）、MySQL `LOCK WAIT`。
    干净重编后 17707 下载恢复（curl `200 / 0.1s`），S13 通过。**本地构建坑，非被控系统缺陷**。
  - **S01 二级子计划**（12-20 `0e27dcec`/`e8c3f955`）：`project_reserve.parent_uuid` / `ReserveLibraryVO.childCount`；
    后端拒「有子计划的父计划」（`该计划已包含子计划，不能直接引用：<uuid>`）。改 `scripts/seed_local_plan.py`：
    来源 `AND parent_uuid IS NULL` + 克隆 `parent_uuid=None`（旧脚本把来源的子计划父子关系一起复制 → 17:46 种的 9 条
    全部挂在采购办 `TEST-2026-HLB-002` 下）；改 `pages/procurement_apply.py::selectable_plan_groups`：读页面 row 的
    `childCount`，`childCount>0` 的父计划不算 `eligible`。18:08 重种 6 条为正常一级服务类计划。
  - **S10 补交闸门**（`290b7795`/`d9074911`）：全新链路不点「提醒补交」→ 材料已结清、无影响；S10 90.5～91.1s 通过。
  - **审批工作台待办 NGR 默认筛选 / 跨平台角色解析**（`df32f3b0`/`59fe2b7`/`3ffa873`/`9a2dc05`）：BT14/BT6/BT13
    的 `BUSINESS_KEY_` 无平台段，SQL 按当前筛选值（NGR）兜底 → 默认 NGR 下待办可见，**无需改** `approval_workbench.py`；
    实测 S15（BT14）、S19（BT6 三节点）、S20（BT13 六节点，含 libai/fgld/fgyld）全部通过。
  - **S16 纪检审计改版**（`80e5bbd` 相关审计报告非必须 / `9ceeba7` 单文件展示 / `fca5c16` 需求书 / `58f97bb` 送审报告）：
    自动化仍走「OnlyOffice 保存→等已保存→提交」，`review.js` 仍按 reportStatus=2 渲染「已保存」→ 无需改；S16 52.8s 通过。
  - **S05 政采字段 / S01 政采计划**（`M7Y-R01` → `M7Y-R02` 实测）：12-21 本地 2027 计划（`category_code=TEST-2026-YWB-xxx`）
    让 S01 可能选到**政采=是**的计划（`198 门诊药房自动化发药系统`）。这类计划：① S05「新增子包」弹窗会显示政采字段
    （评标方式/投标有效期/**货期/工期/服务期必填**），不填保存被拦「请填写货期」；② 分包确认后调研由
    `HospitalPurchaseGovSurveyHandoffService` 移交**政采平台**，院内 `hp_survey_project` 无记录 → S05 末步找不到单。
    修：`pages/package_management.py`（`add_subpackage` 在 `#dialogSupplyPeriod` 可见时填 `30日历天`、投标有效期空则 60；
    `PackageManagementPage.__init__` 先 `close_all_layers` 清残留弹窗，重试不再被模态 iframe 挡住）；
    `pages/procurement_apply.py`（`eligible` 排除 `gov=是`；`selectable_plan_entries` 带 `gov`）；
    `flows/s01_apply.py`（`_pick_group` 含非 strict 回退、单条分支 pool 都跳过 `gov=是`；单条分支新增 `--plan-keyword`）。
  - **M7B 比价同步截断（被控系统/数据缺陷）**：`M7B-R01`（计划 199，`category_code='TEST-2026-YWB-082'` 17 位）到采购中后
    执行项目停 A4「审批中」：`hospital_purchase_sync_task` 行 `NEGOTIATION / source_purchase_method=7 / target_purchase_type=3`
    **FAILED**×3 —— `Data truncation: Data too long for column 'category_detail_code'`（`purchase_item.category_detail_code`
    `varchar(15)` 塞不下 17 位）。方法 1–4 的 sync_scene（BT13/REGISTRATION）不写 `purchase_item`（item_count=0）→ 不受影响；
    `M7Y-R02` 用 `category_code=NULL` 的种子计划 → 成功（item_count=1）。自动化侧用 `--plan-keyword 种子` 重跑
    `M7B-R02` 验证流程；需厂商放宽 `purchase_item.category_detail_code` 或修正 2027 测试计划 `category_code ≤ 15`。
  - **S11 首次偶发超时**：`M2-R01` 首次点保存规划 30s 无提示（`保存线下论证规划后弹窗未关闭：无提示信息`），重试 5.1s 成功；
    `M1-R01` 首次即成功（5.0s）。`extract.html` 与后端保存规划 12-15 以来无 diff → 暂列待观察，未改代码。
  - **后置/无关变更（不进 S01–S20）**：`085797fc` BT29 委托采购「采购文件与公告」审批（委托协议后/推荐供应商前，采购中之后）；
    `3ffa873` BT28 政采回传；`f7160aa`/`c4ee53d8` BT1 首审；`b3947d6a` 监督员最晚分配节点闸门（比选设置开标议程/竞争·唯一谈判
    发布谈判公告/议比价编辑邀请函；S04 已提前分配）；预算子计划管理页、归档/预览、议比价按钮等。
    本地 12-21 新 Liquibase 2 个 changeset **未执行**（`entrusted_file_return` 表缺，只影响采购中后 BT29）。
- 验证（**全部本地，未触碰线上**）：
  - **方式 2**：`M2-R01` S01→S11 通过（S11 首次超时重试过）；S13 首次超时（本地 FM 下载挂起）→ 重建 FM 后
    `--from S13` 续跑 `M2-R01-RESUME` 全链成功：S13 87s、S15 30.8s、S16 52.8s、S18 41.6s、S19 55.7s、S20 120.4s →
    `HW-YWB-CG20260252` `status=9`、`EP-20261254` A6、审计 `935259cc…` `audit_status=2`/`workflow_mode=3`
    （过程材料含 `说明.txt`×2、`…线下论证参加人员名单.csv`，默认 filemanager 配置，无临时放行）。
  - **六方式全新单回归**（默认 filemanager 配置，无需临时放行）：见下表。
  - 单测 60 passed；`env_check` PASS 44。

### 六方式回归（2026-12-21，本地）

| 方式 | runId | 申请单 | 执行项目 | 结果 |
|---|---|---|---|---|
| 1 委托采购 | `UI自动化-20261221-M1-R01` | HW-YWB-CG20270003 | EP-20261255 A6 | success / 采购中 |
| 2 比选采购 | `UI自动化-20261221-M2-R02` | HW-YWB-CG20270004 | EP-20261256 A6 | success / 采购中 |
| 3 竞争谈判采购 | `UI自动化-20261221-M3-R01` | HW-YWB-CG20270005 | EP-20261257 A6 | success / 采购中 |
| 4 唯一来源谈判采购 | `UI自动化-20261221-M4-R01` | HW-YWB-CG20270006 | EP-20261258 A6 | success / 采购中 |
| 7 院内议价 | `UI自动化-20261221-M7Y-R02` | HW-YWB-CG20260253 | EP-20261259 A7 | success / 采购中（首次 `M7Y-R01` 选中政采=是计划 198 → S05 货期/政采移交问题，已修后重跑） |
| 7 院内比价 | `UI自动化-20261221-M7B-R02` | HW-YWB-CG20260254 | EP-20261261 A7 | success / 采购中（首次 `M7B-R01` 选中 `category_code` 17 位的 2027 计划 199 → 比价同步写 `purchase_item` 截断，被控系统缺陷；改用种子计划 `--plan-keyword 种子` 重跑） |

报告目录：`automation_py/reports/UI自动化-20261221-M*-R0*/`。

## 2026-12-21 上传文件展示名

- S08 / S13 / S19 不再把 `wjc测试文件.pdf` 的原名传进被控系统。`core/upload_names.py`
  上传前复制到 `fixtures/files/named/`（gitignore）：
  - S08：`{企业名称}调研响应测试文件.pdf`。企业名称取供应商登录后顶栏
    `#system_username` 的 `title`（`legalName`）；取不到才用登录账号。
  - S13：`线下论证测试报告.pdf`。
  - S19 方式 4：`唯一性论证测试会议纪要.pdf`。页面 `ensureUniquenessMinutesName`
    会把不含「唯一性论证会议纪要」的名字改成 `唯一性论证会议纪要_原名`，规定名已含该关键字，不再被改写。
  - `ctx["uniqueness_attachment"]` / `HP_UNIQUENESS_ATTACHMENT` 仍用调用方指定的文件和原名。
- 列表等待改为同时匹配「已上传」和规定文件名（S08 `#replyFileList`、S13 `#resultFileList`、
  S19 `#attachmentRows`）。
- 新增子包 `#dialogPackageReason` 填写「分包说明输入测试」，写入 `subpackageDescription`。
  提交 `99bc414`。

## 2026-12-22 线上自检账号

- `env_check.py` 的采购执行业务接口、预算计划接口不再写死 `cbbm1`。
  生产 `.env.prod` 的承办干事是 `wuchao`，写死账号会去找不存在的 `HP_PASSWORD_CBBM1`。
  现与账号登录段一样，取 `accounts()` 里的 `applicant`。
- `tests/smoke/conftest.py` 的 5 个冒烟角色同样不再写死本地账号，改取
  `applicant/director/supervisor/auditor/supplier1`。生产 `pytest tests/smoke` 25 passed。
- `probe_online_precheck.py`、`verify_online_result.py` 不再写死 `cbbm1`/`sjyj`，
  分别取配置里的 `applicant`、`auditor`。预检打印「未生效计划」时的 `⚠` 在
  PowerShell 5.1 GBK 控制台会 `UnicodeEncodeError`，已改成「注意」并让脚本输出用 UTF-8。
- 生产只读预检（`.env.prod`，承办干事 `wuchao`）：项目名「医院临床路径规范化管理咨询服务采购项目」空闲；
  采购执行接口 200（项目 132、经办人候选 18）；每条 3 个计划，服务类非政采同一页最多 10 个，
  已生效最大兼容组 55，足够。2 个计划未到有效期，不在本次所需范围内。

## 2026-12-22 审批弹窗勾「通过」的点击竞态（线上 S19/S20 偶发失败）

- 现象：线上 `.env.prod` 全链 S19/S20 偶发 `Frame.wait_for_function: Timeout 5000ms exceeded`
  （`_choose_pass` 勾「通过」后 5s 未 checked）。当天 4 次运行：CG20260035 的 S19/S20 首次各失败一次、重试通过；
  CG20260037（比选）、CG20260038（竞争谈判）在 BT13「采购办主任审批」两次重试均失败；CG20260036（委托）一次通过。
  **与采购方式无关**：BT13 BPMN 只按普通/紧急与预算分流；两条卡住待办的任务详情
  `hasPassRejectPermission=true / userSelectionType=NONE / auditResult 1通过|0驳回` 与通过时一致；
  12-21 本地 M2/M3、12-15 线上方式 2 均通过。这个错误在审批弹窗里 12-22 首次出现。
- 根因（线上只读复现）：Layui 弹层 `layer.open` 默认 anim=0（`layer-bounceIn` 0.3s，scale 0.5→1）。
  动画期间 iframe 内元素的相对坐标不变，Playwright 的 stable 检查感知不到父文档的 scale，
  按坐标点击会随动画推进偏到相邻控件——点偏后选中的是「退回上一节点」，`input[value=1].checked` 始终为 false。
  本地从未复现的原因：本地 nginx 静态资源 `no-cache`（`DEV_STATIC_CACHE_POLICY`，镜像构建才回置 `max-age=3600`），
  弹窗 iframe 加载稳定 228～246ms，radio 可见时动画已到 ≥98%（剩余位移 ≤5px）；线上缓存命中时 iframe 50～100ms
  就起来，radio 落在动画 30%～65%（剩余位移 60～124px），机器一忙（17 个 context）点击派发晚 30～80ms 就偏。
  另：本地 openresty 的 `toCompletePage.js`（57,702B）与线上（65,340B，12-20 知签版）不是同一构建。
- 改动（`pages/approval_workbench.py`）：
  - `open_dialog` 返回前新增 `wait_open_animation_done`：弹层 iframe 在顶层的盒子连续两次（间隔 120ms）一致才返回；
    拿不到盒子或超时（3s）不阻断，返回 False。线上实测多等 262～390ms，点击时盒子恒为最终尺寸。
  - `_choose_pass` 改为最多 3 次：点后 1.5s 未 checked 则重新定位再点（点偏到相邻 radio 只是前端状态，
    再点「通过」即切回；线上真实 radio 组验证 3/3 切回），3 次均失败抛 `AssertionError`。
- 顺手修：`tests/flows/test_p2_requirement_audit.py`、`test_p3_procurement.py` 的 `s16_audit(...)` 补
  `reviewer_session=flow_sessions.get("auditorReviewer")`（12-08 三段式后这两个可选用例没更新，
  跑到 S16 必报「没有配置 auditorReviewer 账号」）。
- 验证：生产 `env_check` PASS 29 / WARN 0 / FAIL 0；`pytest -q tests/unit` 71 passed（新增
  `test_approval_dialog_settle.py` 7 条）；全量 `pytest -q` 106 passed / 3 skipped；本地 p3 全链（方式 2，含 MQ 桥接）
  1 passed，S20 BT13 六节点通过到采购中；线上只读复现（提交置空）：修复后 6/6 勾选一次生效，两条待办仍为待办、
  `signStatus.signed=false`。
- 待观察（未改）：`confirm_or_msg` 对确认框按钮的坐标点击同样发生在弹层动画期间，理论上有同类风险，未观测到失败。

## 2026-12-24 线上登录平台选择页偶发不渲染 → `_ui_login` 超时重试 1 次（线上 `.env.prod` 第 17 个账号整链失败）

- 现象：线上 `.env.prod` 全链登录到第 17 个账号 `cy-byd`（supplier3）时报
  `Page.wait_for_selector: Timeout 40000ms exceeded`（`.body-con .item`），前 16 个账号全部登录成功。
  "前一秒还好好的"：当天 15:51 / 16:05 两次运行同一账号同一流程正常。
- 根因（线上只读排查，未复现）：不是配置/账号问题——HTTP 登录 `cy-byd` 后 `select.do` 0.03s 返回
  3 个平台（含采购交易系统/供应商）；用同一套 `BrowserSession`（headless）再登录 13s 成功。
  平台选择页 `.body-con` 是空容器，卡片只由 `selectPlatform.js` 在 `SelectPlatformAction/select.do`
  成功后渲染，失败只弹 toast。生产 `select.do` 有两条"永远不出卡片"的异常路径，本地源码里的兜底都未部署到生产：
  ① 请求缺 `userLoginInfo` cookie → `delAllCookie` NPE → Tomcat 直接断连（线上实测无 cookie 请求
  `Remote end closed connection`）；② `redis[userId]` 登录快照缺失（`loginOut.do` 会 `keys *userId*` 全删）。
  那次运行里 `cy-byd` 是唯一一个"旧缓存失效 → 回退重新 UI 登录"的账号（`.sessions` 时间戳还原），
  具体触发了哪条路径事后无法区分——自动化这一步原本没有任何现场。
- 改动（`core/session.py`）：原 `_ui_login` 主体原样移到 `_ui_login_once`；`_ui_login` 改为
  单次尝试内任何 Playwright `TimeoutError` 视为瞬态：打印超时定位器、`close()` 收掉本次 context、
  从登录页整个重来 1 次（`retries=1`，约 15s），仍失败抛最后一次的错。密码错/验证码连错
  （内部 `max_attempts=4` 后抛 `RuntimeError`）与「平台选择页没有 XX」不重试。
- 验证：`pytest -q tests/unit` 75 passed（新增 `test_session_login_retry.py` 4 条）；生产真实登录
  正常路径 `open()` 2.1s；模拟首试超时后真实重试 21.1s 成功（`attempts=2 closed=1`）。
  改前生产 `env_check` 未跑全量（会把 11 个有效缓存会话顶掉），以定向探测（登录 + `select.do`）代替。
  全量 `pytest -q` 需本地栈，本次未启动，待下次栈起后回归。
- 待办：① `_select_platform_role` 超时时截图 + 抓 `select.do` 响应/`layer.msg` 落 `reports/{runId}`
  （toast 约 3s 自动消失，需在等待期间轮询抓取）；② 提单生产部署 `SelectPlatformAction.select` 的 NPE 修复。

