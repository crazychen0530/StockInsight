# 第一轮API与前端配套发布准备

> 后续进展：用户已明确授权并完成现有API/代理发布及18443验收，见[实际发布报告](ANALYSIS_PUBLISHED_20261019.md)。下文保留当时准备与独立演练记录。

日期：2026-10-19，Asia/Shanghai。用户要求准备配套发布、验证真实数据状态与回滚；本轮完成候选镜像、独立本机真实数据验收和回滚演练。现有服务尚未切换，不自动开公网、采集、修改数据库或推送Git。

## 候选与回滚点

| 服务 | 候选标签 | 不可变镜像ID |
| --- | --- | --- |
| API | `stockinsight-production-app:analysis-adb98f7` | `sha256:753f7289c05014acba863e50860ba06c6a9235a7ccc4edc7bf7a60d26759302d` |
| 前端代理 | `stockinsight-production-proxy:analysis-adb98f7-pointer` | `sha256:df50f2668a3f054bcf8cdd35492174316404fae927ba3563199c159ee07a4dae` |
| 旧API | `stockinsight-production-app:m6-local` | `sha256:778c28ec32459080287d217281c6e57d17386cd2533d73e457ff95788efb2b7f` |
| 旧代理 | `stockinsight-production-proxy:learn-20261013` | `sha256:1d0f94adc4837a494450c01371feffaab967a6d803e53d5a307718726f502d9c` |

后端功能源码基线`adb98f7`，前端另含本轮指针日期同步修正；manifest记录前端源文件哈希与实际入口构建哈希。API用`deploy/Dockerfile.api-update`在原API不可变运行时上叠加独立包目录`/opt/stockinsight-release/backend`，避免旧目录残留模块；原pyproject/constraints与当前源文件哈希一致，未安装依赖。前端用Node22、`VITE_READ_ONLY_DEPLOYMENT=true`构建，再用既有`Dockerfile.frontend-update`叠加静态资源，保留已打开页面需要的旧哈希资源。均使用本地镜像、`--pull=false --network=none`；没有更新基础镜像或系统包。本机使用既有legacy builder，未安装Buildx。

## 已执行演练

命令（从仓库根目录执行，Node22及本机Playwright运行环境须可用）：

```bash
.venv/bin/python scripts/rehearse_analysis_release.py \
  --candidate-api stockinsight-production-app:analysis-adb98f7 \
  --candidate-proxy stockinsight-production-proxy:analysis-adb98f7-pointer \
  --browser
```

最终证据：`data/releases/stockinsight-analysis-check-d1eb6fb8/manifest.json`，同目录`browser.json`、`real-desktop.png`、`real-mobile.png`。证据目录受Git忽略，未保存密码、Token或证书私钥。

独立Compose项目只发布`127.0.0.1:19443`，代理保留邀请认证，独立tmpfs CA，不挂载原Caddy数据卷。API只读挂载现有si_api凭据/来源设置和日历/停牌配置，接入既有私有数据库网络；没有发布API/DB端口。生产配置与原容器均不改动。

实际顺序：旧API+旧前端 → 新API+旧前端 → 新API+新前端 → 回滚旧前端+新API → 回滚旧API+旧前端。各阶段检查认证、严格CA/主机名、旧查询、学习页、隐藏接口404、写方法403；新API阶段analysis200，旧API阶段analysis404。回滚后首页内容哈希与原版本一致。新配套版本进行真实数据搜索→详情、数据状态/观察卡、图表/触屏、390px无溢出、只读设置和学习页浏览器验收，无脚本错误。浏览器先独立验证TLS链和主机名，再仅固定该已验证证书公钥，不全局关闭TLS。

最终`temporary_stack_removed=true`、`original_services_unchanged=true`。原所有容器ID、镜像和StartedAt未变；stocks/daily_prices/technical_indicators的行数和内容SHA-256前后一致。临时API实际连接角色`si_api`，事务`read_only=on`，daily_prices的INSERT/UPDATE/DELETE/TRUNCATE权限检查为false。Schema仍`0001_initial_schema`，未执行migration。

首次tmpfs证书导出/启动等待失败、子进程未通过entrypoint读取凭据文件的失败均保留在此前manifest；已改为运行时`exec cat`仅导出公开root.crt，并通过既有entrypoint启动验收DB子进程。此前失败栈均已清理，未把失败改为通过。

真实手机截图审查发现初版像素换算的日期卡与图表提示曾不一致，旧截图证据保留于`stockinsight-analysis-check-957cd17e`。已改用ECharts的`updateAxisPointer`吸附日期作为统一来源；最终真实和模拟浏览器均断言提示日期与卡片一致，重新构建前端df50f2668a3f并重跑全部五阶段升级/回滚通过。f01ce63261a6为已撤回的首候选，不用于发布。

## 真实数据状态

核验时间为2026-10-19盘中，最近已收盘交易日为10月16日；不把尚未收盘的10月19日判为漏采。

- 全库目录5,223只，实际有日线100只；日线和均线各18,759行。这不是全市场行情覆盖。
- 平安银行、贵州茅台、宁德时代、招商银行：各188条，最新10月16日；本轮检查区间应有188条、无缺口，最新MA5/20/60用Decimal独立复算一致。上市日期未收录，因此体检`pending`，模板观察暂停。没有推断上市日期或写入基础资料。
- `000016.SZ`：158条，最新9月3日；已登记停牌仅覆盖9月4日至10月13日。未解释缺口8日：4月29日、8月24/25/26/27日、10月14/15/16日。指标按现存输入复算一致，但输入有缺口，体检`incomplete`且不输出观察。缺口需要另行核对公告或补采，不推断继续停牌、不延长登记。
- `000514.SZ`作为真实无行情对照，`no_data`，没有指标或观察。
- 默认近1年视图的开始日期早于当前可信2026日历覆盖，会额外提示日历覆盖不足；切换今年内区间仍因缺上市日期保持待核验。发布不应把这些提示掩盖为“分析完成”。

## 待获准后的应用步骤（本轮未执行）

仅更新现有`stockinsight-m6-api-1`与`stockinsight-m6-proxy-1`；保持DB、scheduler、monitor、backup、原认证、证书和端口。发布前重新确认原镜像仍为上表、备份状态与原容器快照，并安排短维护窗口；独立演练不能证明既有入口零中断。

在仓库根目录定义本次会话变量（只是命令示例，未运行）：

```bash
analysis_app_image=sha256:753f7289c05014acba863e50860ba06c6a9235a7ccc4edc7bf7a60d26759302d
analysis_proxy_image=sha256:df50f2668a3f054bcf8cdd35492174316404fae927ba3563199c159ee07a4dae
analysis_old_app=sha256:778c28ec32459080287d217281c6e57d17386cd2533d73e457ff95788efb2b7f
analysis_old_proxy=sha256:1d0f94adc4837a494450c01371feffaab967a6d803e53d5a307718726f502d9c
```

先升级API，旧前端继续使用兼容查询：

```bash
APP_IMAGE="$analysis_app_image" docker compose --env-file .env.production \
  -f compose.production.yaml -f deploy/compose.analysis.yaml -p stockinsight-m6 \
  up -d --no-deps --no-build --pull never api
```

通过现有严格HTTPS/邀请认证检查旧查询、新analysis/coverage、来源设置只读和禁写后，再升级前端：

```bash
APP_IMAGE="$analysis_app_image" PROXY_IMAGE="$analysis_proxy_image" \
  docker compose --env-file .env.production -f compose.production.yaml \
  -f deploy/compose.analysis.yaml -p stockinsight-m6 \
  up -d --no-deps --no-build --pull never proxy
```

随后在真实`https://localhost:18443`验证首页覆盖、搜索、详情、日期卡/学习页及手机宽度；核对原其他容器未变。仅将私有`.env.production`的APP_IMAGE/PROXY_IMAGE原子更新为验收镜像，并保留原文件私有备份；不把私有env加入Git。今后重建API需保留analysis overlay，来源设置和日历均只读挂载。不要运行会同时重建scheduler/monitor或执行migration的全服务发布脚本。

失败时先回滚前端，再回滚API，期间旧前端始终与新旧API兼容：

```bash
APP_IMAGE="$analysis_app_image" PROXY_IMAGE="$analysis_old_proxy" \
  docker compose --env-file .env.production -f compose.production.yaml \
  -f deploy/compose.analysis.yaml -p stockinsight-m6 \
  up -d --no-deps --no-build --pull never proxy

APP_IMAGE="$analysis_old_app" PROXY_IMAGE="$analysis_old_proxy" \
  docker compose --env-file .env.production -f compose.production.yaml \
  -f deploy/compose.analysis.yaml -p stockinsight-m6 \
  up -d --no-deps --no-build --pull never api
```

回滚后恢复私有env中的两个原镜像值并复验旧首页、查询、认证/TLS和禁写。当前无Schema变更，不回滚数据库，也不覆盖采集任务。上述命令的配套流程仅在独立入口实际演练过，既有18443入口尚未发布或回滚。

## 本轮质量检查及遗留

`pytest deploy/tests -q`：45 passed；Ruff、文档链接与diff检查通过。前端生产只读构建通过，详情约613KB/gzip211KB的既有警告保留。本轮前端52项、类型检查及带日期同步断言的真实/模拟浏览器复验通过。上一轮439项后端为功能基线，本轮后端业务代码未变，未重跑该套业务测试。无需购买服务器；M6真实异地备份、WSL长期恢复及维护失败等原遗留不改判。新手访谈尚未开展。本轮无远程合并/push或公开发布。
