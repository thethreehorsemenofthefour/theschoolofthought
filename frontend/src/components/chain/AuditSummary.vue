<template>
  <section v-if="trail.hasTrail.value" class="audit-summary" aria-label="Solana audit summary">
    <header class="top">
      <span class="eyebrow">⛓ Audit trail · local Solana</span>
      <span class="stats mono">
        {{ decisions.length }} decisions · {{ agentRows.length }} agents · {{ blocks }} blocks ·
        {{ run.finalized_records }}/{{ run.records }} finalized<template v-if="failures"> · {{ failures }} failed turns</template>
      </span>
    </header>
    <p v-if="data.question" class="question">{{ data.question }}</p>

    <div class="grid">
      <div class="panel">
        <h5>Stance by round <small>all agents, observer tags</small></h5>
        <svg v-if="rounds.length" class="bars" :viewBox="`0 0 ${W} ${H}`" preserveAspectRatio="none" role="img" aria-label="Average stance per round">
          <line x1="0" :x2="W" :y1="H / 2" :y2="H / 2" class="zero" />
          <g v-for="(r, i) in rounds" :key="r.round">
            <rect :x="i * bw + 2" :width="bw - 4" :y="r.value >= 0 ? H / 2 - r.value * (H / 2 - 4) : H / 2"
                  :height="Math.max(1, Math.abs(r.value) * (H / 2 - 4))" :class="r.value >= 0 ? 'for' : 'against'" />
            <title>Round {{ r.round }}: {{ r.value.toFixed(2) }} across {{ r.n }} decisions</title>
          </g>
        </svg>
        <div v-if="rounds.length" class="axis mono"><span>R{{ rounds[0].round }}</span><span>for ↑ · against ↓</span><span>R{{ rounds[rounds.length - 1].round }}</span></div>
        <p v-else class="muted">No observer tags yet.</p>
      </div>

      <div class="panel">
        <h5>Who leans which way <small>click for their trail</small></h5>
        <ul class="agents">
          <li v-for="a in shownAgents" :key="a.id" :class="{ gap: a.gap }">
            <button type="button" @click="openAudit(simulationId, { type: 'agent', id: a.id })">
              <span class="name">{{ a.name }}</span>
              <StanceMeter compact :value="a.stance" />
            </button>
          </li>
        </ul>
      </div>

      <div v-if="assumptionRows.length" class="panel">
        <h5>Assumptions the agents relied on</h5>
        <ul class="assumptions">
          <li v-for="a in assumptionRows.slice(0, 5)" :key="a.id" :title="a.text">
            <b>{{ a.id }}</b><span class="txt">{{ a.text }}</span><span class="n mono">×{{ a.n }}</span>
          </li>
        </ul>
      </div>
    </div>

    <footer class="actions">
      <button type="button" class="btn dark" @click="openAudit(simulationId, { type: 'chain' })">Open full chain ⛓</button>
      <button v-if="lastBlock" type="button" class="btn" @click="openAudit(simulationId, { type: 'chain', focus: lastBlock.batch_id })">
        Latest block #{{ String(lastBlock.index).padStart(3, '0') }}
      </button>
    </footer>
  </section>
</template>

<script setup>
import { computed } from 'vue'
import { openAudit, useAuditTrail } from '../../composables/auditTrail'
import StanceMeter from './StanceMeter.vue'

// What the run's audit trail says about the decision: a summary for the report and chat pages.
const props = defineProps({ simulationId: { type: String, required: true } })
const trail = useAuditTrail(computed(() => props.simulationId))
const data = computed(() => trail.data.value || {})
const run = computed(() => data.value.run || {})
const decisions = computed(() => (data.value.decisions || []).filter(d => d.summary_source === 'model'))
const blocks = computed(() => trail.chain.value?.blocks?.length || 0)
const lastBlock = computed(() => { const b = trail.chain.value?.blocks || []; return b[b.length - 1] || null })
const failures = computed(() => (data.value.capture_errors || []).filter(e => e.reason?.startsWith('Model turn returned')).length)

const W = 320
const H = 80
const rounds = computed(() => {
  const by = new Map()
  for (const d of decisions.value) {
    const s = d.annotation?.stance
    if (typeof s !== 'number' || d.round == null) continue
    if (!by.has(d.round)) by.set(d.round, [])
    by.get(d.round).push(s)
  }
  return [...by.entries()].sort((a, b) => a[0] - b[0])
    .map(([round, xs]) => ({ round, n: xs.length, value: xs.reduce((a, b) => a + b, 0) / xs.length }))
})
const bw = computed(() => W / Math.max(rounds.value.length, 1))

const agentRows = computed(() => {
  const by = new Map()
  for (const d of decisions.value) {
    const key = String(d.agent_id)
    if (!by.has(key)) by.set(key, { id: d.agent_id, name: d.agent || `Agent ${d.agent_id}`, xs: [] })
    if (typeof d.annotation?.stance === 'number') by.get(key).xs.push(d.annotation.stance)
  }
  return [...by.values()].map(a => ({ ...a, stance: a.xs.length ? a.xs.reduce((x, y) => x + y, 0) / a.xs.length : null }))
    .sort((a, b) => (b.stance ?? -9) - (a.stance ?? -9))
})
// Both ends: the agents most for and most against the question.
const shownAgents = computed(() => {
  const rows = agentRows.value
  if (rows.length <= 8) return rows
  return [...rows.slice(0, 4), { ...rows[rows.length - 4], gap: true }, ...rows.slice(-3)]
})
const assumptionRows = computed(() => {
  const counts = new Map()
  for (const d of decisions.value) for (const a of d.annotation?.assumptions || []) counts.set(a, (counts.get(a) || 0) + 1)
  return [...counts.entries()].sort((a, b) => b[1] - a[1])
    .map(([id, n]) => ({ id, n, text: (data.value.assumptions || []).find(x => x.id === id)?.text || '' }))
})
</script>

<style scoped>
.audit-summary { border: 2px solid #000; box-shadow: 4px 4px 0 #000; padding: 14px 16px; display: flex; flex-direction: column; gap: 10px; background: #FFF; font-family: 'Space Grotesk', system-ui, sans-serif; }
.top { display: flex; justify-content: space-between; gap: 12px; flex-wrap: wrap; align-items: baseline; }
.eyebrow { font-family: 'JetBrains Mono', monospace; font-size: 11px; font-weight: 800; letter-spacing: .06em; text-transform: uppercase; color: #FF5722; }
.mono { font-family: 'JetBrains Mono', monospace; }
.stats { font-size: 11px; color: #555; }
.question { font-size: 16px; font-weight: 700; line-height: 1.35; }
.grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(230px, 1fr)); gap: 12px; }
.panel { border: 1px solid #E0E0E0; padding: 10px; min-width: 0; }
h5 { font-family: 'JetBrains Mono', monospace; font-size: 10px; letter-spacing: .08em; text-transform: uppercase; margin-bottom: 8px; display: flex; justify-content: space-between; gap: 6px; }
h5 small { text-transform: none; letter-spacing: 0; color: #999; font-weight: 400; }
.bars { width: 100%; height: 80px; display: block; }
.bars .zero { stroke: #BBB; stroke-dasharray: 3 3; }
.bars rect.for { fill: #43A047; }
.bars rect.against { fill: #E53935; }
.axis { display: flex; justify-content: space-between; font-size: 10px; color: #999; margin-top: 4px; }
.agents, .assumptions { list-style: none; padding: 0; margin: 0; display: flex; flex-direction: column; }
.agents button { width: 100%; display: flex; align-items: center; justify-content: space-between; gap: 8px; border: none; border-bottom: 1px solid #F2F2F2; background: none; padding: 5px 0; font: inherit; font-size: 12px; cursor: pointer; text-align: left; }
.agents button:hover .name { text-decoration: underline; }
.agents li.gap { border-top: 1px dashed #CCC; margin-top: 4px; padding-top: 2px; }
.name { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; min-width: 0; }
.assumptions li { display: flex; gap: 8px; align-items: baseline; font-size: 12px; padding: 4px 0; border-bottom: 1px solid #F2F2F2; }
.assumptions b { font-family: 'JetBrains Mono', monospace; font-size: 10px; border: 1px solid #000; padding: 0 4px; flex: none; }
.assumptions .txt { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.assumptions .n { color: #FF5722; font-size: 11px; }
.muted { color: #999; font-size: 12px; }
.actions { display: flex; gap: 8px; flex-wrap: wrap; }
.btn { font-family: 'JetBrains Mono', monospace; font-size: 11px; border: 1px solid #000; padding: 6px 10px; text-decoration: none; color: #000; background: #FFF; cursor: pointer; }
.btn:hover { background: #000; color: #FFF; }
.btn.dark { background: #000; color: #FFF; }
.btn.dark:hover { background: #FF5722; border-color: #FF5722; }
</style>
