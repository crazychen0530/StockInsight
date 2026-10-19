# 第二轮实现与18443发布回执（2026-10-19）

## 结论

已按用户明确确认的ADR-031方案实现独立不可变前复权收盘价快照、服务端区间统计、只读API和研究页面，并配套发布至https://localhost:18443。上市资料100/100完成，停牌登记按官方原文补齐。东方财富历史K线仍未恢复可靠访问，五只真实前复权采集均失败，生产research_snapshots=0；不能将本次发布标为真实前复权统计验收完成。

## 数据修复

- stocks目录5223只；已有日线覆盖100只。首批东方财富RPTA_APP_IPOAPPLY成功98只，000166.SZ与000333.SZ改从东方财富F10 CompanySurvey/PageAjax的fxxg.LISTING_DATE补齐。SQL独立核对100只均有list_date/source/fetched_at；98/2逐股保存真实来源，不推断当前上市状态。股票symbol/name/exchange/status相对恢复库聚合MD5均为483c5277fa2ce6d5d42f41889c0e2373，未被补采覆盖。
- 000016.SZ官方登记：4月29日一天；8月24—27日、28日复牌；9月4日至10月17日为本次已核验有限区间。第三段不无限延长；10月17日终止上市决定公告仅说五个交易日内摘牌，没有确切日期，不能直接填实际摘牌日或解释10月19日缺口。
- 五只验收股票（000001.SZ、600519.SH、300750.SZ、600036.SH、000016.SZ）在2026-01-01至10-16分析区间均complete、无未解释缺口。查询至10-19则均incomplete，missing_dates=[2026-10-19]，不生成观察摘要。此为截至该时间的真实状态。
- daily_prices和technical_indicators各18760条。本轮网络修复前自动调度已有000061.SZ的10月19日一条东方财富行情，说明故障具有间歇性；不能把旧笔记18759当成本轮开始基线。
- 资料补采及发布前后，两张价格/指标表数量与SHA256保持一致。价格哈希096c461b0f910461ebfe690bc9d417a18a4df704ecced4bef017469a2035d288；指标哈希c5174c9618791a0598caa079f18d324d78d46fee62c76d6a03fdc01bd64d291e。

## 东方财富连接边界

宿主机、采集容器直连、现有127.0.0.1:7897代理均已重试。历史接口得到RemoteDisconnected/ProxyError；普通HTTPS和东方财富数据中心/F10可用。已比较HTTP客户端、TLS客户端特征、公开加密DNS返回的官方CDN节点，未找到可靠历史行情路径。没有关闭TLS验证、修改系统DNS、使用来源不明代理或以腾讯冒充东方财富。腾讯诊断能返回截至10月19日六条数据，但生产source-policy仍eastmoney/revision=1，未切换或自动回退。

真实快照CLI对五只验收股票均返回provider_unavailable，没有研究行写入。恢复网络后必须重跑真实快照，再验收哈希/版本、公司行动修订、完整性和统计；非正的上游前复权历史会按方案拒收，不能截掉历史冒充完整快照。

## 实现与验证

- 0002_research_snapshots迁移增加stocks两项上市日期来源列，以及research_snapshots/research_closes两表。数据库触发器阻止更新、删除、提交后追加价格及部分发布；新旧研究版本隔离，相同内容去重。
- API Router -> Service -> Repository；统计为独立纯Decimal计算；HTTP不采集、不写库。详情页研究面板展示查询区间、指定版本、比例单位、公式与证据，原始日线和MA保持原口径。无真实快照时显示尚未收录，不显示统计。
- `.venv/bin/python scripts/test_postgres.py`：最终475 passed，包含真实PostgreSQL升级、降级、再升级、metadata一致性、不可变/幂等/部分提交约束；每次使用新隔离库，保留测试库。一次早期沙箱单元测试停滞后中断，后续完整测试成功；早期契约断言失败已修正，不计作通过。
- `.venv/bin/ruff check backend scripts/rehearse_research_release.py`通过；`git diff --check`通过。
- Node22下`npm --prefix frontend test -- --run`：55 passed；`npm --prefix frontend run typecheck`、`VITE_READ_ONLY_DEPLOYMENT=true npm --prefix frontend run build-only`通过。构建仍有既有ECharts大chunk提示。
- `.venv/bin/python -m pytest deploy/tests -q`：45 passed。
- 独立19443验收：旧配对、新API旧前端、新配对、先退前端、再退API全部通过；真实数据库未变，旧容器未动。桌面/390px手机浏览器、证书链与主机名、只读策略、真实无快照提示通过。早期候选前端误用仓库作为构建上下文导致仍提供旧入口资源，浏览器验收拦截；改为frontend/dist上下文并开启只读构建后通过，错误候选未替换18443。
- 18443实际发布33项HTTP检查通过，真实桌面/390px浏览器通过，page_errors=0。仅API/代理被替换，其余既有容器id/image/started_at不变；API角色si_api、read_only=on、can_write=false。

## 备份、镜像与回滚

生产升级前新加密备份stockinsight-20261019T111105Z-99011625.dump.gpg，717575字节，SHA256 c725dcdc6def33d62957b215bc66d412152721ec9f3ea61ff44acbd374820fd7。已恢复至全新stockinsight_r2_20261019_restore，三表数量5223/18760/18760；这是本地恢复验证，remote_verified=false，不宣称异地备份。

当前API：`sha256:decf313e8addde0f5f8625ec8173eed3fe3e5179c8720f460f07de00eebe0b00`。
当前代理：`sha256:9bf6194310bf54ea9c1b3ea2ca8d0e060b6ef866de5841952afb42cdb7928b31`。
原API：`sha256:753f7289c05014acba863e50860ba06c6a9235a7ccc4edc7bf7a60d26759302d`。
原代理：`sha256:df50f2668a3f054bcf8cdd35492174316404fae927ba3563199c159ee07a4dae`。

`.env.production`仅更新APP_IMAGE/PROXY_IMAGE。回滚先用原代理镜像定向up --no-deps proxy，再用原API镜像定向up --no-deps api；配合compose.production.yaml及deploy/compose.analysis.yaml。保留0002表及已补资料，不在生产降级删除研究数据。旧镜像和备份保留。

忽略目录证据：data/repair-20261019（诊断、资料/研究CLI、测试日志）；data/releases/research-rehearsal-20261019-191955（配对/回滚/浏览器）；data/releases/research-live-20261019-192124（33项HTTP、真实健康状态、只读DB哈希、浏览器）。私密配置、证书、备份和诊断生成物不入Git。

## 官方停复牌依据

- [4月29日一天停牌](https://static.cninfo.com.cn/finalpage/2026-04-29/1225231978.PDF)，本地PDF SHA256 666689e0a11d942153cdbfbad515ea6d91d31fe01c1f88c9bfb751f235637df1。
- [8月28日复牌、确认此前停牌区间](https://static.cninfo.com.cn/finalpage/2026-08-28/1225522074.PDF)，SHA256 620f215eac79fa104cebffcb425edbbf8c35ae4ebff9f724f444ceb598826e4b。
- [10月17日停牌进展](https://static.cninfo.com.cn/finalpage/2026-10-17/1225608144.PDF)，SHA256 ee3c4e1b676a59bd863a382141abd5c257f97fe4efebbb520acef14783aeb5ec。
- [收到终止上市决定](https://static.cninfo.com.cn/finalpage/2026-10-17/1225608143.PDF)。以上均核对官方原文；不依据无行情猜测停牌。
