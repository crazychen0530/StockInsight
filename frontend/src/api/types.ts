// Decimal values stay strings; conversion is restricted to chart coordinates.
export interface Stock {
  symbol: string
  name: string
  exchange: 'SH' | 'SZ'
  list_date_source?: string | null
  list_date_fetched_at?: string | null
  list_date: string | null
  status: string
  source: string | null
  fetched_at: string | null
}

export interface StockList {
  items: Stock[]
  total: number
  page: number
  page_size: number
}

export interface DailyPrice {
  symbol: string
  trade_date: string
  open: string
  high: string
  low: string
  close: string
  volume_shares: number
  amount_cny: string
  source: string
  fetched_at: string
  adjustment: 'none'
}

export interface PriceList {
  symbol: string
  start_date: string
  end_date: string
  items: DailyPrice[]
  limit: number
  has_more: boolean
  adjustment: 'none'
  price_unit: 'CNY'
  volume_unit: 'share'
  amount_unit: 'CNY'
}

export interface PriceQuery {
  start_date: string
  end_date: string
  limit?: number
}

export interface ApiErrorResponse {
  code: string
  message: string
  request_id: string
  details?: unknown
}

export interface Indicator {
  symbol: string
  trade_date: string
  calculation_version: string
  ma5: string | null
  ma20: string | null
  ma60: string | null
  computed_at: string
  source: string
  fetched_at: string
  adjustment: 'none'
}
export interface IndicatorList {
  symbol: string
  start_date: string
  end_date: string
  items: Indicator[]
  limit: number
  has_more: boolean
  calculation_version: string
  source_scope: 'current_day_input'
  price_unit: 'CNY'
  adjustment: 'none'
}
export interface SyncJob {
  id: string
  scope: { source: string; job_type: string; symbol: string | null; start_date: string | null; end_date: string | null }
  status: 'pending' | 'running' | 'succeeded' | 'partial' | 'failed'
  total_count: number
  success_count: number
  failure_count: number
  checkpoint_symbol: string | null
  checkpoint_date: string | null
  error_code: string | null
  started_at: string
  finished_at: string | null
}
export interface DataStatus { items: SyncJob[]; limit: number; coverage_verified: false }

export interface DataHealth {
  status: 'no_data' | 'pending' | 'incomplete' | 'complete'
  latest_trade_date: string | null
  expected_trade_date: string | null
  checked_start: string
  checked_end: string
  expected_count: number | null
  observed_count: number
  missing_dates: string[]
  unexpected_dates: string[]
  halt_dates: string[]
  halt_sources: string[]
  calendar_source: string | null
  reasons: string[]
  source_changes: string[]
  indicator_status: 'verified' | 'insufficient_history' | 'out_of_sync' | 'unavailable'
}
export interface Observation {
  kind: 'close_vs_ma20' | 'ma20_change'
  trade_date: string
  previous_date: string | null
  close: string
  ma20: string
  previous_ma20: string | null
  value: string
  formula: string
  text: string
}
export interface StockAnalysis {
  symbol: string
  as_of: string
  data_revision: string
  calculation_version: string
  observation_version: string
  health: DataHealth
  observations: Observation[]
  prices: PriceList
  indicators: IndicatorList
}
export interface Coverage {
  covered_stocks: number
  expected_trade_date: string | null
  calendar_source: string | null
  items: { symbol: string; latest_trade_date: string | null; price_count: number; status: 'no_data' | 'pending' | 'stale' | 'available' }[]
}

export interface Research {
  symbol: string
  start_date: string
  end_date: string
  status: 'complete' | 'pending' | 'no_data'
  snapshot: { id: string; content_hash: string; source: string; source_interface: string; adjustment: 'qfq'; fetched_at: string; requested_start: string; requested_end: string; point_count: number } | null
  reasons: string[]
  missing_dates: string[]
  halt_dates: string[]
  halt_sources: string[]
  calendar_source: string | null
  statistics: { price_change: string; max_drawdown: string; annualized_volatility: string | null; annualization_days: number; price_count: number; return_count: number; first_date: string; last_date: string; peak_date: string; trough_date: string } | null
  algorithm_version: string
  formulas: Record<string, string>
  value_unit: 'ratio'
  disclosure: string
}
