# 土壤污染详查数据系统

环境工程师、采样员和数据分析师共同管理农用地和建设用地土壤污染详查，记录样品检测结果和风险分级，核验修复效果后按地块编制污染管控方案。

界面使用 Vue 3 + Vite + TypeScript，服务使用 FastAPI（Python）。
两边各自独立启动，前端 dev server 已关掉自动打开页面，启动后按终端打印的地址手工打开。

## 目录结构

```text
.
├── frontend/                 Vue 3 + Vite + TypeScript 前端
│   ├── src/views/WorkbenchView.vue|tsx  全部模块共享工作台
│   ├── src/data/modules.ts              18个业务模块配置
│   ├── src/api/              统一请求封装
│   └── vite.config.ts        dev server 配置（open: false）
├── backend/                  FastAPI（Python） 后端
│   ├── app/routers/resource.py  通用查询/导出/登记/动作接口
│   ├── app/services/<key>.py    每个模块独立领域逻辑
│   ├── app/services/base.py     共享服务骨架
│   └── app/store.py          内存数据仓库与示例数据
├── .gitignore
└── docker-compose.yml
```

## 启动

### 后端

```bash
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
./run.sh
```

健康检查：`curl http://127.0.0.1:8000/api/health`

### 前端

```bash
cd frontend
npm ci
npm run dev
```

前端默认监听 `http://127.0.0.1:5173/`，dev server 不会自动打开浏览器，
需要自己访问。`/api` 由 vite 代理到后端 `http://127.0.0.1:8000`。

## 业务模块

| 模块 | 目录 | 业务对象 | 主要字段 |
| --- | --- | --- | --- |
| 地块登记 | `plot_register` | 地块档案 | 地块编号、地块位置、地块类型 |
| 采样布点 | `sample_point` | 采样点位 | 关联地块、点位编号、经纬度 |
| 样品流转 | `sample_dispatch` | 流转档案 | 采样点位、样品编号、样品类型 |
| 检测结果 | `detect_result` | 检测报告 | 样品编号、检测项目、分析方法 |
| 风险分级 | `risk_grade` | 分级结果 | 关联地块、污染物种类、污染程度 |
| 修复方案 | `remedy_plan` | 方案文档 | 关联地块、修复目标、修复技术 |
| 修复进展 | `remedy_progress` | 实施记录 | 关联方案、施工阶段、完成进度 |
| 效果评估 | `effect_assess` | 评估报告 | 关联方案、评估指标、修复前值 |
| 管控措施 | `control_measure` | 管控档案 | 关联地块、管控类型、管控范围 |
| 监测井管理 | `monitor_well` | 监测井档案 | 井位编号、关联地块、井深 |
| 地下水检测 | `groundwater_test` | 地下水数据 | 关联监测井、检测项目、检出值 |
| 农用地安全 | `agriculture_safe` | 安全利用 | 关联地块、农作物、超标元素 |
| 技术评审 | `tech_review` | 评审档案 | 评审项目、评审专家、评审意见 |
| 企业监管 | `enterprise_super` | 监管档案 | 企业名称、所属行业、监管地块 |
| 信息公开 | `public_disclose` | 公开档案 | 公开事项、公开内容、公开渠道 |
| 数据汇总 | `data_summary` | 汇总报表 | 汇总范围、时间周期、详查地块 |
| 质量控制 | `quality_control` | 质控记录 | 质控项目、质控措施、平行样 |
| 技术培训 | `training_record` | 培训记录 | 培训主题、培训对象、培训讲师 |

## 换井续接联（停旧井 / 启新井井次测序专项）

针对“旧报告只写旧井编号、换井后复盘一致性不足”的问题，新增独立的**换井续接联**工作流（前端路由 `/well-continuation`，导航栏“换井续接联”；监测井管理页顶部也有入口）。它以一张续接联为聚合根，把**实际测井档案、监测轮次（第 8 轮旧井 / 第 9 轮新井）、现场采样凭证、落库样品、检测接收回执、旧井停采通知、同一超标号的加测单**关联成可复盘链条，并把关键状态镜像回 `monitor_well` / `groundwater_test` 通用模块与跨模块链路查询。

固定验收场景（地块 `PLOT-WC-01`）：旧井 `MW-OLD-01` 第 8 轮迟到样总砷超标（超标号 `EXC-GW-2026-R8-01`）；新井 `MW-NEW-01` 第 9 轮例行任务 `REQ-R9-MW-NEW-01-20261203` 已领用；原回执 `RCP-GW-2026-R8-EXC01` 暂扣；已批准停采通知 `STOP-MW-OLD-01-20261205` 与加测请求 `ADD-GW-2026-R8X-01` 同批到达。

标准闭环（前端“一键标准演练”或 `POST /api/well-continuation/scenario/replay` 可整体重放）：

1. 补传第 8 轮现场凭证 → 超标旧样先落库，物理井/轮次/采样时间固化；同一凭证重复补传只计一次，同一时刻另一口井凭证单独留档；回执保持暂扣。
2. 监测井管理页**核销**续接联 `WCL-2026-R8R9-01`，第 8 轮已取旧样同步核销。
3. 外业**领取唯一加测任务**（同一加测号），领取时一并确认旧井停采生效；旧井状态置“已停采”，加测承担井按续接结果解析为新井 `MW-NEW-01`；重复领取被拒。
4. 用**同一原回执号补发检测回执**（不变号）。
5. 返回加测页用同一加测号续办，`GET /add-tests/{add_no}/eligibility` 凭原回执核对原安排：旧井已无资格，新井有资格可出发；第 8 轮旧样仍保留第 8 轮/旧井身份，新井第 9 轮不重复开单（重复数为 0）。

关键接口（同时挂载 `/api/well-continuation`、`/api/well_continuation`、`/api/well-switch`、`/api/well-relay` 四组前缀；`POST /action` 支持中文动作分派）：

| 方法与路径 | 作用 |
| --- | --- |
| `GET /api/well-continuation/scenario` | 完整场景快照 + 14 项不变量自检结果（验收主入口） |
| `POST /api/well-continuation/vouchers/upload` | 凭证补传/补录（凭证号或内容指纹幂等，落库固化物理井与时间） |
| `POST /api/well-continuation/links/{link_no}/write-off` | 监测井管理页核销续接联（旧样同步核销） |
| `POST /api/well-continuation/stop-notices/{notice_no}/confirm` | 确认旧井停采生效（通用 `/api/monitor_well/{id}/actions` 的“停采确认”会反向回灌） |
| `POST /api/well-continuation/add-tests/{add_no}/claim` | 领取唯一加测，可 `confirm_stop=true` 同时确认停采 |
| `GET/POST /api/well-continuation/add-tests/{add_no}/eligibility` | 凭原回执核验当前出发资格与续接承担井 |
| `POST /api/well-continuation/add-tests/{add_no}/depart` | 资格通过后登记出发 |
| `POST /api/well-continuation/receipts/{receipt_no}/reissue` | 同一原回执号补发 |
| `POST /api/well-continuation/scenario/replay` / `POST /reset` | 一键重放标准剧本 / 重置种子场景 |

自检脚本（纯标准库 + 领域服务，覆盖上述全部不变量；`--http` 模式对运行中的服务做全流程断言）：

```bash
cd backend
.venv/bin/python scripts/verify_well_continuation.py            # 直接驱动服务（临时库）
.venv/bin/python scripts/verify_well_continuation.py --http http://127.0.0.1:8000
# 或：make verify
```

专项台账默认写入 `backend/runtime/well_continuation.sqlite3`（可用 `WELL_CONTINUATION_DB` 覆盖），与通用模块的 `runtime/workbench.sqlite3` 相互独立；首次启动自动播种固定场景。

## 约定

- 全部模块共享`frontend/src/views/WorkbenchView.vue|tsx`和一套资源路由。
- 各模块的校验和状态流转位于对应的服务文件中。
- 列表接口统一返回 `{ items, total, page, size }`，动作接口统一返回 `{ ok, message }`。
- 状态流转只允许在 `app/services` 里改，路由层不做业务判断。
