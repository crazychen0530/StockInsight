# 单股分析概览正式应用回执

日期：2026-10-20，Asia/Shanghai。用户明确要求“单独处理现有API/代理的正式应用”，本轮已完成。现有入口为`https://localhost:18443`，原邀请认证和TLS配置保持。此次授权不包含Git合并/推送、采集补数、Schema操作、其他服务重建或新增公网窗口。

## 实际应用与版本

从已验收的[配套发布准备](OVERVIEW_RELEASE_20261020.md)执行：核对当前旧镜像与候选，校验既有加密备份归档，记录数据库和服务边界；先定向更新API并验证旧前端兼容，再定向更新代理并进行完整浏览器验收。

两个更新均仅使用`compose.production.yaml`与`deploy/compose.analysis.yaml`、项目`stockinsight-m6`及`up -d --no-deps --no-build --pull never`。未重建整栈、安装依赖或拉取镜像。

| 服务 | 现行镜像 | 容器ID前缀 | 本地启动时间 |
| --- | --- | --- | --- |
| API | `sha256:2445a66911461876f374185ade4ce580ef359149c2ba1cc3eff49779920e866e` | `1c1fe43c7fab` | 10-20 10:03:57 |
| proxy | `sha256:af1eafeaa34ea68e7767c706598f525be8238da363d8cf597ff5cb7679374a5d` | `7e91da490e88` | 10-20 10:04:10 |

API业务源码为433fd19，候选发布准备提交dc2529e。私有`.env.production`已在验收后原子更新APP_IMAGE/PROXY_IMAGE为上述不可变ID，其他原始内容和文件权限保持；私有原文件备份位于忽略证据目录，未纳入Git。以后重建API继续携带analysis只读配置overlay。

## 实际验证

- 发布前、只更新API后、配套完成后三个阶段共 **76项HTTP检查全部通过**：严格CA和主机名、邀请认证/匿名401、隐藏接口404、写方法403、股票/行情/指标/日期校验、健康/覆盖/摘要及研究默认和指定版本查询。
- 18443真实浏览器桌面及390px通过，脚本异常0，手机无横向溢出，触摸图表提示与日期卡一致，原来源设置保持只读，学习页正常；已查看最终手机摘要截图。
- 600519.SH在2026-07-01至10-19区间为73/73条、complete/verified，显示两条确定性观察及精确公式依据；原五股无研究快照提示保留，000166.SZ腾讯快照的统计、指定版本和手机展示正常。
- 新API对2026年初至当前区间，因更早均线输入超出可信日历而保守pending，观察暂停；默认近一年范围也仍有日历覆盖限制。较短可信区间正常产生摘要。没有为了发布而放宽健康判断或补造数据。
- API最终healthy。启动等待期间记录2次HTTP502及代理切换后1次URLError，随后恢复；这些不是正式门禁通过，不承诺切换零中断。本次未触发自动回滚，之前独立入口的五阶段逆序演练继续作为回滚依据，不能冒充在18443主动执行过回滚。
- `.venv/bin/python -m pytest deploy/tests -q`本轮 **50 passed**；未修改业务源码或构建产物，没有重跑前轮490项后端/56项前端、类型检查和构建。实际候选与18443浏览器/HTTP验证为本轮发布证据。

## 数据、服务与配置保护

发布前后六张表的行数及内容SHA-256完全一致：stocks5223、daily_prices18858、technical_indicators18858、data_sync_jobs798、research_snapshots2、research_closes9998；schema仍`0002_research_snapshots`，未执行migration或采集。实际数据库角色si_api，事务read_only=on，日线INSERT/UPDATE/DELETE/TRUNCATE权限false。

原其余6个容器的ID/镜像/StartedAt一致，包含生产DB/scheduler/monitor/backup和开发DB/scheduler。API与proxy的实际挂载源/目标/读写属性、环境哈希、进程配置、网络、端口、资源限制、只读文件系统、capabilities、安全及日志策略均与原服务一致；CA公开证书哈希保持。受保护的配置、凭据文件哈希不变。来源策略不变，不修改停牌登记，康佳10-19缺口仍待核验。

最新既有备份回执为2026-10-19 19:40:51（本地时间），归档`stockinsight-20261019T114050Z-a3eacbdf.dump.gpg`，781010字节；归档存在且SHA-256 `6714bae4e971b7be7881573df65d6eaafd73c75f866d89bd528aa0431f88507f`验证通过。remote_verified=false。本轮未新建备份或重复恢复，不把归档哈希校验当作恢复或异地保障；原M6遗留限制不改判。

## 回滚与证据

本次回滚点保持：旧API`sha256:decf313e8addde0f5f8625ec8173eed3fe3e5179c8720f460f07de00eebe0b00`、旧proxy`sha256:9d6dcc5937026b08cbe791b4922b7030e30d200d64dde878b3d9b81b991b7f98`，本机旧镜像保留。失败或后续回退时按准备报告命令**先proxy、后API**，仅更新这两个服务，并同步私有env的两个原镜像键，再验收TLS/认证/禁写和旧页面。保留0002、行情、研究快照和历史任务，不做数据库降级或来源策略回退。

最终证据`data/releases/overview-live-20261020-100351-70c93e/manifest.json`，同目录含执行脚本副本、逐项HTTP与启动探测、六表和服务/配置保护结果、browser.json、browser-research.json、browser.log及真实桌面/手机/摘要/研究截图。私有env备份、凭据、证书及运行证据全部保持Git忽略，未输出密码或提交私有文件。

工作分支仍feature/data-repair-round-two，原四份未提交文档和未跟踪扩展评估保留。本轮发布文档单独本地提交，最终SHA以git log为准；未合并main、fetch/push、创建标签或Release。无需购买服务器。下一步按实际使用反馈检查；GitHub同步仍需单独处理，不自动开启公网窗口。
