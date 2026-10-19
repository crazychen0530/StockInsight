# 第一轮实际发布与东方财富来源切换

日期：2026-10-19，Asia/Shanghai。用户明确要求切换东方财富、仅更新现有API与代理并验收18443。本轮授权替代上一份发布准备报告中的“尚未获准实际应用”；不扩展到行情回填、基础资料写入、其他容器更新或公网开窗。

## 发布回执

- 约11:37完成：`stockinsight-m6-api-1`切为`sha256:753f7289c05014acba863e50860ba06c6a9235a7ccc4edc7bf7a60d26759302d`，随后`stockinsight-m6-proxy-1`切为`sha256:df50f2668a3f054bcf8cdd35492174316404fae927ba3563199c159ee07a4dae`。
- 使用`compose.production.yaml`与`deploy/compose.analysis.yaml`，明确`--no-deps --no-build --pull never`并分别选择api/proxy。原CA、邀请认证、18443/18080端口及来源设置挂载保留，API增加既定只读日历/停牌配置。
- 来源策略使用已有Repository原子保存：`tencent/revision=0` → `eastmoney/revision=1`，更新时间11:37:32；不自动回退腾讯。运行中的scheduler未重启，直接读取同一挂载文件已返回新策略。历史腾讯日线不改来源标签，不自动重采或覆写。
- 私有`.env.production`只原子替换APP_IMAGE与PROXY_IMAGE为已验收不可变ID，原文件保存在本轮Git忽略、私有权限的证据目录。没有改OPS_IMAGE、scheduler/monitor配置、数据库Schema或原凭据。
- DB/scheduler/monitor/backup及开发容器的ID、镜像、启动时间均未变；stocks、daily_prices、technical_indicators三表行数与内容哈希前后一致，revision仍`0001_initial_schema`。没有执行migration或采集任务。

实际证据：`data/releases/analysis-live-20261019-113729/manifest.json`；同目录`browser.json`、`source-diagnostics.json`和真实桌面/手机截图。私有env备份不应上传或提交。

## 当前18443验收

入口`https://localhost:18443`，原邀请认证与CA不变；Windows浏览器仍依赖用户已配置信任原CA，不把自动化浏览器通过等同于Windows信任问题已修复。

28项HTTP检查均达到原预期，覆盖进程/查询就绪、首页、搜索、学习页、来源页、analysis、coverage、未认证401、隐藏接口404、POST/PUT/PATCH/DELETE403。来源GET明确返回`mode=eastmoney, revision=1`，生产来源设置保持只读。

`browser-analysis-release.mjs`本轮只增加允许已授权的本机18443端口，仍禁止任意远端地址。真实桌面/390px、搜索→贵州茅台详情、图表/触摸、提示日期与卡片一致、学习页和只读设置通过，无页面脚本异常或横向溢出。先严格验证TLS链与主机名，再在隔离浏览器中固定已验证叶证书公钥；未全局关闭TLS校验。API最终healthy。

`.venv/bin/python -m pytest deploy/tests -q`：45 passed。后台业务代码及前端产品构建沿用上一轮已验收镜像，没有为验收脚本端口变化重建产品镜像，也未冒充重跑439项后端/52项前端。

## 数据问题能否解决

**可以处理，但换源和资料补齐是两件事，本轮没有写业务表。**

1. 东方财富宿主探测：直连及环境代理HTTP200；现有Provider/Validator取贵州茅台188条，最新10月16日，与盘中最近已收盘日一致。腾讯对照也188条。
2. `000016.SZ`东方财富实测同样只有158条，最新9月3日，八个缺口均不存在。因此不能宣称切换后缺口会补齐，更不能生成停牌日的虚构行情。4月29日、8月24～27日及10月14～16日需逐条用发行人/交易所原始停复牌公告核验，之后更新有限登记；本轮保留原有限豁免至10月13日。
3. 东方财富个股资料的直接HTTPS查询返回上市日期，并核对返回证券代码：000001.SZ=1991-04-03、600519.SH=2001-08-27、300750.SZ=2018-06-11、600036.SH=2002-04-09、000016.SZ=1992-03-27。这些仅是本轮只读来源证据，**未写入stocks**；当前目录采集接口只提供代码/名称，换日线来源不会自动补上市日期。后续应通过受控基础资料采集补齐，并保留来源和获取时间。接口与上市时间字段见[AKShare官方文档](https://akshare.akfamily.xyz/data/stock/stock.html)。
4. 基础资料SDK调用经环境代理失败，但同源直接HTTPS成功；必须区分资料接口路径与日线接口，不静默放宽校验。
5. **现有scheduler容器的东方财富Provider连续两次返回`provider_unavailable`**，容器内直接HTTP另见`RemoteDisconnected`；宿主同源Provider成功。现有容器已读到新策略，但尚未证明后续定时采集可成功。网络/运行环境差异需另行定位；按本轮“仅更新API与代理”要求未重启、替换或改写scheduler，不静默恢复腾讯。

真实状态保持：目录5223只、行情覆盖100只、日线/均线各18759行；四只常用股均线一致但上市日期仍未知，体检pending、观察暂停；000016.SZ为incomplete。不得把发布成功写成数据缺口或自动更新已解决。

## 回滚与后续运维

旧API `778c28ec3245`、旧代理`1d0f94adc483`均保留。完整不可变ID及“先旧代理、后旧API”的命令仍见[发布准备报告](ANALYSIS_RELEASE_20261019.md)。本轮实际发布通过，自动失败回退未触发；上一轮独立入口的五阶段回滚为已执行证据，未在当前18443人为降级重演。回滚后应同时恢复私有env镜像值，保持原认证/TLS与数据库；来源策略若需撤回应按单独的明确决定处理，不随镜像回退静默改变。

备份回执读取到2026-10-12 11:30、658732字节、remote_verified=true，仅证明旧回执，**不代表本轮新备份或满足当前RPO**；已有真实异地/备份运维缺口仍保留。此次无Schema/数据变化，未运行备份或改动backup容器。

后续具体任务：①先修复scheduler运行环境对东方财富的访问并做有界真实采集验收；②核验/补采上市日期并保存出处；③核对8个缺口的原始公告并更新有限停牌登记，评估采集/监控重载方式；④检查备份为何停留旧回执。需沿用当轮授权边界，不重启整个栈、不扩展股票范围或重写旧失败任务。无需购买服务器，本轮不合并main、不push或开新公网窗口。
