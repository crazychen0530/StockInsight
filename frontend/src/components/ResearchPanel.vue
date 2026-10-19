<script setup lang="ts">
import { ref, watch } from 'vue'
import { stocksApi } from '@/api/stocks'
import type { Research } from '@/api/types'
import { useRequest } from '@/composables/useRequest'
import RequestState from './RequestState.vue'
import { shanghaiTime } from '@/utils/display'
const props = defineProps<{ symbol: string; start: string; end: string }>()
const research = useRequest<Research>()
const version = ref('')
const validation = ref('')
async function load() {
  if (version.value && !/^[a-f0-9-]{36}$/.test(version.value)) {
    validation.value = '请输入完整的快照版本标识，或留空查看最新版本。'; return
  }
  validation.value = ''
  await research.run(signal => stocksApi.research(props.symbol, {
    start_date: props.start, end_date: props.end, ...(version.value ? { version: version.value } : {}),
  }, signal))
}
watch(() => [props.symbol, props.start, props.end], () => { version.value = ''; void load() }, { immediate: true })
</script>
<template>
  <section class="panel research-panel" aria-labelledby="research-title">
    <h2 id="research-title">前复权价格研究</h2>
    <p>研究区间：{{ start }} 至 {{ end }}。统计与上方不复权日线分别计算。</p>
    <form class="query-form" @submit.prevent="load">
      <label for="research-version">快照版本（留空查看最新）</label>
      <input id="research-version" v-model="version" maxlength="36" />
      <button type="submit">查询研究快照</button>
    </form>
    <p v-if="validation" role="alert">{{ validation }}</p>
    <RequestState :loading="research.loading.value" :error="research.error.value" @retry="load">
      <template v-if="research.data.value">
        <p v-if="research.data.value.status === 'no_data'">尚未收录此前复权快照，暂不提供区间统计。</p>
        <p v-else-if="research.data.value.status !== 'complete'">数据待核验，暂不提供区间统计。</p>
        <dl v-if="research.data.value.statistics" class="metadata">
          <div><dt>复权价格变化（比例）</dt><dd>{{ research.data.value.statistics.price_change }}</dd></div>
          <div><dt>最大回撤（比例）</dt><dd>{{ research.data.value.statistics.max_drawdown }}</dd></div>
          <div><dt>年化对数收益波动率（比例）</dt><dd>{{ research.data.value.statistics.annualized_volatility ?? '样本不足' }}</dd></div>
          <div><dt>观察价格 / 收益样本数</dt><dd>{{ research.data.value.statistics.price_count }} / {{ research.data.value.statistics.return_count }}</dd></div>
          <div><dt>实际首末观察日</dt><dd>{{ research.data.value.statistics.first_date }} 至 {{ research.data.value.statistics.last_date }}</dd></div>
          <div><dt>最大回撤峰 / 谷日期</dt><dd>{{ research.data.value.statistics.peak_date }} / {{ research.data.value.statistics.trough_date }}</dd></div>
        </dl>
        <p>{{ research.data.value.disclosure }} 比例 0.01 表示 1%。</p>
        <details><summary>快照、公式与核验依据</summary>
          <template v-if="research.data.value.snapshot">
            <p>版本：{{ research.data.value.snapshot.id }}</p>
            <p>来源：{{ research.data.value.snapshot.source }} / {{ research.data.value.snapshot.source_interface }} / 前复权收盘价（元）</p>
            <p>获取时间：{{ shanghaiTime(research.data.value.snapshot.fetched_at) }}</p>
            <p>完整请求区间：{{ research.data.value.snapshot.requested_start }} 至 {{ research.data.value.snapshot.requested_end }}，{{ research.data.value.snapshot.point_count }} 条。</p>
            <p>内容哈希：{{ research.data.value.snapshot.content_hash }}</p>
          </template>
          <p>算法：{{ research.data.value.algorithm_version }}</p>
          <p v-for="(formula, key) in research.data.value.formulas" :key="key">{{ key }}：{{ formula }}</p>
          <p>日历依据：{{ research.data.value.calendar_source ?? '未提供' }}</p>
          <p>待核验原因：{{ research.data.value.reasons.join('、') || '无' }}</p>
          <p>未解释缺失日期：{{ research.data.value.missing_dates.join('、') || '无' }}</p>
          <p>已核验停牌日期：{{ research.data.value.halt_dates.join('、') || '无' }}</p>
          <p v-for="source in research.data.value.halt_sources" :key="source"><a :href="source" target="_blank" rel="noopener noreferrer">官方停牌依据</a></p>
        </details>
      </template>
    </RequestState>
  </section>
</template>

<style scoped>
.research-panel { overflow-wrap: anywhere; }
</style>
