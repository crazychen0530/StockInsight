import { ApiError, get } from './client'
import type { DailyPrice, PriceList, PriceQuery, Stock, StockList, Indicator, IndicatorList, DataStatus, StockAnalysis, Coverage, Research } from './types'
import { isDate } from '@/utils/display'

function assert(condition: unknown): asserts condition {
  if (!condition) throw new ApiError('invalid_response', '数据响应格式异常，请稍后重试。')
}
const record = (value: unknown): value is Record<string, unknown> => !!value && typeof value === 'object'
const text = (value: unknown): value is string => typeof value === 'string'
const nullableText = (value: unknown) => value === null || text(value)
const integer = (value: unknown) => Number.isSafeInteger(value) && (value as number) >= 0
const decimal = (value: unknown) => text(value) && /^\d+(\.\d+)?$/.test(value) && Number.isFinite(Number(value))
const date = (value: unknown) => text(value) && isDate(value)
const timestamp = (value: unknown) => text(value) && /(?:Z|[+-]\d{2}:\d{2})$/.test(value) && Number.isFinite(Date.parse(value))

function parseStock(value: unknown): Stock {
  assert(record(value) && text(value.symbol) && text(value.name) && ['SH', 'SZ'].includes(String(value.exchange))
    && (value.list_date === null || date(value.list_date)) && text(value.status) && nullableText(value.source)
    && (value.fetched_at === null || timestamp(value.fetched_at)))
  return value as unknown as Stock
}

function parseStocks(value: unknown): StockList {
  assert(record(value) && Array.isArray(value.items) && integer(value.total)
    && integer(value.page) && Number(value.page) > 0 && integer(value.page_size) && Number(value.page_size) > 0
    && Number(value.page_size) <= 100 && value.items.length <= Number(value.page_size))
  return { ...value, items: value.items.map(parseStock) } as StockList
}

function parsePrice(value: unknown): DailyPrice {
  assert(record(value) && text(value.symbol) && date(value.trade_date)
    && ['open', 'high', 'low', 'close', 'amount_cny'].every(key => decimal(value[key]))
    && integer(value.volume_shares) && text(value.source) && timestamp(value.fetched_at) && value.adjustment === 'none')
  return value as unknown as DailyPrice
}

function parsePrices(value: unknown): PriceList {
  assert(record(value) && text(value.symbol) && date(value.start_date) && date(value.end_date)
    && String(value.start_date) <= String(value.end_date) && Array.isArray(value.items)
    && integer(value.limit) && Number(value.limit) >= 1 && Number(value.limit) <= 1000 && typeof value.has_more === 'boolean'
    && value.adjustment === 'none' && value.price_unit === 'CNY'
    && value.amount_unit === 'CNY' && value.volume_unit === 'share')
  const items = value.items.map(parsePrice).sort((a, b) => a.trade_date.localeCompare(b.trade_date))
  assert(items.length <= Number(value.limit) && new Set(items.map(row => row.trade_date)).size === items.length
    && items.every(row => row.symbol === value.symbol && row.trade_date >= String(value.start_date)
      && row.trade_date <= String(value.end_date)))
  return { ...value, items } as PriceList
}

function parseIndicators(value: unknown): IndicatorList {
  assert(record(value) && text(value.symbol) && date(value.start_date) && date(value.end_date)
    && String(value.start_date) <= String(value.end_date) && Array.isArray(value.items)
    && integer(value.limit) && Number(value.limit) >= 1 && Number(value.limit) <= 1000
    && typeof value.has_more === 'boolean' && value.calculation_version === 'sma-close-v1'
    && value.source_scope === 'current_day_input' && value.adjustment === 'none' && value.price_unit === 'CNY')
  const items = value.items.map(row => {
    assert(record(row) && row.symbol === value.symbol && date(row.trade_date)
      && row.calculation_version === value.calculation_version
      && ['ma5', 'ma20', 'ma60'].every(key => row[key] === null || decimal(row[key]))
      && timestamp(row.computed_at) && timestamp(row.fetched_at) && text(row.source) && row.adjustment === 'none')
    return row as unknown as Indicator
  }).sort((a, b) => a.trade_date.localeCompare(b.trade_date))
  assert(items.length <= Number(value.limit) && new Set(items.map(row => row.trade_date)).size === items.length
    && items.every(row => row.trade_date >= String(value.start_date) && row.trade_date <= String(value.end_date)))
  return { ...value, items } as IndicatorList
}

function parseStatus(value: unknown): DataStatus {
  assert(record(value) && Array.isArray(value.items) && integer(value.limit) && Number(value.limit) >= 1
    && Number(value.limit) <= 100 && value.items.length <= Number(value.limit) && value.coverage_verified === false)
  value.items.forEach(row => {
    assert(record(row) && text(row.id) && record(row.scope) && text(row.scope.source)
      && ['full', 'incremental', 'backfill'].includes(String(row.scope.job_type))
      && nullableText(row.scope.symbol) && (row.scope.start_date === null || date(row.scope.start_date))
      && (row.scope.end_date === null || date(row.scope.end_date))
      && ['pending', 'running', 'succeeded', 'partial', 'failed'].includes(String(row.status))
      && integer(row.total_count) && integer(row.success_count) && integer(row.failure_count)
      && Number(row.success_count) + Number(row.failure_count) <= Number(row.total_count)
      && nullableText(row.checkpoint_symbol) && (row.checkpoint_date === null || date(row.checkpoint_date))
      && (row.error_code === null || (text(row.error_code) && /^[a-z][a-z0-9_]{0,63}$/.test(row.error_code)))
      && timestamp(row.started_at) && (row.finished_at === null || timestamp(row.finished_at)))
  })
  return value as unknown as DataStatus
}

function parseAnalysis(value: unknown): StockAnalysis {
  assert(record(value) && text(value.symbol) && timestamp(value.as_of)
    && text(value.data_revision) && /^[a-f0-9]{64}$/.test(value.data_revision)
    && value.calculation_version === 'sma-close-v1' && value.observation_version === 'ma-observation-v1'
    && record(value.health) && Array.isArray(value.observations))
  const health = value.health
  assert(['no_data', 'pending', 'incomplete', 'complete'].includes(String(health.status))
    && (health.latest_trade_date === null || date(health.latest_trade_date))
    && (health.expected_trade_date === null || date(health.expected_trade_date))
    && date(health.checked_start) && date(health.checked_end)
    && (health.expected_count === null || integer(health.expected_count)) && integer(health.observed_count)
    && nullableText(health.calendar_source)
    && ['missing_dates', 'unexpected_dates', 'halt_dates', 'source_changes'].every(key => Array.isArray(health[key]) && (health[key] as unknown[]).every(date))
    && ['reasons', 'halt_sources'].every(key => Array.isArray(health[key]) && (health[key] as unknown[]).every(text))
    && ['verified', 'insufficient_history', 'out_of_sync', 'unavailable'].includes(String(health.indicator_status)))
  const prices = parsePrices(value.prices)
  const indicators = parseIndicators(value.indicators)
  assert(prices.symbol === value.symbol && indicators.symbol === value.symbol
    && prices.start_date === indicators.start_date && prices.end_date === indicators.end_date)
  value.observations.forEach(row => {
    assert(record(row) && ['close_vs_ma20', 'ma20_change'].includes(String(row.kind))
      && date(row.trade_date) && (row.previous_date === null || date(row.previous_date))
      && decimal(row.close) && decimal(row.ma20)
      && (row.previous_ma20 === null || decimal(row.previous_ma20))
      && text(row.value) && /^-?\d+(\.\d+)?$/.test(row.value)
      && text(row.formula) && text(row.text)
      && health.status === 'complete' && health.indicator_status === 'verified'
      && prices.items.some(bar => bar.trade_date === row.trade_date))
  })
  return { ...value, prices, indicators } as unknown as StockAnalysis
}
function parseCoverage(value: unknown): Coverage {
  assert(record(value) && integer(value.covered_stocks) && Array.isArray(value.items) && value.items.length <= 100
    && (value.expected_trade_date === null || date(value.expected_trade_date)) && nullableText(value.calendar_source))
  value.items.forEach(row => assert(record(row) && text(row.symbol) && integer(row.price_count)
    && (row.latest_trade_date === null || date(row.latest_trade_date))
    && ['no_data', 'pending', 'stale', 'available'].includes(String(row.status))))
  return value as unknown as Coverage
}

function parseResearch(value: unknown): Research {
  assert(record(value) && text(value.symbol) && date(value.start_date) && date(value.end_date)
    && ['complete', 'pending', 'no_data'].includes(String(value.status))
    && value.algorithm_version === 'qfq-close-statistics-v1' && value.value_unit === 'ratio'
    && Array.isArray(value.reasons) && value.reasons.every(text)
    && ['missing_dates', 'halt_dates'].every(key => Array.isArray(value[key]) && (value[key] as unknown[]).every(date))
    && Array.isArray(value.halt_sources) && value.halt_sources.every(text)
    && nullableText(value.calendar_source) && text(value.disclosure) && record(value.formulas))
  if (value.snapshot !== null) {
    const snap = value.snapshot
    assert(record(snap) && text(snap.id) && text(snap.content_hash) && /^[a-f0-9]{64}$/.test(snap.content_hash)
      && text(snap.source) && text(snap.source_interface) && snap.adjustment === 'qfq'
      && timestamp(snap.fetched_at) && date(snap.requested_start) && date(snap.requested_end) && integer(snap.point_count))
  }
  if (value.statistics !== null) {
    const stats = value.statistics
    const ratio = (v: unknown) => text(v) && /^-?\d+(\.\d+)?$/.test(v) && Number.isFinite(Number(v))
    assert(value.status === 'complete' && value.snapshot !== null && record(stats)
      && ratio(stats.price_change) && ratio(stats.max_drawdown)
      && (stats.annualized_volatility === null || ratio(stats.annualized_volatility))
      && stats.annualization_days === 252 && integer(stats.price_count) && integer(stats.return_count)
      && ['first_date', 'last_date', 'peak_date', 'trough_date'].every(key => date(stats[key])))
  } else assert(value.status !== 'complete')
  return value as unknown as Research
}

export const stocksApi = {
  research: (symbol: string, query: PriceQuery & { version?: string }, signal?: AbortSignal) =>
    get(`/stocks/${encodeURIComponent(symbol)}/research`, query, signal, parseResearch),
  analysis: (symbol: string, query: PriceQuery, signal?: AbortSignal) =>
    get(`/stocks/${encodeURIComponent(symbol)}/analysis`, query, signal, parseAnalysis),
  coverage: (symbols: string[] = [], signal?: AbortSignal) =>
    get('/stocks/coverage', { symbols: symbols.join(',') }, signal, parseCoverage),
  indicators: (symbol: string, query: PriceQuery, signal?: AbortSignal) =>
    get(`/stocks/${encodeURIComponent(symbol)}/indicators`, query, signal, parseIndicators),
  status: (signal?: AbortSignal) => get('/system/data-status', { limit: 20 }, signal, parseStatus),
  list: (query = '', page = 1, signal?: AbortSignal) =>
    get('/stocks', { query, page, page_size: 20 }, signal, parseStocks),
  detail: (symbol: string, signal?: AbortSignal) =>
    get(`/stocks/${encodeURIComponent(symbol)}`, undefined, signal, parseStock),
  prices: (symbol: string, query: PriceQuery, signal?: AbortSignal) =>
    get(`/stocks/${encodeURIComponent(symbol)}/prices`, query, signal, parsePrices),
}
