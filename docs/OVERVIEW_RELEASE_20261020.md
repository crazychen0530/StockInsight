# 单股分析概览配套发布准备与回滚验收

> 后续进展：用户已明确授权现有API/代理正式应用，18443验收完成，见[正式应用回执](OVERVIEW_PUBLISHED_20261020.md)。下文保留准备阶段记录。

日期：2026-10-20，Asia/Shanghai。状态：候选准备及隔离验收完成，**未更新现有18443服务**。本轮仅准备配套发布、浏览器验收与回滚，不包含实际切换、采集、数据修复、Schema变更、main合并或远程推送。

## 配套候选和回滚基线

业务源码基线为`433fd19`，本次发布工具与验收脚本另作本地提交。两镜像均离线构建，无依赖安装或基础镜像下载；API运行时的pyproject/constraints哈希与当前源码匹配，候选容器内全部app Python文件哈希与源码逐一一致。前端以Node22、`VITE_READ_ONLY_DEPLOYMENT=true`构建；代理叠加新静态资源并保留旧哈希资源，支持已经打开的旧页面加载。

| 服务 | 标签/用途 | 不可变镜像ID |
| --- | --- | --- |
| 候选API | `stockinsight-production-app:overview-433fd19` | `sha256:2445a66911461876f374185ade4ce580ef359149c2ba1cc3eff49779920e866e` |
| 候选代理 | `stockinsight-production-proxy:overview-433fd19` | `sha256:af1eafeaa34ea68e7767c706598f525be8238da363d8cf597ff5cb7679374a5d` |
| 当前API/回滚点 | 保留当前研究功能 | `sha256:decf313e8addde0f5f8625ec8173eed3fe3e5179c8720f460f07de00eebe0b00` |
| 当前代理/回滚点 | 保留当前研究页面与手机修复 | `sha256:9d6dcc5937026b08cbe791b4922b7030e30d200d64dde878b3d9b81b991b7f98` |

不要使用10月19日第一轮准备报告中的更早镜像作为本次默认回滚点；本次回滚不移除已经发布的研究接口和页面。候选仅供当前本机环境使用，未推送镜像仓库，不代表基础镜像安全更新。

## 已执行的隔离演练

```bash
.venv/bin/python scripts/rehearse_analysis_release.py \
  --candidate-api stockinsight-production-app:overview-433fd19 \
  --candidate-proxy stockinsight-production-proxy:overview-433fd19 \
  --existing-analysis --research-symbol 000166.SZ --browser
```

脚本需要Node22及可用的Playwright Chromium。本轮复用已下载的`/tmp/stockinsight-round1-browsers/chromium_headless_shell-1248/chrome-headless-shell-linux64/chrome-headless-shell`，通过`PLAYWRIGHT_CHROMIUM_EXECUTABLE`选择；`LD_LIBRARY_PATH`与`FONTCONFIG_FILE`仅指向既有临时解压目录，未系统安装库或字体。

最终证据：`data/releases/stockinsight-analysis-check-8c085cfd/manifest.json`，同目录有`browser.json`、`browser-research.json`、真实桌面/手机与摘要/研究截图。全部受Git忽略，不提交私有env、凭据或证书。较早完整演练235235aa、efa4e2d4保留，最终版额外包含实际API源码哈希、逐项HTTP记录和真实短区间摘要断言。

独立随机Compose项目只绑定`127.0.0.1:19443`，独立tmpfs CA、邀请认证，API复用`si_api`只读角色与只读来源/日历/停牌挂载。代理不连接数据库网络，API和数据库无新发布端口。

实际顺序：当前API+当前代理 → 候选API+当前代理 → 候选API+候选代理 → 先退当前代理 → 再退当前API。五阶段均检查认证、学习页、隐藏接口404、写请求403、旧行情查询、analysis及研究接口；有快照股票同时验证默认和指定版本结果一致，原五股无快照样本继续显示no_data。回滚后首页SHA-256恢复原值。

最终正式HTTP门禁 **67项通过**；另有8次启动health探测，其中3次502、5次200，启动等待内最终就绪。探测失败原样保留，不计作正式门禁成功，也不据此声称既有入口零中断。浏览器先以公开CA严格校验证书链、主机名和认证，再仅固定已验证证书公钥；未全局忽略TLS错误。

## 浏览器与真实数据结果

- 真实桌面及390px：搜索到详情、健康卡/观察区、SVG图表、触摸提示与日期卡一致、只读来源设置和学习页通过，页面脚本异常0，无横向溢出；已查看手机截图。
- 默认近一年区间超出2026日历，健康pending且不输出摘要。即使选择2026年初至10月20日，早期MA所需的2025输入也超出可信日历，仍保守pending；不将已有行情或均线复算一致视为输入历史完整。
- 真实`600519.SH`在2026-07-01至10-19区间：73/73条，complete且指标verified，浏览器展示2条观察，公式、原始值和服务器响应一致。收盘1324.9700、MA20 1270.0060、偏离4.3279%；MA20变化2.4905元。仅描述历史价格，不是买卖建议。
- 搜索覆盖100只。四只常用样本各189条、最新10-19；10-20上午最近已收盘会话仍10-19，所以available。`000016.SZ`最新9-3、10-19缺口未解释，stale/incomplete且无摘要；未延长公告登记。`000514.SZ`为no_data。上市日期、停牌资料、采集策略未修改。
- 研究快照：000166.SZ真实腾讯版本`e495582b-9044-4fea-ad33-98a7ae964a88`的统计、来源、指定版本、桌面/390px通过；600519.SH仍无快照，不以其他股票替代它的验收。
- 模拟浏览器额外覆盖截断、空数据、失败/重试、慢请求取消、50条分页、日期链接刷新/键盘、前置历史缺口暂停摘要、不同步时日期卡隐藏均线、完整状态展示公式。证据在`data/releases/overview-simulated-20261020/`，明确标识模拟，未写数据库。首轮模拟脚本没有提供研究接口响应，造成误点研究重试而超时；补齐该模拟接口后全套严格重跑通过，未改业务页面来迁就测试。

## 保护与质量检查

六表行数和内容SHA-256前后一致：stocks5223、daily_prices18858、technical_indicators18858、data_sync_jobs798、research_snapshots2、research_closes9998。Schema保持`0002_research_snapshots`。实际只读事务角色si_api、read_only=on，日线INSERT/UPDATE/DELETE/TRUNCATE权限false。所有既有容器id/image/StartedAt一致，私有`.env.production`及config JSON哈希一致；临时HTTPS栈已清理，临时Vite已关闭。

- `.venv/bin/python -m pytest deploy/tests -q`：**50 passed**，含新增专用演练端口边界；拒绝18443及专用范围外端口。
- Node22 `npm test`：**56 passed**；`npm run typecheck`及只读`npm run build-only`通过。
- 两个浏览器脚本的Node语法检查、修改Python的Ruff/格式、文档链接/围栏及`git diff --check`通过。
- 上一轮490项完整后端属于业务基线，本轮未修改业务源码，未重复运行该套件。本轮使用运行候选完成真实API验收。详情chunk约618KB及legacy builder提示保留，未安装Buildx或扩大性能改造范围。

本轮没有新备份或恢复操作；之前本地备份不自动代表当前RPO或异地保障。正式切换前应另行核对最新备份和恢复可用性。原M6维护连接失败、异地备份与WSL长期恢复等未决项不改判，无需购买服务器。

## 获准后的局部应用步骤（尚未执行）

只更新现有API和proxy，继续使用原认证、CA卷、端口与只读配置；不运行会迁移或重建整栈的`release_production.py`。重新确认当前回滚点与上表一致、候选仍存在、备份状态及短维护窗口，再执行下列命令。若基线已变化，停止并重新演练。

```bash
set -e
overview_new_api=sha256:2445a66911461876f374185ade4ce580ef359149c2ba1cc3eff49779920e866e
overview_new_proxy=sha256:af1eafeaa34ea68e7767c706598f525be8238da363d8cf597ff5cb7679374a5d
overview_old_api=sha256:decf313e8addde0f5f8625ec8173eed3fe3e5179c8720f460f07de00eebe0b00
overview_old_proxy=sha256:9d6dcc5937026b08cbe791b4922b7030e30d200d64dde878b3d9b81b991b7f98

test "$(docker inspect --format '{{.Image}}' stockinsight-m6-api-1)" = "$overview_old_api"
test "$(docker inspect --format '{{.Image}}' stockinsight-m6-proxy-1)" = "$overview_old_proxy"

APP_IMAGE="$overview_new_api" PROXY_IMAGE="$overview_old_proxy" \
  docker compose --env-file .env.production -f compose.production.yaml \
  -f deploy/compose.analysis.yaml -p stockinsight-m6 \
  up -d --no-deps --no-build --pull never api
```

此时先在18443验证严格TLS/认证/禁写、旧行情、analysis/coverage及研究查询，成功后再切前端：

```bash
APP_IMAGE="$overview_new_api" PROXY_IMAGE="$overview_new_proxy" \
  docker compose --env-file .env.production -f compose.production.yaml \
  -f deploy/compose.analysis.yaml -p stockinsight-m6 \
  up -d --no-deps --no-build --pull never proxy
```

再通过18443执行本报告的真实浏览器脚本（`--origin https://localhost:18443`、原公开CA路径、独立证据目录，带`--research true --research-symbol 000166.SZ`），核对其他容器/六表不变。通过后仅原子更新私有env的APP_IMAGE/PROXY_IMAGE并保留私有原文件备份，禁止提交env；记录实际新容器和镜像。该步骤尚未执行。

任何正式查询/认证/只读/页面检查失败，先退前端再退API：

```bash
APP_IMAGE="$overview_new_api" PROXY_IMAGE="$overview_old_proxy" \
  docker compose --env-file .env.production -f compose.production.yaml \
  -f deploy/compose.analysis.yaml -p stockinsight-m6 \
  up -d --no-deps --no-build --pull never proxy

APP_IMAGE="$overview_old_api" PROXY_IMAGE="$overview_old_proxy" \
  docker compose --env-file .env.production -f compose.production.yaml \
  -f deploy/compose.analysis.yaml -p stockinsight-m6 \
  up -d --no-deps --no-build --pull never api
```

如已更新私有env，则同时恢复两个原镜像键，复验旧首页哈希、查询、TLS/认证和禁写。保持0002及所有行情、研究快照和任务数据，不做数据库降级、删除或策略切换。逆序回滚已在独立19443入口实测，未在现有18443执行。
