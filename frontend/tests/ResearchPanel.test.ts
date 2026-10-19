import { afterEach, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import ResearchPanel from '@/components/ResearchPanel.vue'
import { stocksApi } from '@/api/stocks'
import type { Research } from '@/api/types'

const base: Research = {
  symbol: '000001.SZ', start_date: '2026-01-05', end_date: '2026-01-07', status: 'no_data',
  snapshot: null, reasons: ['snapshot_unavailable'], missing_dates: [], halt_dates: [], halt_sources: [],
  calendar_source: 'fixture', statistics: null, algorithm_version: 'qfq-close-statistics-v1',
  formulas: { price_change: 'last_close / first_close - 1' }, value_unit: 'ratio',
  disclosure: '前复权价格变化不是投资总回报；年化假设252。',
}
const props = { symbol: base.symbol, start: base.start_date, end: base.end_date }
afterEach(() => vi.restoreAllMocks())
it('shows missing snapshot without fabricated statistics', async () => {
  vi.spyOn(stocksApi, 'research').mockResolvedValue(base)
  const wrapper = mount(ResearchPanel, { props })
  await flushPromises()
  expect(wrapper.text()).toContain('尚未收录此前复权快照')
  expect(wrapper.find('dl').exists()).toBe(false)
  expect(wrapper.text()).toContain('snapshot_unavailable')
  wrapper.unmount()
})
it('displays server ratios, immutable provenance and explicit formula assumptions', async () => {
  const data: Research = { ...base, status: 'complete', reasons: [],
    snapshot: { id: '12345678-1234-1234-1234-123456789abc', content_hash: 'a'.repeat(64), source: 'fixture',
      source_interface: 'fixture', adjustment: 'qfq', fetched_at: '2026-01-08T01:00:00Z',
      requested_start: base.start_date, requested_end: base.end_date, point_count: 3 },
    statistics: { price_change: '0.12345678', max_drawdown: '-0.50000000', annualized_volatility: null,
      annualization_days: 252, price_count: 3, return_count: 2, first_date: base.start_date,
      last_date: base.end_date, peak_date: '2026-01-06', trough_date: base.end_date },
  }
  const spy = vi.spyOn(stocksApi, 'research').mockResolvedValue(data)
  const wrapper = mount(ResearchPanel, { props })
  await flushPromises()
  expect(wrapper.text()).toContain('0.12345678')
  expect(wrapper.text()).toContain('-0.50000000')
  expect(wrapper.text()).toContain('样本不足')
  expect(wrapper.text()).toContain('年化假设252')
  await wrapper.get('input').setValue(data.snapshot!.id)
  await wrapper.get('form').trigger('submit')
  await flushPromises()
  expect(spy).toHaveBeenLastCalledWith(props.symbol, { start_date: props.start, end_date: props.end,
    version: data.snapshot!.id }, expect.any(AbortSignal))
  wrapper.unmount()
})
it('blocks malformed versions before sending a request', async () => {
  const spy = vi.spyOn(stocksApi, 'research').mockResolvedValue(base)
  const wrapper = mount(ResearchPanel, { props })
  await flushPromises()
  await wrapper.get('input').setValue('bad')
  await wrapper.get('form').trigger('submit')
  expect(wrapper.get('[role="alert"]').text()).toContain('完整的快照版本')
  expect(spy).toHaveBeenCalledTimes(1)
  wrapper.unmount()
})
