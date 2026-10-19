# StockInsight 系统架构

> 状态：Milestone 0 设计草案
>
> 基线：[PROJECT_PLAN.md](../PROJECT_PLAN.md)
>
> 本文描述 v0.1.0 边界，不代表组件已经实现。

## 1. 系统上下文与组件

```mermaid
flowchart LR
    User[个人研究用户] -->|HTTPS / 浏览器| Proxy[Nginx 或 Caddy<br/>M6]
    Proxy --> Web[Vue 3 Web]
    Web -->|/api/v1 查询| API[FastAPI API 服务]
    API --> Service[Application Services]
    Service --> Repo[Repositories]
    Repo --> DB[(PostgreSQL)]

    Operator[受控本地运维] -->|CLI 补采| Worker[Data Worker]
    Scheduler[独立调度进程<br/>17:30 Asia/Shanghai 可配置] --> Worker
    Worker --> Provider[MarketDataProvider]
    Provider --> AK[AkShareProvider]
    AK -->|外部网络| Upstream[AKShare 及其上游数据源]
    Worker --> Validator[Validator / Normalizer]
    Validator --> Repo
    Worker --> Analysis[Analysis Service]
    Analysis --> Calculator[Indicator Calculator]
    Analysis --> Repo

    subgraph v010[StockInsight v0.1.0 模块化单体]
        Web
        API
        Service
        Repo
        Worker
        Provider
        AK
        Validator
        Analysis
        Calculator
        Scheduler
    end
```

浏览器只能访问 Web 和 API。API 的正常查询只读本地数据库，不触发外部数据采集。生产阶段数据库仅在私有网络内可达。虚线式未来部署含义由文字标注，不应把 M6 组件视为当前已完成。

## 2. 后端依赖方向

```mermaid
flowchart TD
    Router[API Router<br/>HTTP 与参数校验] --> AppService[Application Service<br/>用例编排]
    AppService --> Repository[Repository<br/>查询与持久化]
    Repository --> Database[(PostgreSQL)]

    Job[Data Worker / Job] --> Provider[MarketDataProvider]
    Provider --> Validation[Validator / Normalizer]
    Validation --> Repository

    IndicatorService[Analysis Service] --> Repository
    IndicatorService --> PureCalc[Pure Indicator Calculator]
    IndicatorService --> Repository
```

依赖必须朝内聚业务边界流动。Router 不直接引用 SQLAlchemy 查询、AKShare 或 Pandas 分析；计算器不依赖 FastAPI、数据库会话或网络。

## 3. 行情采集时序

```mermaid
sequenceDiagram
    participant Trigger as Scheduler / Local CLI
    participant Job as Data Worker
    participant DB as PostgreSQL
    participant Provider as MarketDataProvider
    participant Validator as Validator
    participant Calc as Indicator Calculator

    Trigger->>Job: 请求增量或指定区间补采
    Job->>DB: 创建任务并检查防重条件
    Job->>Provider: 拉取股票/日期区间
    Provider-->>Job: Provider DTO 或明确错误
    Job->>Validator: 代码、日期、OHLCV、单位、口径校验
    alt 数据有效
        Validator-->>Job: 标准化记录
        Job->>DB: 按 (symbol, trade_date) UPSERT
        Job->>Calc: 计算受影响范围 MA5/20/60
        Calc-->>Job: 带 calculation_version 的指标
        Job->>DB: 幂等写入指标并更新任务状态
    else 单只股票失败
        Validator-->>Job: 可诊断错误
        Job->>DB: 记录脱敏错误和 partial/failed 状态
        Job->>Job: 继续其他股票并保留重试/断点
    end
```

### 3.1 调度和恢复规则

- 默认交易日 17:30（Asia/Shanghai）触发，但配置可覆盖。
- 执行前使用交易日历，并确认 Provider 当日数据已就绪。
- 任务维度的唯一/锁定策略在 M1-M2 明确，必须阻止相同范围并发重复执行。
- 网络错误采用有限次数、指数退避并带抖动的重试；结构错误和永久校验错误不盲目重试。
- 每只股票独立记录结果，批次允许 `partial`；断点按未成功股票或日期范围继续。
- UPSERT 保证重复执行不产生重复记录，但不能掩盖来源字段或口径冲突。

## 4. 数据标准化契约

内部 Provider DTO 至少包含：规范股票代码、交易日期、开高低收、成交量（股）、成交额（人民币元）、来源、获取时间、复权口径。首版复权口径固定为 `none`。

M2-01 已实现 Provider Protocol、不可变记录与批次契约；来源、接口、UTC 获取时间、复权及单位由批次统一携带，后续写库时须附加到每条日线。外部 DataFrame/字段留在 AKShare 适配层，SDK 使用私有单次子进程限制总超时；不改变上述 Worker/Validator/Repository 分层。Provider 本身只完成离线契约验收，不等于业务校验与存储成功；详见 [Provider 专题](MARKET_DATA_PROVIDER.md)。

M2-02 已实现[独立 Validator](MARKET_DATA_VALIDATOR.md)：复用 DTO，以纯函数校验代码、日期、OHLCV、单位/口径与存储范围，拒绝重复和非法行，通过后返回排序的新批次。交易日历显式注入；未提供时不能声明完整交易日验收。无网络/Web/ORM/SDK 依赖，不新增数据库结构；实际任务编排、持久化和缺日/部分失败处理仍待后续任务。

M2-03 已实现[基础信息同步与本地搜索](STOCK_PERSISTENCE.md)：StockService 在事务前完成 Provider/Validator，再通过 StockRepository 幂等 UPSERT；查询只读本地库，同快照统计/分页，返回内部 DTO。unknown/None 不覆盖已知信息，缺席不删除；整批基础信息失败回滚。不新增 Schema/API/CLI，来源与获取时间在同步收据返回；现有 stocks 表不具备逐行来源/版本审计列。

M2-04 已实现[日线区间补采持久化](DAILY_PRICE_PERSISTENCE.md)：DailyPriceService 在单股完整 Provider/Validator 后开启独立事务，检查基础信息并通过 DailyPriceRepository 复合主键 UPSERT，500 行分块仍保持整股原子性。已知单股失败继续后续股票，成功收据在提交后返回；相同业务值不重写，来源/时间/口径逐行保存，单位复用现有列。共享参数/显式日历采集前检查，空响应不代表数据完整；CLI、任务记录、自动重试/断点仍待 M2-05，无 API、Schema 或部署变化。

Validator 至少检查：

- 股票代码能无歧义映射至 SH/SZ，格式转换后仍与请求标的一致。
- 日期可解析、是预期交易日、在请求区间内且不是未来日期。
- OHLC 非负，`high >= max(open, close, low)` 且 `low <= min(open, close, high)`。
- 成交量和成交额非负；字段单位的换算在适配器中显式完成。
- `(symbol, trade_date)` 在同一批次唯一；空结果与字段缺失作为显式结果处理。
- 来源、获取时间和口径非空；fixture/mock 带测试标记，不能进入真实生产数据集。

## 5. 数据库初稿

```mermaid
erDiagram
    STOCKS ||--o{ DAILY_PRICES : has
    STOCKS ||--o{ TECHNICAL_INDICATORS : has

    STOCKS {
        varchar symbol PK
        varchar name
        varchar exchange
        date list_date
        varchar status
    }
    DAILY_PRICES {
        varchar symbol PK, FK
        date trade_date PK
        numeric open
        numeric high
        numeric low
        numeric close
        bigint volume_shares
        numeric amount_cny
        varchar source
        varchar adjustment
        timestamptz fetched_at
    }
    TECHNICAL_INDICATORS {
        varchar symbol PK, FK
        date trade_date PK
        varchar calculation_version PK
        numeric ma5
        numeric ma20
        numeric ma60
        timestamptz computed_at
    }
    DATA_SYNC_JOBS {
        uuid id PK
        varchar source
        varchar job_type
        varchar target_symbol
        date target_start_date
        date target_end_date
        integer total_count
        integer success_count
        integer failure_count
        varchar checkpoint_symbol
        date checkpoint_date
        timestamptz started_at
        timestamptz finished_at
        varchar status
        text error_message
    }
```

精度、索引和检查约束见 `PROJECT_PLAN.md` 第 8 节。M1-04 已实现四张表和 `0001_initial_schema` migration；同步任务范围、股票工作项计数和恢复游标已定稿。同范围活动任务通过 PostgreSQL 部分唯一索引防重；实际采集、断点恢复及重叠范围调度锁在后续任务实现。

## 6. API 草案

| 方法 | 路径 | 主要响应 |
| --- | --- | --- |
| GET | `/api/v1/health` | API 进程存活状态与版本，不声明依赖健康 |
| GET | `/api/v1/stocks` | 分页股票摘要、查询条件和数据更新时间 |
| GET | `/api/v1/stocks/{symbol}` | 股票基础信息 |
| GET | `/api/v1/stocks/{symbol}/prices` | 有上限的日期区间 OHLCV、来源和口径 |
| GET | `/api/v1/stocks/{symbol}/indicators` | MA5/20/60、计算版本和计算时间 |
| GET | `/api/v1/system/data-status` | 最近任务、数据水位和脱敏错误摘要 |

示例统一错误结构（M1-06 已形成正式 Pydantic 模型；示例业务错误码仅作后续规划，当前提供健康与股票查询接口）：

```json
{
  "code": "invalid_symbol",
  "message": "股票代码格式无效",
  "request_id": "generated-request-id",
  "details": null
}
```

验证规则包括规范股票代码、`start_date <= end_date`、最大日期跨度、分页边界和记录上限。404 表示本地无该股票，422 表示请求参数无效，503 仅用于必要依赖不可用；本地暂无某日数据不应触发即时爬取。

## 7. 前端页面和状态

- Dashboard：本地股票数、最新交易日、最近同步状态和明显免责声明。
- StockSearch：代码/名称搜索、分页、无结果和请求错误。
- StockDetail：基础信息、数据日期/来源/口径、K 线、成交量和均线。
- DataStatus：数据水位、任务运行状态、部分失败和脱敏错误摘要。

每个异步视图都要有 Loading、Empty、Error、Success 状态；取消过期请求并避免重复提交。ECharts 只负责展示，指标值来自后端。

## 8. 部署边界

M0-M5 只面向本地开发。M6 必须由用户明确启动。生产候选拓扑是 HTTPS 反向代理连接静态前端和 API，API/Worker/Scheduler 访问私有 PostgreSQL，外部只开放 80/443（80 可仅重定向）。PostgreSQL 5432 不暴露公网，密钥由部署环境注入，备份加密且执行恢复验证。

## 9. 可观测性和错误处理

2026-10-12 M6实现：独立production Compose，Caddy静态前端/HTTPS/统一逐人邀请认证→无reload API，独立scheduler→原Provider/Validator/Repository，私有PostgreSQL分离owner/api/worker/backup角色。生产来源配置由运维只读挂载，页面与HTTP均禁止管理写入；备份/监控为独立轻量运维进程，无Docker socket。无业务Schema/核心栈/指标口径变化。当前仅loopback演练，公网/异地仍待资源；见[M6运行手册](M6_PRODUCTION_RUNBOOK.md)。

M1-06 已实现环境配置、HTTP 请求关联 ID、统一错误和 JSON 脱敏日志；使用已有 Pydantic 和标准 logging，不引入新依赖或数据库结构。test 模式只接受独立测试 URL，不回退开发库；应用启动不连接或迁移数据库。HTTP 日志只保存路由模板、状态、耗时和服务端 ID，不保存原始路径/查询/头/体；未知异常仅保留类型及代码位置。下述任务日志与业务分类随 M2/M4 实现。

- 使用结构化日志和每请求/每任务关联 ID；记录阶段、股票、日期范围、来源、耗时和结果计数。
- 禁止记录密码、Token、完整连接串、证书或不必要的原始响应。
- 区分网络/限流、数据契约、业务校验、数据库和编程错误。
- API 返回稳定错误码；后台任务保留可诊断摘要和完整的受控日志，不静默吞错。
- “任务已启动”“Provider 有响应”“数据库已写入”“前端已展示”是不同证据层，验收不能相互替代。

## 10. 架构决策边界

首版坚持模块化单体、PostgreSQL 和独立轻量调度进程。Redis、Celery、Kafka、Kubernetes、微服务和 AI 预测均没有当前需求依据。引入它们或改变数据源/复权/主键语义，必须先通过 `PROJECT_PLAN.md` 定义的架构变更流程。


## M2-05 当前实现补充

`app.jobs.cli -> CollectionRunner -> StockService/DailyPriceService -> Provider/Validator/Repository` 已实现本地采集。SyncJobRepository 用短事务更新现有 DataSyncJob，以专用 AUTOCOMMIT 会话锁串行化协作采集入口；网络和退避不占业务事务。每股独立任务、提交后 checkpoint、恢复按原范围重放，详见 [COLLECTION_CLI.md](COLLECTION_CLI.md)。基础信息仍整批原子写入；无新 Schema/依赖、HTTP 采集、前端或独立调度进程。上方未来架构图仍不代表 Scheduler/Analysis/公网部署已实现。

## M3-01 当前实现补充

[股票查询 API](STOCK_QUERY_API.md) 已实现列表/搜索、详情与显式区间日线。Router -> StockQueryService -> Repository -> PostgreSQL，列表复用 StockService.search；同步数据库操作通过同步路由线程池运行。每应用按需初始化只读 Engine/Session，关闭时释放；列表计数/条目、日线存在性/数据分别使用同一 REPEATABLE READ 快照。股票来源/获取时间因缺少持久列明确 null；日线逐行返回实际保存来源/UTC 时间，Decimal 以字符串编码。无 Provider、采集、指标计算或自动 migration；Schema、三服务部署与前端边界不变。

## M4 当前实现补充

M4 已落实纯 Decimal Analysis、既有 TechnicalIndicator 表、行情提交内指标重算、均线/状态只读 API、前端叠加及独立宿主机 scheduler 入口；上文 M2 阶段“尚无 Scheduler/Analysis”仅为当时历史状态。调用方向保持不变：DailyPriceService -> Repository 写行情 -> IndicatorService -> Repository 读取全历史 -> 纯 Calculator -> Repository 写指标，同一股票事务；查询不执行计算/采集。调度会话锁与采集会话锁职责分开，持久任务范围负责重启防重，显式日历和当日记录负责基本就绪检查。生产部署、真实日历授权/运维及上游稳定性仍待后续验收。详见 [MOVING_AVERAGES.md](MOVING_AVERAGES.md)、[SCHEDULER.md](SCHEDULER.md)、[OPERATIONS.md](OPERATIONS.md)。

## 第一轮分析扩展（2026-10-19）

`stocks/{symbol}/analysis Router -> StockAnalysisService -> Stock/DailyPrice/Indicator Repository -> PostgreSQL`。一次只读REPEATABLE READ事务提供图表、指标、体检和观察共同证据；Service调用纯`analysis/data_health.py`与既有均线计算器做校验和确定性观察，不写数据库。coverage Router经同一Service调用CoverageRepository作行情聚合。日历与有限停牌为显式只读输入。前端消费同一响应，不计算指标、不调用Provider。无Schema、核心栈或部署形态变化，规则见[第一轮说明](ANALYSIS_ROUND_ONE.md)。


## 第二轮分析扩展（2026-10-19，ADR-031已确认）

`research Router -> ResearchService -> ResearchRepository -> PostgreSQL`：只读REPEATABLE READ读取一个版本的全部收盘价，再以纯Decimal计算器验证/计算所选研究区间。复用显式交易日历与有限停牌登记；缺失上市日、日历覆盖、未解释缺日、异常日期或不合法价格时不输出统计。

`research_cli -> ResearchCaptureService -> ResearchProvider -> bounded SDK worker -> ResearchRepository`：上市日期仅更新stocks的list_date与专属来源/获取时间；前复权从上市日起请求完整历史，经校验后原子写入research_snapshots/research_closes。现有daily_prices和technical_indicators不参与这些写入。数据库触发器阻止快照/价格更新删除、提交后追加价格和部分发布；相同内容去重，上游历史修订新建版本。原始价格/MA接口保持原口径。

新表及stocks上市日期来源列均由0002迁移管理；生产应用回滚保留新增表和已采集资料。仅在隔离空库验证降级，不能以回滚应用为由删除生产快照。
