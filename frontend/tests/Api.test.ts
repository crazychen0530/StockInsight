import { AxiosError, CanceledError, type AxiosResponse } from 'axios'
import { effectScope } from 'vue'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { http, normalizeError } from '@/api/client'
import { stocksApi } from '@/api/stocks'
import { useRequest } from '@/composables/useRequest'

const originalAdapter = http.defaults.adapter
afterEach(() => { http.defaults.adapter = originalAdapter; vi.restoreAllMocks() })

describe('API boundary', () => {
  it('uses same-origin bounded requests and preserves null metadata', async () => {
    const stock = { symbol: '000001.SZ', name: '测试股票（模拟）', exchange: 'SZ', list_date: null,
      status: 'unknown', source: null, fetched_at: null }
    http.defaults.adapter = async config => {
      expect(config.baseURL).toBe('/api/v1')
      expect(config.timeout).toBe(15000)
      expect(config.params).toEqual({ query: '测试', page: 2, page_size: 20 })
      return { data: { items: [stock], total: 21, page: 2, page_size: 20 }, status: 200,
        statusText: 'OK', headers: {}, config }
    }
    expect((await stocksApi.list('测试', 2)).items[0]).toEqual(stock)
  })

  it.each(['', '<html>failure</html>', {}, null])('rejects invalid successful response %s', async data => {
    http.defaults.adapter = async config => ({ data, status: 200, statusText: 'OK', headers: {}, config })
    await expect(stocksApi.list()).rejects.toMatchObject({ code: 'invalid_response' })
  })

  it.each([404, 422, 503, 500])('normalizes HTTP %s without leaking raw data', status => {
    const response = { status, data: { request_id: 'safe-id', message: 'secret-db-url', details: 'secret' },
      headers: {} } as AxiosResponse
    const result = normalizeError(new AxiosError('secret', 'ERR_BAD_RESPONSE', undefined, undefined, response))
    expect(result.requestId).toBe('safe-id')
    expect(result.status).toBe(status)
    expect(JSON.stringify(result)).not.toContain('secret')
    expect(result.message).not.toContain('secret')
  })

  it('handles network, timeout, unsafe request IDs, and cancellation', async () => {
    expect(normalizeError(new AxiosError('secret', 'ECONNABORTED')).code).toBe('timeout')
    expect(normalizeError(new AxiosError('secret')).code).toBe('network_error')
    expect(normalizeError(new AxiosError('', '', undefined, undefined,
      { status: 500, data: { request_id: '<script>' } } as AxiosResponse)).requestId).toBeNull()
    http.defaults.adapter = async () => { throw new CanceledError() }
    await expect(stocksApi.list()).rejects.toBeInstanceOf(CanceledError)
  })
})

it('discards stale successes and failures and cancels on scope disposal', async () => {
  const scope = effectScope()
  const request = scope.run(() => useRequest<string>())!
  let resolveFirst!: (value: string) => void
  let firstSignal!: AbortSignal
  const first = request.run(signal => { firstSignal = signal; return new Promise(resolve => { resolveFirst = resolve }) })
  await request.run(async () => 'new')
  expect(firstSignal.aborted).toBe(true)
  resolveFirst('old')
  await first
  expect(request.data.value).toBe('new')
  let reject!: (reason: Error) => void
  const stale = request.run(() => new Promise((_, rejecter) => { reject = rejecter }))
  await request.run(async () => 'latest')
  reject(new Error('stale failure'))
  await stale
  expect(request.error.value).toBeNull()
  let finalSignal!: AbortSignal
  const pending = request.run(signal => { finalSignal = signal; return new Promise(resolve => { resolveFirst = resolve }) })
  scope.stop()
  expect(finalSignal.aborted).toBe(true)
  resolveFirst('disposed')
  await pending
  expect(request.data.value).toBeNull()
})

it('preserves daily decimals, sorts dates, and rejects unsafe volumes or mismatched rows', async () => {
  const { prices, bar } = await import('./fixtures')
  let body = { ...prices, items: [{ ...bar, trade_date: '2026-09-02' }, bar] }
  http.defaults.adapter = async config => ({ data: body, status: 200, statusText: 'OK', headers: {}, config })
  const result = await stocksApi.prices('000001.SZ', { start_date: '2026-09-01', end_date: '2026-09-30' })
  expect(result.items.map(item => item.trade_date)).toEqual(['2026-09-01', '2026-09-02'])
  expect(result.items[0].amount_cny).toBe('12345678901234567890.12')
  for (const invalid of [
    { ...bar, volume_shares: Number.MAX_SAFE_INTEGER + 1 },
    { ...bar, open: 'NaN' }, { ...bar, symbol: '600519.SH' }, { ...bar, trade_date: '2025-01-01' },
  ]) {
    body = { ...prices, items: [invalid] }
    await expect(stocksApi.prices('000001.SZ', prices)).rejects.toMatchObject({ code: 'invalid_response' })
  }
  body = { ...prices, items: [bar, bar] }
  await expect(stocksApi.prices('000001.SZ', prices)).rejects.toMatchObject({ code: 'invalid_response' })
})

it('validates versioned indicators and rejects duplicate dates, floats and unsupported versions', async () => {
  const { indicators } = await import('./fixtures')
  let body: unknown = indicators
  http.defaults.adapter = async config => ({ data: body, status: 200, statusText: 'OK', headers: {}, config })
  expect((await stocksApi.indicators('000001.SZ', indicators)).items[0].ma20).toBeNull()
  for (const invalid of [
    { ...indicators, calculation_version: 'unknown' },
    { ...indicators, items: [indicators.items[0], indicators.items[0]] },
    { ...indicators, items: [{ ...indicators.items[0], ma5: 10.1234 }] },
    { ...indicators, items: [{ ...indicators.items[0], computed_at: 'invalid' }] },
  ]) {
    body = invalid
    await expect(stocksApi.indicators('000001.SZ', indicators)).rejects.toMatchObject({ code: 'invalid_response' })
  }
})
it('validates status boundaries and refuses raw error strings', async () => {
  let body: unknown = { items: [], limit: 20, coverage_verified: false }
  http.defaults.adapter = async config => ({ data: body, status: 200, statusText: 'OK', headers: {}, config })
  expect((await stocksApi.status()).items).toEqual([])
  for (const invalid of [{ items: [], limit: 101, coverage_verified: false },
    { items: [{ error_code: 'password=secret' }], limit: 20, coverage_verified: false }]) {
    body = invalid
    await expect(stocksApi.status()).rejects.toMatchObject({ code: 'invalid_response' })
  }
})

it('validates the shared analysis snapshot and refuses unsafe summary states', async () => {
  const { analysis } = await import('./fixtures')
  let body: unknown = analysis
  http.defaults.adapter = async config => ({ data: body, status: 200, statusText: 'OK', headers: {}, config })
  expect((await stocksApi.analysis('000001.SZ', analysis.prices)).data_revision).toBe(analysis.data_revision)
  for (const invalid of [
    { ...analysis, data_revision: 'bad' },
    { ...analysis, prices: { ...analysis.prices, symbol: '600519.SH' } },
    { ...analysis, health: { ...analysis.health, status: 'invented' } },
    { ...analysis, health: { ...analysis.health, expected_count: -1 } },
    { ...analysis, observations: [{ kind: 'close_vs_ma20', trade_date: '2026-09-01', previous_date: null,
      close: '11', ma20: '10', previous_ma20: null, value: '10', formula: 'fixture', text: 'unsafe while pending' }] },
  ]) {
    body = invalid
    await expect(stocksApi.analysis('000001.SZ', analysis.prices)).rejects.toMatchObject({ code: 'invalid_response' })
  }
})
it('validates coverage counts and unknown freshness rather than inferring it', async () => {
  const { coverage } = await import('./fixtures')
  let body: unknown = coverage
  http.defaults.adapter = async config => ({ data: body, status: 200, statusText: 'OK', headers: {}, config })
  expect((await stocksApi.coverage()).expected_trade_date).toBeNull()
  body = { ...coverage, covered_stocks: -1 }
  await expect(stocksApi.coverage()).rejects.toMatchObject({ code: 'invalid_response' })
})
