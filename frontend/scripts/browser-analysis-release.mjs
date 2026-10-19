// Real local data through the candidate authenticated HTTPS proxy; no fixture interception.
import assert from 'node:assert/strict'
import fs from 'node:fs'
import https from 'node:https'
import { createHash, X509Certificate } from 'node:crypto'
import { chromium } from 'playwright'
const args = Object.fromEntries(process.argv.slice(2).reduce((rows, value, i, all) => i % 2 ? rows : [...rows, [value, all[i + 1]]], []))
const origin = args['--origin']
assert.equal(new URL(origin).hostname, 'localhost')
assert(new URL(origin).port === '18443' || (Number(new URL(origin).port) >= 19000 && Number(new URL(origin).port) <= 19999))
const password = fs.readFileSync('secrets/production/preview_password', 'utf8').trim()
const ca = fs.readFileSync(args['--ca'])
const fingerprint = await new Promise((resolve, reject) => {
  const request = https.get(`${origin}/`, { ca, rejectUnauthorized: true, auth: `preview:${password}` }, response => {
    if (response.statusCode !== 200) { response.resume(); reject(new Error('TLS/auth preflight failed')); return }
    const certificate = new X509Certificate(response.socket.getPeerCertificate().raw)
    const pin = createHash('sha256').update(certificate.publicKey.export({ type: 'spki', format: 'der' })).digest('base64')
    response.resume()
    response.on('end', () => resolve(pin))
  })
  request.setTimeout(15000, () => request.destroy(new Error('TLS preflight timeout')))
  request.on('error', reject)
})
const browser = await chromium.launch({ headless: true, args: [`--ignore-certificate-errors-spki-list=${fingerprint}`] })
try {
  const page = await browser.newPage({ viewport: { width: 1280, height: 900 }, hasTouch: true,
    httpCredentials: { username: 'preview', password }, ignoreHTTPSErrors: false })
  const errors = []
  page.on('pageerror', error => errors.push(error.message))
  await page.goto(origin)
  await page.getByText('实际有日线行情', { exact: false }).waitFor()
  await page.goto(`${origin}/stocks?q=600519&page=1`)
  await page.getByRole('link', { name: '贵州茅台', exact: true }).click()
  await page.locator('.chart-canvas svg').waitFor()
  await page.getByRole('heading', { name: '数据状态', exact: false }).waitFor()
  await page.getByRole('heading', { name: '观察摘要', exact: true }).waitFor()
  // Read the exact real response used for the selected window and compare UI health.
  const start = await page.getByLabel('开始日期').inputValue()
  const end = await page.getByLabel('结束日期').inputValue()
  const body = await page.evaluate(async ({ start, end }) => {
    const response = await fetch(`/api/v1/stocks/600519.SH/analysis?start_date=${start}&end_date=${end}&limit=1000`)
    if (!response.ok) throw new Error('Real analysis failed')
    return response.json()
  }, { start, end })
  assert(body.prices.items.length >= 60)
  assert.equal(await page.locator('#selected-date').inputValue(), body.prices.items.at(-1).trade_date)
  if (body.health.status !== 'complete') await page.getByText('暂不生成综合观察', { exact: false }).waitFor()
  await page.getByRole('link', { name: '学习如何读K线 →' }).waitFor()
  if (args['--research'] === 'true') {
    await page.getByRole('heading', { name: '前复权价格研究', exact: true }).waitFor()
    await page.getByText('尚未收录此前复权快照', { exact: false }).waitFor()
    const research = await page.evaluate(async ({ start, end }) => {
      const r = await fetch(`/api/v1/stocks/600519.SH/research?start_date=${start}&end_date=${end}`)
      if (!r.ok) throw new Error('Research read failed')
      return r.json()
    }, { start, end })
    assert.equal(research.status, 'no_data')
    assert.equal(research.statistics, null)
    assert.equal(research.snapshot, null)
  }
  await page.screenshot({ path: `${args['--output']}/real-desktop.png`, fullPage: true })
  await page.setViewportSize({ width: 390, height: 844 })
  await page.locator('.chart-canvas').scrollIntoViewIfNeeded()
  assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth))
  await page.locator('.chart-canvas').tap({ position: { x: 160, y: 160 } })
  const tooltipDate = (await page.locator('.chart-canvas text').allTextContents()).filter(text => /^\d{4}-\d{2}-\d{2}$/.test(text)).at(-1)
  assert(tooltipDate, 'Visible tooltip date is required')
  assert.equal(await page.locator('#selected-date').inputValue(), tooltipDate, 'Date card must match the tooltip')
  await page.screenshot({ path: `${args['--output']}/real-mobile.png`, fullPage: true })
  await page.goto(`${origin}/source-settings`)
  await page.getByText('当前为受邀只读环境，采集策略由运维人员维护。').waitFor()
  assert.equal(await page.locator('input[type=password],form').count(), 0)
  await page.goto(`${origin}/learn#candles`)
  await page.locator('#candles').waitFor()
  assert.deepEqual(errors, [])
  fs.writeFileSync(`${args['--output']}/browser.json`, JSON.stringify({ status: 'passed', real_data: true,
    symbol: body.symbol, latest_trade_date: body.health.latest_trade_date, health: body.health.status,
    observations: body.observations.length, desktop: true, mobile_390: true, source_settings_read_only: true,
    verified_tls_chain_and_hostname: true, page_errors: errors.length }, null, 2))
  console.log('PASS real data desktop/390px, data health, observed date, read-only settings, learning and TLS')
} finally { await browser.close() }
