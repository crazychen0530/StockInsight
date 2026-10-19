# 东方财富排查、腾讯补采与真实研究验收（2026-10-19）

## 结论与边界

本轮用户授权“查找并修复东方财富问题，实在无法恢复则用腾讯”。东方财富行情服务仍在HTTP响应前断连，未证实其具体封禁/链路根因；按授权显式改用腾讯，日线策略tencent/revision2。原100只范围新增98条真实10-19日线和对应MA；99只当日有行情，康佳仍缺失。两个额外样本的完整真实快照、哈希/幂等与区间统计通过；原五只全历史非正价格均被拒收，不能称原五只或第二轮全部真实验收完成。

## 东方财富问题定位

- 对照本机已安装AKShare 1.19.1及[官方东方财富实现](https://github.com/akfamily/akshare/blob/main/akshare/stock_feature/stock_hist_em.py)，使用公开行情端点、证券代码/市场参数、daily、qfq/不复权口径；正常JSON解析、字段映射和数据库处理之前已经失败。
- 宿主直连、继承环境代理、既有127.0.0.1:7897代理；主域及官方SDK中出现的33/63子域，有限复测均RemoteDisconnected或其外层ProxyError。真实scheduler容器直连也失败。容器内127.0.0.1并非宿主代理，连接被拒绝单独记载，不能作为宿主代理有效性证据。
- 同环境普通HTTPS、东方财富F10及腾讯历史接口可返回HTTP200。问题范围为当前出口到东方财富行情服务的连接路径；没有证据能进一步区分上游反爬/出口IP限制、中间设备或其他策略，也不能认定仅为Docker或SDK版本故障。
- 未修改DNS/系统代理、未使用不明出口、未关闭TLS校验。没有把重试次数或一次成功当成恢复；没有以腾讯数据冒充东方财富。
- 腾讯适配依据[官方SDK实现](https://github.com/akfamily/akshare/blob/main/akshare/stock_feature/stock_hist_tx.py)。研究仍请求从上市日起完整历史，证券代码带sh/sz前缀、adjust=qfq；SDK逐年份拉取，外层180秒约束整次子进程。SDK可能返回超范围年份，适配后严格核验首日、范围、唯一递增日期及正价格。

## 真实日线与保护校验

基线daily_prices/technical_indicators均18760，当前均18858。补采99个缺失10-19工作项，98成功、1失败；000061.SZ已有当日东方财富数据，跳过。10-19日线99条：98条akshare_tx、1条原akshare。逐行保留来源、获取时间和none口径，不重采/覆盖历史。

000016.SZ任务以daily_data_not_ready失败，最新仍2026-09-03；本轮没有新的10-19停牌公告证据，不延长登记或伪造日线。原105条失败任务的全部字段哈希不变，新失败任务另存。CLI任务的聚合来源仍沿用akshare，逐行实际行情来源为akshare_tx，二者语义不同。

- 5223只股票身份、名称、状态与上市日期/来源/时间哈希不变。
- 10-19前18759条原价格和指标逐字段哈希不变；99只当日MA5/20/60从真实收盘价独立复算通过。
- 原生腾讯000001成交量1267793手→126779300股；成交额146672.07万元→1466720700元，收盘11.65元，与入库值一致。
- 未重启的实际scheduler已读到tencent/revision2，Provider直接返回10-19一条真实akshare_tx行情。此证明当前容器取数可用，不代表长期稳定性或康佳已就绪；未强行重放旧失败任务。

## 真实研究快照与统计

研究CLI增加`--source tencent`；来源和接口写入快照并参与哈希，不再由Repository固定标记东方财富。上市资料仍独立来自东方财富F10。沿用schema0002、不可变追加表及原统计算法，无新依赖或迁移。

| 股票 | 全历史点数 | 不可变版本 | 区间价格变化 | 最大回撤 | 年化对数收益波动率 |
| --- | ---: | --- | ---: | ---: | ---: |
| 000166.SZ | 2818 | e495582b-9044-4fea-ad33-98a7ae964a88 | -0.14750958 | -0.22693727 | 0.21536089 |
| 000410.SZ | 7180 | 3be3448d-0b68-4057-94b2-fa8a6ae3cb41 | -0.33195592 | -0.46707317 | 0.38264824 |

统计查询区间2026-01-01～10-19，实际样本首日1月5日、末日10月19日，189价格/188收益样本；表中均为比例，0.01表示1%。完整请求范围分别2015-01-26～2026-10-19、1996-07-18～2026-10-19，合计9998点；范围外历史逐日完整性仍受已核验日历仅覆盖2026年的限制。

- 000166.SZ：`6da99739d6ace5fce9e8b6b8724b27aaf508f67ef58cb0643bea33008b40bced`。
- 000410.SZ：`389fd21810ad98aa542170ffdd4c3ff91f0245d219992830f1f75903f215a2e0`。

全点与独立上游试采响应逐一相等；从持久数据重算内容SHA256一致。重复真实采集两只均created=false、UUID不变，数据库仍2个快照/9998行。18443最新/指定版本结果相同，无效版本no_data，日历覆盖外pending且statistics=null。三项统计用独立float/math/statistics实现对照，误差符合8位输出精度；回撤峰/谷日期与样本数亦一致。公司行动后的真实上游修订本轮没有发生，不声称已观察真实修订；追加新版与旧版保留由固定样例/PostgreSQL测试验证。

原五只验收股票最低全历史前复权收盘：000001=-3.62、600519=-315.8、300750=-2.07、600036=-13.79、000016=-0.17元。全部返回research_non_positive_history，未写入快照；18443仍no_data/statistics=null。不能截掉早年数据、改用后复权或用其他股票通过替代这五只。若需它们产生统计，应另行评审快照存储/研究区间及非正价格处理方案。

## 实际入口、移动页面与回滚

真实样本上市日期来源长字符串撑宽390px页面，已仅为该段补overflow-wrap:anywhere。独立19443使用当前只读API与候选代理，真实桌面/390px统计、指定版本、腾讯来源、无横向溢出及TLS/认证通过后，仅替换18443静态proxy。API、DB、scheduler、monitor、backup的容器ID/镜像/启动时间不变；未开公网，临时19443栈已清理。未声称更新零中断。

当前proxy：`sha256:9d6dcc5937026b08cbe791b4922b7030e30d200d64dde878b3d9b81b991b7f98`。
旧proxy：`sha256:9bf6194310bf54ea9c1b3ea2ca8d0e060b6ef866de5841952afb42cdb7928b31`。
API仍`sha256:decf313e8addde0f5f8625ec8173eed3fe3e5179c8720f460f07de00eebe0b00`。

私有.env.production仅修改PROXY_IMAGE。认证、CA/证书卷、端口、网络与只读边界逐项核对保持。代理回滚使用旧PROXY_IMAGE与同一compose.production.yaml/deploy/compose.analysis.yaml，只对proxy执行up --no-deps --no-build --pull never，再同步.env.production该键。保留研究数据，不做生产migration降级或删除快照。策略若要回滚应通过SourcePolicyRepository带当前revision更新，保留revision递增；切回东方财富不代表其访问恢复。

## 测试与失败记录

- `.venv/bin/python scripts/test_postgres.py`：481 passed in 13.87s，全新隔离库；真实来源持久化、不可变/幂等/迁移回归通过。
- `.venv/bin/ruff check backend`、相关文件format检查、`git diff --check`及浏览器脚本Node语法检查通过。
- Node22：`npm --prefix frontend test -- --run` 55 passed；typecheck与只读build-only通过，原详情约617KB大chunk提示保留。
- `.venv/bin/python -m pytest deploy/tests -q`：45 passed。
- 18443研究HTTP19项通过，发布额外5项认证/只读门禁通过；真实桌面/390px研究统计、版本/来源及无溢出验收结果见browser-final.log/browser-research.json。保留原五只无快照验证。
- 初始手动备份exec未加载密码、模块路径错误后改用现有entrypoint和/opt模块，最终加密备份成功。首次日线辅助脚本聚合来源参数不匹配，被写入前拦截；修正来源与PYTHONPATH后完成补采，未以首次失败计成功。
- 首轮研究浏览器脚本未等待查询后的证据折叠状态；修正后又发现真实上市来源溢出。保留失败日志和截图，换行修复后重新严格验收，不放宽页面宽度门禁。首次代理发布的原始Binds列表比较触发自动回退，最终改为实际挂载类型/源/目标/读写属性逐项核验后再次发布通过，旧镜像仍保留。

## 加密备份、证据与Git

补采前：`stockinsight-20261019T113511Z-81bb581c.dump.gpg`，SHA256 `c01be377763a19a2d05f40779f580939b5aca458efa12955f2226898de00f86e`。

补采后：`stockinsight-20261019T114050Z-a3eacbdf.dump.gpg`，781010字节，SHA256 `6714bae4e971b7be7881573df65d6eaafd73c75f866d89bd528aa0431f88507f`。

两次均local-only、remote_verified=false；本轮未对这两个新备份重复做恢复演练，不替代上一轮真实恢复记录或异地备份验收。证据均在Git忽略目录data/source-recovery-20261019，包括network-*.jsonl、database-before/after.json、preservation.json、backfill-final.jsonl、research-capture/repeat.jsonl、snapshot-integrity.json、raw-integrity.json、https-research.json、测试/浏览器/发布日志和真实截图。凭据/私有配置/证书/上游全量响应均不入Git。

工作分支feature/data-repair-round-two；本轮范围内源码、文档和验收脚本作本地提交，最终SHA以git log为准。原CHANGELOG/TASKS/SESSION_HANDOFF/LOCAL_SERVER未提交内容及未跟踪扩展评估单独保留，不混入本轮提交。不合main、不push、不创建Release/标签，不采购。下一步为康佳公告/缺日核验、原五只非正历史方案评审及自然公司行动后的真实修订验收。
