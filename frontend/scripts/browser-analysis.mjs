// Isolated UI acceptance: every populated response is explicitly simulated, never stored.
import assert from 'node:assert/strict'
import fs from 'node:fs'
import { chromium } from 'playwright'
const baseURL = process.env.STOCKINSIGHT_WEB_URL || 'http://127.0.0.1:15173'
assert(['127.0.0.1', 'localhost'].includes(new URL(baseURL).hostname))
const output = process.env.STOCKINSIGHT_BROWSER_OUTPUT || '/tmp/stockinsight-overview-simulated'
fs.mkdirSync(output, { recursive: true })
const browser = await chromium.launch({ headless: true,
  executablePath: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE || undefined })
try {
  const context = await browser.newContext({ viewport: { width: 1280, height: 900 }, hasTouch: true, permissions: ['clipboard-read', 'clipboard-write'] })
  const page = await context.newPage()
  const errors = []
  page.on('pageerror', error => errors.push(error.message))
  let mode = 'ok'
  let resume
  const stock = { symbol: '000001.SZ', name: '模拟功能验收股票', exchange: 'SZ', list_date: '2020-01-01', status: 'listed', source: null, fetched_at: null }
  const bars = Array.from({ length: 105 }, (_, i) => ({ symbol: stock.symbol,
    trade_date: new Date(Date.UTC(2026, 6, 7 + i)).toISOString().slice(0, 10),
    open: '10.0000', close: '11.0000', high: '12.0000', low: '9.0000', volume_shares: 1000,
    amount_cny: '12345678901234567890.12', adjustment: 'none', source: 'fixture_simulated', fetched_at: '2026-10-19T10:00:00Z' }))
  await page.route('**/api/v1/**', async route => {
    const url = new URL(route.request().url())
    let data
    if (url.pathname.endsWith('/analysis')) {
      if (mode === 'error') return route.fulfill({ status: 503, json: { code: 'stock_query_unavailable', request_id: 'simulated-browser' } })
      if (mode === 'slow') { await new Promise(resolve => { resume = resolve }); return route.abort() }
      const common = { symbol: stock.symbol, start_date: url.searchParams.get('start_date'), end_date: url.searchParams.get('end_date'),
        limit: 1000, has_more: mode === 'truncated', adjustment: 'none', price_unit: 'CNY', volume_unit: 'share', amount_unit: 'CNY' }
      const items = mode === 'empty' ? [] : bars.filter(bar => bar.trade_date >= common.start_date && bar.trade_date <= common.end_date)
      data = { symbol: stock.symbol, as_of: '2026-10-19T10:00:00Z', data_revision: 'a'.repeat(64),
        calculation_version: 'sma-close-v1', observation_version: 'ma-observation-v1',
        observations: mode === 'complete' ? [{ kind: 'close_vs_ma20', trade_date: items.at(-1).trade_date,
          previous_date: null, close: '11.0000', ma20: '10.5000', previous_ma20: null,
          value: '4.7619', formula: '(close - ma20) / ma20 * 100', text: '模拟观察：收盘价高于MA20，偏离4.7619%。' }] : [],
        prices: { ...common, items },
        indicators: { ...common, calculation_version: 'sma-close-v1', source_scope: 'current_day_input',
          items: items.map(bar => ({ symbol: bar.symbol, trade_date: bar.trade_date, calculation_version: 'sma-close-v1',
            ma5: '10.1234', ma20: mode === 'out_of_sync' ? '999.0000' : '10.5000', ma60: null, computed_at: bar.fetched_at, fetched_at: bar.fetched_at,
            source: bar.source, adjustment: 'none' })) },
        health: { status: mode === 'empty' ? 'no_data' : mode === 'complete' ? 'complete'
          : ['truncated', 'input_gap', 'out_of_sync'].includes(mode) ? 'pending' : 'incomplete', latest_trade_date: '2026-10-19',
          expected_trade_date: '2026-10-19', checked_start: common.start_date, checked_end: common.end_date,
          expected_count: items.length + (mode === 'ok' ? 1 : 0), observed_count: items.length, missing_dates: mode === 'ok' ? ['2026-10-12'] : [], unexpected_dates: [],
          halt_dates: [], halt_sources: [], calendar_source: 'fixture_simulated_calendar',
          reasons: mode === 'complete' ? [] : mode === 'input_gap' ? ['indicator_input_gap']
            : mode === 'out_of_sync' ? ['indicators_out_of_sync'] : mode === 'truncated' ? ['range_truncated'] : ['unexplained_missing_dates'],
          source_changes: [], indicator_status: mode === 'out_of_sync' ? 'out_of_sync' : 'verified' } }
    } else if (url.pathname.endsWith('/coverage')) data = { covered_stocks: 1, expected_trade_date: '2026-10-19', calendar_source: 'fixture_simulated',
      items: [{ symbol: stock.symbol, latest_trade_date: '2026-10-19', price_count: 105, status: 'available' }] }
    else if (url.pathname.endsWith('/research')) data = { symbol: stock.symbol,
      start_date: url.searchParams.get('start_date'), end_date: url.searchParams.get('end_date'),
      status: 'no_data', snapshot: null, statistics: null, reasons: ['snapshot_unavailable'],
      missing_dates: [], halt_dates: [], halt_sources: [], calendar_source: 'fixture_simulated',
      algorithm_version: 'qfq-close-statistics-v1', formulas: {}, value_unit: 'ratio', disclosure: '模拟研究响应，无真实快照。' }
    else if (url.pathname.endsWith(stock.symbol)) data = stock
    else data = { items: [stock], total: 1, page: 1, page_size: 20 }
    await route.fulfill({ json: data })
  })
  await page.goto(baseURL)
  await page.getByText('实际有日线行情 1 只', { exact: false }).waitFor()
  await page.goto(`${baseURL}/stocks`)
  await page.getByRole('cell', { name: '有行情', exact: true }).waitFor()
  await page.getByRole('link', { name: stock.name, exact: true }).click()
  await page.locator('.chart-canvas svg').waitFor()
  await page.getByText('存在未解释的缺失交易日', { exact: false }).waitFor()
  await page.getByText('暂不生成综合观察', { exact: false }).waitFor()
  const details = page.locator('details').filter({ has: page.getByText('行情明细（每页50条）', { exact: true }) })
  assert.equal(await details.locator('tbody tr').count(), 0)
  await page.getByText('行情明细（每页50条）', { exact: true }).click()
  await page.waitForFunction(() => [...document.querySelectorAll('details')].some(el => el.open && el.querySelectorAll('tbody tr').length === 50))
  await page.getByRole('button', { name: '下一页明细' }).click()
  await page.getByText('第 2 / 3 页', { exact: true }).waitFor()
  await page.getByLabel('选中交易日').selectOption(bars[50].trade_date)
  await page.getByRole('button', { name: '复制日期链接' }).click()
  await page.getByText('日期链接已复制', { exact: true }).waitFor()
  const copied = await page.evaluate(() => navigator.clipboard.readText())
  assert(copied.includes(`date=${bars[50].trade_date}`))
  await page.goto(copied)
  await page.locator('.chart-canvas svg').waitFor()
  assert.equal(await page.getByLabel('选中交易日').inputValue(), bars[50].trade_date)
  await page.getByLabel('选中交易日').focus()
  await page.keyboard.press('ArrowDown')
  assert.notEqual(await page.getByLabel('选中交易日').inputValue(), bars[50].trade_date)
  await page.getByRole('button', { name: '近1月', exact: true }).click()
  await page.locator('.chart-canvas svg').waitFor()
  await page.getByLabel('进阶视图', { exact: false }).check()
  await page.getByText('存在未解释的缺失交易日', { exact: false }).waitFor()
  await page.screenshot({ path: `${output}/simulated-desktop.png`, fullPage: true })
  await page.setViewportSize({ width: 390, height: 844 })
  await page.locator('.chart-canvas').scrollIntoViewIfNeeded()
  const beforeTap = await page.getByLabel('选中交易日').inputValue()
  await page.locator('.chart-canvas').tap({ position: { x: 160, y: 160 } })
  assert.notEqual(await page.getByLabel('选中交易日').inputValue(), beforeTap)
  const tooltipDate = (await page.locator('.chart-canvas text').allTextContents()).filter(text => /^\d{4}-\d{2}-\d{2}$/.test(text)).at(-1)
  assert.equal(await page.getByLabel('选中交易日').inputValue(), tooltipDate)
  assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth))
  await page.screenshot({ path: `${output}/simulated-mobile.png`, fullPage: true })
  mode = 'truncated'
  await page.getByRole('button', { name: '查询行情', exact: true }).click()
  await page.getByText('当前仅显示区间最早的 1000 条', { exact: false }).waitFor()
  mode = 'empty'
  await page.getByRole('button', { name: '查询行情', exact: true }).click()
  await page.getByText('所选日期范围暂无本地日线数据', { exact: false }).waitFor()
  mode = 'error'
  await page.getByRole('button', { name: '查询行情', exact: true }).click()
  await page.getByRole('alert').waitFor()
  mode = 'ok'
  await page.getByRole('button', { name: '重试', exact: true }).click()
  await page.locator('.chart-canvas svg').waitFor()
  mode = 'slow'
  await page.getByRole('button', { name: '查询行情', exact: true }).click()
  await page.getByRole('status').filter({ hasText: '正在读取' }).waitFor()
  mode = 'ok'
  await page.getByRole('button', { name: '近3月', exact: true }).click()
  resume?.()
  await page.locator('.chart-canvas svg').waitFor()
  mode = 'input_gap'
  await page.getByRole('button', { name: '查询行情', exact: true }).click()
  await page.getByText('均线使用的前置历史存在缺口', { exact: true }).waitFor()
  await page.getByText('暂不生成综合观察', { exact: false }).waitFor()
  mode = 'out_of_sync'
  await page.getByRole('button', { name: '查询行情', exact: true }).click()
  await page.getByText('均线待重新计算，当前日期暂不展示均线值。', { exact: true }).waitFor()
  assert(!(await page.locator('[aria-label="选中日期行情"]').innerText()).includes('999.0000'))
  await page.screenshot({ path: `${output}/simulated-out-of-sync.png`, fullPage: true })
  mode = 'complete'
  await page.getByRole('button', { name: '查询行情', exact: true }).click()
  await page.getByText('模拟观察：收盘价高于MA20，偏离4.7619%。', { exact: false }).waitFor()
  await page.getByText('查看计算依据', { exact: true }).click()
  await page.getByText('公式：(close - ma20) / ma20 * 100 = 4.7619', { exact: true }).waitFor()
  assert.equal(await page.getByText('暂不生成综合观察', { exact: false }).count(), 0)
  assert.deepEqual(errors, [])
  fs.writeFileSync(`${output}/browser-simulated.json`, JSON.stringify({ status: 'passed', simulated: true,
    desktop: true, mobile_390: true, pagination: true, date_link_keyboard_touch: true,
    truncation_empty_error_retry_cancellation: true, input_gap_suppresses_summary: true,
    out_of_sync_card_hides_values: true, complete_summary_evidence: true, page_errors: errors.length }, null, 2))
  console.log('PASS simulated snapshot: coverage, health, pagination, date link/refresh/keyboard, shortcuts, 390px/touch, truncation/empty/error/retry/stale request, input gap, out-of-sync card and summary evidence')
} finally { await browser.close() }
