<script setup lang="ts">
import type { StockAnalysis } from '@/api/types'
defineProps<{ analysis: StockAnalysis }>()
const labels = { no_data: '尚未采集', pending: '待核验', incomplete: '存在数据问题', complete: '所选区间已核验' }
const reasons: Record<string, string> = {
  calendar_unavailable: '未配置可信交易日历', calendar_invalid: '交易日历配置无法读取',
  calendar_coverage_missing: '日期超出可信日历覆盖', listing_date_unknown: '上市日期暂未收录',
  halt_registry_unavailable: '未配置已核验停牌登记', halt_registry_invalid: '停牌登记无法读取',
  unexplained_missing_dates: '存在未解释的缺失交易日，请通过本地补采入口核查',
  unexpected_trading_dates: '行情日期与日历、上市日期或停牌公告冲突',
  range_truncated: '区间超过返回上限，请缩小日期范围', indicators_out_of_sync: '均线与当前行情复算不一致，请重新计算',
  indicator_input_conflict: '均线前置历史与交易日历或停牌公告冲突',
  indicator_input_gap: '均线使用的前置历史存在缺口', indicator_input_coverage_unknown: '均线前置历史超出日历覆盖',
  no_closed_sessions_in_range: '所选区间尚无已收盘交易日',
}
const indicators = { verified: '当前显示均线复算一致', insufficient_history: '历史数据不足以计算MA20', out_of_sync: '均线待重新计算', unavailable: '暂无可用指标' }
</script>
<template>
  <section class="panel" aria-labelledby="health-title">
    <h2 id="health-title">数据状态 · {{ labels[analysis.health.status] }}</h2>
    <p>最新行情日：{{ analysis.health.latest_trade_date ?? '暂无' }} · 最近已收盘交易日：{{ analysis.health.expected_trade_date ?? '无法判断' }}</p>
    <p v-if="analysis.health.latest_trade_date && analysis.health.expected_trade_date && analysis.health.latest_trade_date < analysis.health.expected_trade_date" class="notice">最新行情早于最近已收盘交易日；请结合有限停牌公告和缺口明细核查。</p>
    <p>核验区间：{{ analysis.health.checked_start }} 至 {{ analysis.health.checked_end }} · 已有 {{ analysis.health.observed_count }} 条 / 应有 {{ analysis.health.expected_count ?? '待核验' }} 条</p>
    <ul v-if="analysis.health.reasons.length" class="notice"><li v-for="reason in analysis.health.reasons" :key="reason">{{ reasons[reason] ?? '数据资料需核验' }}</li></ul>
    <p>{{ indicators[analysis.health.indicator_status] }}。核验描述本地记录与已配置资料的一致性，不保证上游价格正确。</p>
    <details v-if="analysis.health.missing_dates.length || analysis.health.unexpected_dates.length || analysis.health.halt_dates.length || analysis.health.source_changes.length">
      <summary>缺口、公告与来源变化</summary>
      <p>未解释缺口：{{ analysis.health.missing_dates.join('、') || '无' }}</p>
      <p>异常日期：{{ analysis.health.unexpected_dates.join('、') || '无' }}</p>
      <p>有效公告覆盖日期：{{ analysis.health.halt_dates.join('、') || '无' }}</p>
      <p v-for="url in analysis.health.halt_sources" :key="url"><a :href="url" target="_blank" rel="noopener noreferrer">已核验停牌公告</a></p>
      <p>显示区间换源日期：{{ analysis.health.source_changes.join('、') || '无' }}</p>
    </details>
  </section>
  <section class="panel" aria-labelledby="observation-title">
    <h2 id="observation-title">观察摘要</h2>
    <p v-if="!analysis.observations.length">资料待核验、历史不足或指标不同步，暂不生成综合观察。可先查看行情及上方数据问题。</p>
    <article v-for="row in analysis.observations" :key="row.kind">
      <p>{{ row.trade_date }}：{{ row.text }}</p>
      <details><summary>查看计算依据</summary>
        <p>收盘 {{ row.close }} 元 · MA20 {{ row.ma20 }} 元</p>
        <p v-if="row.previous_date">前一条：{{ row.previous_date }} · MA20 {{ row.previous_ma20 }} 元</p>
        <p>公式：{{ row.formula }} = {{ row.value }}</p>
      </details>
    </article>
    <details><summary>方法与快照</summary>
      <p>交易日历：{{ analysis.health.calendar_source ?? '未配置' }}；按上海时间15:00判断是否收盘，数据源可能稍后才更新。</p>
      <p>均线：{{ analysis.calculation_version }} · 观察规则：{{ analysis.observation_version }}</p>
      <p class="revision">数据版本：{{ analysis.data_revision }}</p>
      <p>仅解释不复权历史价格，不表示投资总回报，不构成买卖建议或预测。</p>
    </details>
  </section>
</template>
<style scoped>.revision { overflow-wrap: anywhere; }</style>
