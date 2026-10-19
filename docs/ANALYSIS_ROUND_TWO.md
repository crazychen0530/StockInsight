# 第二轮：不可变前复权收盘价研究

日期：2026-10-19。依据[已批准方案](ANALYSIS_ROUND_TWO_PROPOSAL.md)及ADR-031。

## 数据和接口

原daily_prices仍是不复权OHLCV，MA口径不变。研究存显式选定来源（东方财富或腾讯）的前复权收盘价（CNY），不承诺包含OHLC、公司行动账本或投资总回报。每个snapshot记录symbol、source/interface、adjustment=qfq、UTC fetched_at、上市日至目标日请求范围、point_count、SHA256与UUID版本；价格按snapshot_id/date隔离。

`GET /api/v1/stocks/{symbol}/research?start_date=2026-01-01&end_date=2026-10-16&version=<可选UUID>`。省略version选择最新获取版本；返回版本与内容哈希、日期、公式、算法、比例单位、数据原因及有限停牌证据。查询不采集、不写库。版本不存在时no_data。查询日历仅有2026年时，跨覆盖范围查询为pending；未来日期裁剪至最近已收盘目标日，响应给出实际首末样本日。

同一事务先读单一快照，再验证日历、上市日期、有限停牌、未解释缺口、冲突日期与存储完整性。no_data/pending时statistics=null。不使用原始日线填补前复权缺口。少于3个价格点时波动率null。历史前复权非正价格不能用于对数统计，整批拒收，不截去旧数据假称完整历史。完整历史在已核验日历之外的逐日完整性不宣称已验证。

## 计算

算法qfq-close-statistics-v1，Decimal固定精度50、ROUND_HALF_UP，输出8位小数的JSON字符串。值为比例，0.01表示1%。

- 价格变化：last/first-1。
- 最大回撤：min(close_t / running_max -1)，峰值仅来自当时及此前；相同峰值/回撤取首次，未发生回撤时首日作为峰谷。
- 相邻观察日ln(close_t/close_previous)的样本标准差（ddof=1）乘sqrt(252)。252是显式年化假设。停牌跨期收益按相邻观察计算，不能当作停牌期间实际逐日波动。

前复权价格变化不等于包含现金再投资等因素的投资总回报。上游历史会回溯修订，旧版本保留，新版本独立计算。

## 受控CLI

在配置数据库身份、ANALYSIS_CALENDAR_PATH和ANALYSIS_HALTS_PATH的worker环境中：

```bash
python -m app.jobs.research_cli listing --covered
python -m app.jobs.research_cli snapshot --source tencent --symbol 000166.SZ
```

listing --covered仅处理有不复权行情的最多100只股票，不扩至整个5223目录。每只股票独立事务，失败输出脱敏JSON、返回非零，保留其他股票成功成果。上市日期明确使用东方财富F10 CompanySurvey/PageAjax的fxxg.LISTING_DATE字段（本次首批98只来源为数据中心RPTA_APP_IPOAPPLY，另2只由F10补齐；逐股保存真实来源），验证唯一证券身份和非未来日期；不更新公司名称或推断上市状态。原目录同步保留已知上市日期及对应来源。

快照采集请求上市日起的完整历史，并要求首条日期为上市日、最近日符合有限停牌和已核验日历，拒绝已知日历内缺口。全部收盘价为正、有限数值、唯一递增日期和最多8位小数。相同symbol/内容哈希幂等；上游变更追加版本。存储禁止更新/删除，完整点数约束在提交时检查，价格只能与新快照同事务插入。

## 发布和回滚

0002迁移新增两表和两列，升级前使用现有加密备份并恢复到独立空库验证。应用采用先API后前端；回滚先旧前端后旧API，保留新增表与资料。隔离19443配对验收脚本为scripts/rehearse_research_release.py。真实数据与18443结果另见本轮发布报告；测试fixture不得作为真实快照写生产。

## 2026-10-19 来源恢复补记

按用户本轮授权及ADR-032，日线共享策略已显式改为tencent/revision2；研究CLI的--source独立指定来源，默认eastmoney，不会静默跟随策略或回退。腾讯使用AKShare stock_zh_a_hist_tx、市场前缀证券代码、qfq和完整上市历史，整次SDK调用限时180秒（含多年份请求）。来源和接口进入内容哈希，并写入原不可变表，无新migration。上市资料仍为东方财富F10，不能将--source tencent理解为腾讯上市资料。

两个真实快照已入库并验收，五只原样本非正完整历史均被拒收；公司行动后真实版本变化需等自然事件，固定样例的版本隔离不冒充真实公司行动验证。详细数量、统计、边界及镜像见[恢复报告](SOURCE_RECOVERY_20261019.md)。
