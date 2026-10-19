# StockInsight 项目规划

> 文档状态：已批准的项目基线（Milestone 0）
>
> 目标版本：v0.1.0
>
> 最后更新：2026-10-13
>
> 时区基准：Asia/Shanghai

## 1. 项目背景和目标

StockInsight 是面向个人投资研究的中国 A 股 Web 平台，用于集中查看股票基础信息、历史日线行情、基础技术指标和数据更新状态。v0.1.0 的目标是先建立一条可验证、可追溯、可重复执行的数据链路：从合规的数据源采集数据，经过校验与标准化后写入 PostgreSQL，再由 API 和前端展示。

平台是研究工具，不是证券交易系统；不连接券商账户、不执行交易、不承诺收益，也不把未经验证的模型输出表述为确定的投资建议。

## 2. 目标用户与核心使用场景

目标用户是希望自行研究 A 股、理解数据来源和更新时间的个人用户。v0.1.0 支持以下场景：

1. 按代码或名称搜索 A 股股票并查看基础信息。
2. 查看某只股票的历史日 K 线、成交量以及 MA5、MA20、MA60。
3. 查看行情的数据源、价格口径、最近更新时间和同步任务状态。
4. 由受控的本地运维入口手工补采指定股票和日期区间。
5. 在交易日收盘后由独立调度进程执行幂等增量更新。

## 3. 功能范围与明确不做的功能

### 3.1 v0.1.0 范围

- 股票基础信息管理与 A 股代码搜索。
- 历史日线行情采集、校验和 PostgreSQL 持久化。
- K 线、成交量、MA5、MA20、MA60 展示。
- 数据更新状态、手动更新和收盘后定时增量更新。
- 基础日志、统一异常处理和自动化测试。

2026-10-13 经项目所有者本轮明确要求，首版后补充股票入门教育：主页学习入口、独立 `/learn` 路由、基础概念与图表讲解、教学示意和理解测验、术语词典与官方学习链接。作为现有研究体验的前端扩展，不增加交易执行、个性化买卖建议或财报/估值分析功能。内容目标是帮助理解数据与流程，不能保证学习者盈利；教学示例明确标注非真实行情。详见 [docs/STOCK_LEARNING.md](docs/STOCK_LEARNING.md)。

### 3.2 v0.1.0 不实现

- AI 涨跌预测、自动交易、券商连接和任何真实下单。
- 用户收费、高频/Tick 数据和分布式计算集群。
- RSI、MACD、财报估值、用户账户、自选股、模拟组合、风险画像、组合分析、回测和个性化报告。

上述扩展项仅保留清晰的模块边界，不提前创建未经需求验证的业务实现或数据库表。

## 4. 技术栈及选择理由

| 层级 | 技术 | 选择理由 |
| --- | --- | --- |
| 后端 | Python 3.12、FastAPI、Pydantic | 类型明确，OpenAPI 支持完善，适合数据 API |
| ORM/迁移 | SQLAlchemy 2、Alembic | 数据访问与 Schema 版本可追踪 |
| 数据处理 | Pandas、NumPy | 适合 OHLCV 转换和确定性指标计算 |
| 测试/质量 | Pytest、Ruff | 支持单元、集成测试和统一静态检查 |
| 前端 | Vue 3、TypeScript、Vite | 组件化、类型安全、构建链简洁 |
| UI/图表 | Element Plus、Apache ECharts | 覆盖通用 UI 与金融图表需求 |
| 状态/路由/HTTP | Pinia、Vue Router、Axios | 与 Vue 生态一致，职责清晰 |
| 数据库 | PostgreSQL | 约束、索引、事务和 UPSERT 能力成熟 |
| 本地/部署 | Docker Compose、Nginx 或 Caddy | 便于复现和后续单机 Linux 部署 |

初期采用模块化单体，不引入 Redis、Celery、Kafka、Kubernetes 或微服务。需要变更核心技术栈时，必须先说明依据、影响和替代方案并取得项目所有者确认。

## 5. 整体系统架构

系统由浏览器前端、API 服务、独立数据任务进程、PostgreSQL 和外部市场数据提供者组成。API 查询只读取本地数据库，不在请求链路同步采集外部行情。定时调度不嵌入可能多 Worker 运行的 API 进程。

详细组件图、调用链及部署边界见 [docs/architecture.md](docs/architecture.md)。

## 6. 前后端模块职责

后端固定分层：

```text
API Router -> Application Service -> Repository -> Database
Data Worker -> MarketDataProvider -> Validator -> Repository -> Database
Analysis Service -> Repository -> Indicator Calculator -> Database
```

- `api/`：HTTP 路由、请求校验、响应映射；不承载 SQL、采集或 Pandas 大计算。
- `core/`：配置、数据库会话、日志、安全和通用错误。
- `models/`：SQLAlchemy 持久化模型。
- `schemas/`：Pydantic 请求与响应模型。
- `repositories/`：查询、事务和幂等写入。
- `services/`：用例编排与业务边界。
- `collectors/`：数据源抽象、AKShare 适配、标准化和校验。
- `analysis/`：与 Web/数据库解耦的纯指标计算。
- `jobs/`：批次任务、重试、断点续传和调度入口。

前端按页面、可复用组件、API 客户端、状态管理、路由和类型拆分。前端不连接 PostgreSQL、不重复实现后端指标计算，也不保存服务端密钥。

## 7. 数据采集和更新架构

### 7.1 提供者接口

第一版定义可替换的 `MarketDataProvider`，实现 `AkShareProvider`。提供者返回内部统一的数据传输结构，不让 AKShare 字段和调用方式泄漏到 Service、Repository 或 API。

内部股票标识统一为 `600519.SH`、`000001.SZ` 形式。原始日线价格以不复权口径保存，价格单位为人民币元，成交量为股，成交额为人民币元。每条行情记录数据源、获取时间和复权口径。

### 7.2 采集链路

1. 调度器或本地 CLI 创建 `data_sync_jobs` 记录并获得防重执行资格。
2. Worker 根据交易日历和本地水位计算待采区间。
3. Provider 拉取数据并执行有限次数、带退避的失败重试。
4. Validator 统一代码、日期、字段、单位和空值，拒绝非法 OHLCV。
5. Repository 在事务中以 `(symbol, trade_date)` UPSERT。
6. 指标服务按受影响区间重新计算，记录计算版本。
7. 任务记录成功、部分成功或失败及可诊断错误；单只股票失败不回滚整个批次。

初始计划在交易日 17:30（Asia/Shanghai）运行，时间必须可配置，并在写入前确认数据源已包含当日数据。补采支持股票和日期区间，重复执行保持幂等。模拟或测试数据必须明确标记，绝不冒充真实行情。

## 8. 数据库设计与数据字典

### 8.1 通用约束

- 所有 Schema 变更必须通过 Alembic migration。
- 时间戳使用带时区类型并以 UTC 存储，界面按 Asia/Shanghai 展示。
- 股票代码使用规范化后的大写字符串；业务日期使用 PostgreSQL `date`。
- 金额和价格使用定点数，不使用二进制浮点数持久化。
- 外键、唯一约束、检查约束和常用查询索引必须在 migration 中明确声明。

### 8.2 `stocks`

| 字段 | 建议类型 | 约束/语义 |
| --- | --- | --- |
| `symbol` | varchar(16) | 主键，内部代码，如 `600519.SH` |
| `name` | varchar(128) | 非空，证券简称 |
| `exchange` | varchar(8) | 非空，首版为 `SH` 或 `SZ` |
| `list_date` | date | 可空，上市日期 |
| `status` | varchar(24) | 非空，上市/暂停上市/退市等标准状态 |

为 `name` 和 `(exchange, status)` 建立搜索索引。股票名称不是稳定标识。

### 8.3 `daily_prices`

| 字段 | 建议类型 | 约束/语义 |
| --- | --- | --- |
| `symbol` | varchar(16) | 联合主键、外键至 `stocks.symbol` |
| `trade_date` | date | 联合主键，真实交易日 |
| `open/high/low/close` | numeric(18,4) | 非负；满足 OHLC 合法关系 |
| `volume_shares` | bigint | 非负，单位：股 |
| `amount_cny` | numeric(24,2) | 非负，单位：人民币元 |
| `source` | varchar(32) | 非空，如 `akshare` |
| `adjustment` | varchar(16) | 非空，首版固定 `none` |
| `fetched_at` | timestamptz | 非空，数据获取时间 |

主键为 `(symbol, trade_date)`，并为 `trade_date` 建立批量更新查询索引。首版不混存不同复权口径。

### 8.4 `technical_indicators`

| 字段 | 建议类型 | 约束/语义 |
| --- | --- | --- |
| `symbol` | varchar(16) | 联合主键、外键 |
| `trade_date` | date | 联合主键 |
| `calculation_version` | varchar(32) | 联合主键，算法版本 |
| `ma5/ma20/ma60` | numeric(18,4) | 历史不足时为空 |
| `computed_at` | timestamptz | 非空，计算时间 |

使用当日及此前真实交易日收盘价滚动计算，不使用未来数据。对 `(symbol, trade_date)` 建立读取索引。

### 8.5 `data_sync_jobs`

| 字段 | 建议类型 | 约束/语义 |
| --- | --- | --- |
| `id` | uuid | 主键 |
| `source` | varchar(32) | 非空 |
| `job_type` | varchar(32) | `full` / `incremental` / `backfill` |
| `target_symbol` | varchar(16) | 可空；空表示全部股票；规范代码，无外键以允许首次同步 |
| `target_start_date/target_end_date` | date | 同时为空表示未限定日期；否则均必填且开始不晚于结束（闭区间） |
| `total_count` | integer | 非负，计划处理的股票工作项总数，默认 0 |
| `success_count/failure_count` | integer | 非负，已完成的成功/失败股票工作项数，默认 0；两者之和不大于总数 |
| `checkpoint_symbol/checkpoint_date` | varchar(16) / date | 可空，最后已持久化的恢复游标；遍历和失败重试逻辑在 M2 实现 |
| `started_at/finished_at` | timestamptz | 开始必填；运行中结束时间可空 |
| `status` | varchar(24) | pending/running/succeeded/partial/failed |
| `error_message` | text | 可空；脱敏的摘要，不保存密钥 |

`started_at` 表示本次尝试的登记/启动时间（pending 也必须提供）。pending/running 的 `finished_at` 必须为空；succeeded/partial/failed 必须有结束时间且不早于开始时间。状态计数之间更细的完成语义由 M2 服务层验证。

索引包括 `(status, started_at)`、`(source, started_at)`，以及仅覆盖 pending/running 的同范围唯一索引：`(source, job_type, target_symbol, target_start_date, target_end_date)`。该索引使用 PostgreSQL 15+ 的 `NULLS NOT DISTINCT`，项目验证基线为 PostgreSQL 16。它阻止完全相同范围的活动任务，不阻止不同范围的重叠任务；调度锁、过期 running 任务恢复和重试仍属于后续任务。

未来财务数据必须区分报告期、公告日、获取日与数据版本，以避免未来信息泄漏。

## 9. API 设计规则与草案

所有 API 使用 `/api/v1` 前缀，JSON 字段命名保持一致，使用 Pydantic 模型、标准 HTTP 状态码和统一错误结构。日期使用 ISO 8601；列表接口必须分页或设置明确上限；响应携带数据来源、更新时间和价格口径。

首版草案：

| 方法与路径 | 用途 | 关键参数/约束 |
| --- | --- | --- |
| `GET /api/v1/health` | API 进程存活 | 仅状态与版本，不声明依赖健康、不泄漏配置或凭据 |
| `GET /api/v1/stocks` | 代码/名称搜索 | `query`、`page`、`page_size` |
| `GET /api/v1/stocks/{symbol}` | 股票详情 | 规范代码校验 |
| `GET /api/v1/stocks/{symbol}/prices` | 日线行情 | `start_date`、`end_date`、`limit` |
| `GET /api/v1/stocks/{symbol}/indicators` | 均线指标 | 日期范围、计算版本 |
| `GET /api/v1/system/data-status` | 最近同步及错误摘要 | 限制返回记录数 |

M1-06 已建立统一错误响应，包含 `code`、`message`、`request_id` 和可选 `details`，校验错误不回显输入值、内部消息或堆栈；请求关联 ID 由服务端生成。正常查询只访问本地数据库。批量采集优先提供本地 CLI；若以后增加管理 API，必须先实现身份认证、授权、审计和防滥用，不能匿名暴露公网。

## 10. 股票指标计算规范

- 按股票分组、按 `trade_date` 升序计算。
- MA(N) 为当日及之前连续 N 个真实交易日收盘价的算术平均值。
- 窗口不足 N 条时返回空值，不以更短窗口替代。
- 输入必须有唯一日期、有效收盘价并通过行情合法性校验。
- 输出保留足以复核的精度，展示层格式化不改变持久化结果。
- 计算必须确定、无未来函数，并记录 `calculation_version`。
- 使用固定样例测试正常窗口、窗口边界、缺失历史、乱序输入和非法输入。

## 11. 风险分析原则

风险分析不在 v0.1.0 实现。后续实现时遵循：明确数据区间和假设；区分历史统计与未来预测；避免幸存者偏差和未来信息泄漏；展示可复核方法及不确定性；不输出保证收益或确定性买卖结论；组合指标必须说明频率、基准、无风险利率、缺失值和公司行动处理口径。

## 12. 数据源可靠性及授权风险

AKShare 是面向开源量化与学术研究的数据接口聚合工具，并非 StockInsight 的数据所有者。其上游接口、字段、可用性和频率限制可能无预告变化；不同接口的授权和商业使用条件也可能不同。因此：

- v0.1.0 将 AKShare 视为可替换的数据适配器，而非稳定 SLA 来源。
- 在公开展示或商业使用前，项目所有者必须逐项确认上游数据来源的许可、转载、缓存和展示条件。
- 保存来源、获取时间、复权口径和校验结果，监控字段漂移、空结果和异常值。
- 测试默认使用固定样例或模拟 Provider，不依赖实时 AKShare。
- 数据源失败必须可见、可重试和可诊断，不静默吞错，不用虚构数据填补。

## 13. 安全性和隐私要求

- 密码、Token、私钥和真实 `.env` 不进入 Git；日志和错误响应必须脱敏。
- 前端不含服务端密钥且不直接访问数据库。
- 生产数据库不向公网开放 5432；应用使用最小权限数据库账户。
- 配置区分开发、测试、生产；生产仅通过 HTTPS 暴露必要端口。
- 管理操作需要认证、授权、审计、速率限制和 CSRF/来源策略评估。
- 依赖版本锁定并进行已知漏洞检查；备份应加密并验证恢复流程。
- 不收集 v0.1.0 功能不需要的个人信息。

## 14. 开发里程碑及验收条件

| 里程碑 | 内容 | 核心验收条件 |
| --- | --- | --- |
| M0 | 项目初始化与长期文档 | 文档、目录、架构图、Git 和安全检查完成 |
| M1 | 前后端与数据库基础工程 | 服务可启动、初始 migration、健康检查与基础测试通过 |
| M2 | 股票信息与行情采集 | Provider 可替换、校验/UPSERT/失败恢复测试通过 |
| M3 | 行情 API 与 K 线 | 核心查询链路及 Loading/Empty/Error 状态可验证 |
| M4 | 均线与自动更新 | MA 测试、独立调度、幂等增量和任务状态通过 |
| M5 | v0.1.0 验收 | 测试、文档、Compose 新环境验证和安全复核通过 |
| M6 | Linux 公网部署 | 仅用户批准后；HTTPS、访问控制、备份恢复验证完成 |
| M7-M10 | 财务、自选/组合、风险、回测/报告 | 每阶段另行评审范围后实施 |

逐项任务和可验证完成标准见 [TASKS.md](TASKS.md)。只有实现和测试均通过的任务才标记 DONE。

## 15. GitHub 同步方案

- 本地仓库使用 `main` 作为稳定分支，功能开发使用 `feature/*`。
- 提交遵循 Conventional Commits；阶段验收通过后形成独立提交。
- 已使用项目所有者提供的地址配置私有仓库 `git@github.com:crazychen0530/StockInsight.git`，并在明确授权后完成 `main` 首次推送。
- 不创建公开仓库；后续 push 仍需用户授权，禁止强制推送和未经确认的远程破坏性操作。
- 每个可验收功能提交，每个 Milestone 请求推送；v0.1.0 验收后再准备标签和 Release。
- 推送前检查 `git diff --cached`、敏感信息、大文件和生成物。

## 16. 云服务器购买与部署规划

开发初期只在本地运行。只有 M0-M5 完成、核心测试通过、采集与调度稳定、Docker Compose 在全新 Linux 环境验证、访问控制与备份恢复完成、用户确需公网访问且数据授权得到确认后，才进入 M6 并建议购买 VPS。

届时需基于数据量和负载报告 CPU、内存、磁盘、月成本、区域、域名、HTTPS、备份、防火墙和生产 Compose 步骤。生产形态为 Linux VPS 上的反向代理、前后端服务、独立调度进程和仅内网可达的 PostgreSQL。未经用户明确同意不购买收费资源、不部署公网。

2026-10-12 用户在M6-01评估后授权执行整个M6；随后确认暂无服务器/域名/异地目标。已按ADR-022实现独立生产Compose、Caddy静态前端/HTTPS/逐人邀请认证、只读API、最小权限数据库账户、独立调度、加密SSH备份与监控，保持模块化单体和既有Schema。M6-02/03本地验证完成，M6-04公网待资源；详见[运行手册](docs/M6_PRODUCTION_RUNBOOK.md)、[验收](docs/M6_ACCEPTANCE.md)。2核4GiB/80GiB仍为待目标实测候选，未采购；100股容量样本仅在隔离演练库运行。

## 17. 技术风险及未解决问题

2026-10-12后续部署探索：用户暂不购买VPS，仅授权现有Ubuntu/WSL2+Cloudflare Tunnel环境检查和独立静态Quick Tunnel测试。该测试不改变StockInsight现有部署/架构，不公开业务服务；正式固定域名/TLS/Access/代理信任链/持续运行方案待另行确认，M6-04未完成。见[本轮可行性报告](docs/M6_TUNNEL_FEASIBILITY_20261012.md)、ADR-023。

| 风险/问题 | 当前处理 |
| --- | --- |
| AKShare 上游变更、限流或授权不明确 | Provider 隔离、契约测试、来源追踪；公开使用前人工确认授权 |
| 交易日历来源和盘后数据就绪时间 | M2 前评估并以可配置校验替代固定假设 |
| 股票状态、退市和代码市场映射边界 | M2 定义标准化规则和固定测试矩阵 |
| 金额/成交量字段单位因接口而异 | 映射层显式换算并做量级/字段契约测试 |
| 批次部分失败和重复调度 | 任务状态、唯一约束、UPSERT、断点与防重锁 |
| 复权与公司行动 | 首版只存不复权；其他口径不得混入同一主键语义 |
| Node 与 Docker 本地前置条件 | 当前开发机已用 NVM 隔离 Node 22.23.1，并验证 Docker 29.1.3、Compose 2.40.3 与 daemon；新开发机仍须执行环境检查 |
| 同步任务恢复和重叠范围并发 | M1-04 已定义范围/计数/断点及同范围防重；M2/M4 验证重试、过期任务恢复与调度锁 |

## 18. 后续扩展方向

按 M7-M10 顺序，在独立需求和架构评审后考虑财报估值、自选股与模拟组合、风险分析、策略回测和个性化报告。可能的数据源扩展通过 `MarketDataProvider` 接入 Tushare 等实现。任何 AI 功能必须有可解释的实验、离线评估和明确免责声明，不能越过交易边界。

## 19. 架构变更流程

本文件是长期基线，不得为实现局部需求而静默缩减或改写。确需变更时，先在任务中写明问题、备选方案、兼容性、迁移和回滚影响，取得项目所有者确认后，再同步更新本文件、架构文档、任务与变更日志。


## 限时业务公网试用补记（2026-10-12）

用户明确“授权业务公网试用”，ADR-024接受仅此范围；现有主机一小时Quick Tunnel，严格校验源站HTTPS，沿用原Caddy邀请认证/只读入口。独立启动脚本deploy/acceptance/business_tunnel.py、严格TLS浏览器frontend/scripts/browser-tunnel-trial.mjs、报告docs/M6_BUSINESS_TRIAL_20261012.md。不修改原生产配置或既有容器/数据库，不注册账号/购买/安装系统软件，不commit/merge/push。原M6失败项保持。具体结果及当前URL以后续最终补记和证据state.json为准；初始三个窗口关闭且失败证据保留，第四窗口有限重试后继续门禁。


## 当前交付评审与8小时匿名启动（2026-10-12，替代前轮下一步）

用户要求检查未修复问题，若没有则合并main并推送；追加明确要求公网8小时且无需登录。当前仍有100股99/100未就绪、混合维护51失败、真实异地备份/长期运行未验收，因此不声称无问题，不根据附条件指令自动合并/推送。新增docs/V0_1_DELIVERY_REVIEW.md具体列出限制；docs/LOCAL_SERVER.md和根目录stockinsight.sh提供当前现有WSL主机启动/public/status/public-stop，默认28800秒。匿名入口采用独立临时Caddy/公开CA，只连接ingress网络、不挂生产密钥，源站TLS严格验证、写方法403、隐藏/调试/未知API404，原localhost18443认证保留。

匿名公网启动经自动审批被拒绝，理由是需具体确认将业务行情/任务数据发送至运行时生成的公共目的地；没有绕过。仅执行--local-only：19项查询/禁写/路由/严格源站CA检查通过并清理本轮容器，无匿名公网URL。初始本地镜像能力与tmpfs CA复制适配失败已修正，保留NET_BIND_SERVICE及读取公开CA、不安装信任，精确owner标签清理，失败资源已清理。cloudflared复制到data/tools固定官方digest，不依赖/tmp，不系统安装。

本轮完整回归399后端/39前端/18运维均通过，Node22类型/构建通过（604KB详情chunk提示保留），新脚本Ruff/bash语法通过。全新6个隔离测试库保留，原业务库不变。实际远程main通过ls-remote核验为2cf6ff7a3024a4f90fd52f88d047423121f4b8c2；本地当前feature/m6-production-deployment HEAD4496600，未提交/合并/push，本轮工作区继续保留。不购买资源。前一带认证窗口已到期，state process_stopped=true，最终失效核验补记为准。

下一步等待两个明确决定：（1）是否接受docs/V0_1_DELIVERY_REVIEW.md列出的已知限制，以功能首版合并main并push origin；（2）是否允许具体行情目录、日线K线、均线、任务/来源状态通过随机trycloudflare.com地址匿名公开8小时。拿到决定后先核对本轮最新文件/审批范围，不自动把M6-04/旧失败项标DONE。未得到匿名批准时可继续本地start及local-only，不自动执行public。

## 2026-10-12 剩余问题处理进度

用户明确暂不合并并允许具体行情/任务数据匿名公开8小时，手机反馈正常。有限停牌登记器修复采集/监控的单股日期判断，无Schema、价格口径或指标算法变化；既有容器更新待针对性授权。新临时代理热加载复验独立记录；原M6-04、51失败、真实异地与长期恢复验收不改判。详见[修复记录](docs/M6_REMEDIATION_20261012.md)。

停牌修复解释后获得针对性授权，已仅更新scheduler/monitor并补采158根真实历史，现覆盖100股；其他11个原容器/原配置不变。新维护复验仍有连接失败，长期运维验收与Git暂停合并状态不变。

## 2026-10-12 首版交付决定

用户接受当前已知限制，明确授权当前功能首版本地合并main并推送origin/main，暂缓其他问题至实际使用有影响时再处理。M6-04及原失败记录不改判，不开启后续里程碑。当前WSL启用systemd、Docker服务enabled/active，日常只需根目录public命令；持续运行仍受主机电源/网络影响。

## 2026-10-19 已批准首版后第一轮扩展

用户授权按扩展评估第一阶段实施股票数据体检、确定性均线观察、详情分层及搜索/首页行情覆盖。沿用既有技术栈、分层、Schema与不复权口径，详见[第一轮设计与实现](docs/ANALYSIS_ROUND_ONE.md)、ADR-030。财报、复权研究序列、风险统计、AI、自选/账户及其他后续阶段不随本次授权提前实施。


## 已批准第二轮分析扩展（2026-10-19）

项目所有者已明确确认[第二轮方案](docs/ANALYSIS_ROUND_TWO_PROPOSAL.md)，按ADR-031新增独立不可变前复权收盘价快照和历史区间统计。维持现有不复权行情与MA、模块化单体和独立CLI采集边界；API仅查询本地数据库，前端不计算指标。实施不等于真实前复权数据验收完成；东方财富历史接口未恢复时，研究页面显示无快照，不产生统计。状态详见TASKS与SESSION_HANDOFF。
