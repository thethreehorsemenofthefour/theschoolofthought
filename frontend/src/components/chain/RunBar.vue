<template>
  <section class="run-bar" :class="{ past: !runs.isCurrent.value }" aria-label="Run and audit chain">
    <!-- which run -->
    <div class="switcher" ref="switcherEl">
      <button type="button" class="run-btn" :aria-expanded="open" @click="open = !open">
        <i class="dot" :class="tone(selected)"></i>
        <span class="run-title">{{ selected ? runTitle(selected) : 'No runs yet' }}</span>
        <span v-if="selected" class="run-sub">{{ runSub(selected) }}</span>
        <span class="caret">▾</span>
      </button>
      <div v-if="open" class="menu" role="listbox">
        <div class="menu-head">Runs of this simulation</div>
        <button v-for="r in runs.runs.value" :key="r.id" type="button" class="menu-item" :class="{ on: selected && r.id === selected.id }"
                role="option" @click="choose(r)">
          <i class="dot" :class="tone(r)"></i>
          <span class="mi-main">
            <span class="mi-title">{{ runTitle(r) }}</span>
            <span class="mi-sub">{{ runSub(r) }}</span>
          </span>
          <span class="tag" :class="r.kind">{{ kindLabel(r) }}</span>
        </button>
        <p v-if="!runs.runs.value.length" class="menu-empty">No runs yet.</p>
      </div>
    </div>

    <!-- the chain of this run -->
    <div ref="stripEl" class="strip">
      <span v-if="!blocks.length" class="empty">{{ selected ? 'No blocks yet: each round closes into one block on Solana.' : '' }}</span>
      <template v-for="(b, i) in blocks" :key="b.batch_id">
        <span v-if="i > 0" class="link" aria-hidden="true"></span>
        <button type="button" class="blk" :class="[state(b), { hot: hasFocusedAgent(b), on: focus.batchId === b.batch_id }]"
                :title="`Block #${pad(b.index)} · ${b.label} · ${b.record_count} records · ${state(b)}`"
                @click="setFocus(simulationId, { batchId: focus.batchId === b.batch_id ? null : b.batch_id, eventId: null })">
          <span class="bh">{{ shortLabel(b) }}</span>
          <span class="bs" :style="{ background: stanceColor(b.avg_stance) }"></span>
        </button>
      </template>
      <span v-if="chain && chain.unbatched_records" class="link pending" aria-hidden="true"></span>
      <span v-if="chain && chain.unbatched_records" class="blk ghost" title="Records waiting for the round to close">…</span>
    </div>

    <!-- what is focused -->
    <div class="focus">
      <button v-if="focus.agentId" type="button" class="chip" title="Clear agent" @click="clearFocus(simulationId, ['agentId', 'eventId'])">
        ◉ {{ trail.agentName(focus.agentId) }} <b>×</b>
      </button>
      <button v-if="focusedBlock" type="button" class="chip" title="Clear block" @click="clearFocus(simulationId, ['batchId', 'eventId'])">
        ▣ {{ shortLabel(focusedBlock) }} <b>×</b>
      </button>
      <router-link v-if="hasReasoningCheck" class="rc-link" :to="{ name: 'ReasoningCheck', params: { simulationId } }"
                   title="Can the agents' stated reasoning be trusted? CoT reading vs. activations">Reasoning check</router-link>
      <button type="button" class="inspect" :class="{ on: inspector.open && inspector.simulationId === simulationId }" @click="toggleInspector">
        ⛓ {{ chain ? `${chain.run.finalized_records}/${chain.run.records}` : 'Chain' }}
      </button>
    </div>

    <p v-if="!runs.isCurrent.value" class="past-note">
      Viewing an earlier run: read-only.
      <button type="button" @click="choose(runs.runs.value.find(r => r.kind === 'current') || runs.runs.value[0])">Back to the current run</button>
    </p>
  </section>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  blockKind, blockRound, clearFocus, closeInspector, focusOf, inspector, openInspector, selectRun, setFocus, useAuditTrail
} from '../../composables/auditTrail'
import { peekReasoningCheck } from '../../api/audit'

// The one bar under the header on every simulation page: which run, its chain, and
// what is focused. Clicking a block focuses that round everywhere.
const props = defineProps({ simulationId: { type: String, required: true } })
// Shown only once experiments/cot_vs_interp has published results for this simulation
const hasReasoningCheck = ref(false)
watch(() => props.simulationId, async id => { hasReasoningCheck.value = !!(await peekReasoningCheck(id)) }, { immediate: true })
const route = useRoute()
const router = useRouter()
const trail = useAuditTrail(computed(() => props.simulationId))
const runs = trail.runs
const chain = trail.chain
const focus = computed(() => focusOf(props.simulationId))
const selected = runs.selected
const blocks = computed(() => chain.value?.blocks || [])
const focusedBlock = computed(() => blocks.value.find(b => b.batch_id === focus.value.batchId) || null)
const open = ref(false)
const switcherEl = ref(null)
const stripEl = ref(null)

const pad = n => String(n).padStart(3, '0')
function shortLabel (b) {
  const kind = blockKind(b)
  if (kind === 'round') return `R${blockRound(b)}`
  if (kind === 'interview') return 'Q&A'
  if (kind === 'closed') return 'End'
  return b.index === 0 ? 'Setup' : `#${pad(b.index)}`
}
const state = b => (b.state === 'finalized' ? 'finalized' : b.transactions.length ? 'sent' : 'pending')
function stanceColor (s) {
  if (typeof s !== 'number') return '#E0E0E0'
  return s >= 0.34 ? '#43A047' : s <= -0.34 ? '#E53935' : '#BDBDBD'
}
const hasFocusedAgent = b => !!focus.value.agentId &&
  (b.leaves || []).some(l => String(l.agent_id) === focus.value.agentId || String(l.subject) === focus.value.agentId)

function when (iso) {
  if (!iso) return ''
  const d = new Date(/[zZ]|[+-]\d\d:?\d\d$/.test(iso) ? iso : iso)
  return isNaN(d) ? '' : d.toLocaleString([], { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' })
}
const runTitle = r => (r.kind === 'current' ? `Current run · ${when(r.started_at)}` : `Run · ${when(r.started_at)}`)
function runSub (r) {
  const parts = [r.runner_status]
  if (r.total_rounds) parts.push(`${r.current_round ?? '?'}/${r.total_rounds} rounds`)
  if (r.total_actions_count != null) parts.push(`${r.total_actions_count} actions`)
  if (r.audit) parts.push(`${r.audit.finalized_records}/${r.audit.records} on Solana`)
  return parts.filter(Boolean).join(' · ')
}
const kindLabel = r => ({ current: 'current', archived: 'archived', audit_only: 'chain only' }[r.kind] || r.kind)
const tone = r => (!r ? 'idle' : ['running', 'starting', 'stopping'].includes(r.runner_status) ? 'live' : r.runner_status === 'failed' ? 'bad' : 'done')

function choose (r) {
  if (!r) return
  open.value = false
  selectRun(props.simulationId, r.id)
  const query = { ...route.query }
  if (r.kind === 'current') delete query.run
  else query.run = r.id
  router.replace({ query })
}
function toggleInspector () {
  if (inspector.open && inspector.simulationId === props.simulationId) closeInspector()
  else openInspector(props.simulationId)
}

// Restore the run from the URL (?run=<id>) once the list has loaded.
watch(() => runs.runs.value.length, n => {
  if (n && typeof route.query.run === 'string') selectRun(props.simulationId, route.query.run)
}, { immediate: true })
watch(() => blocks.value.length, async (n, before) => {
  if (n > (before || 0)) { await nextTick(); if (stripEl.value) stripEl.value.scrollLeft = stripEl.value.scrollWidth }
})
function onDocClick (e) { if (open.value && switcherEl.value && !switcherEl.value.contains(e.target)) open.value = false }
onMounted(() => document.addEventListener('click', onDocClick))
onBeforeUnmount(() => document.removeEventListener('click', onDocClick))
</script>

<style scoped>
.run-bar {
  flex: none; display: grid; grid-template-columns: auto minmax(0, 1fr) auto; align-items: center; gap: 14px;
  padding: 8px 24px; border-bottom: 1px solid #EAEAEA; background: #FAFAFA; font-family: 'Space Grotesk', system-ui, sans-serif;
  position: relative; z-index: 20;
}
.run-bar.past { background: #FFF8E6; }
.switcher { position: relative; }
.run-btn { display: grid; grid-template-columns: auto auto auto; grid-template-rows: auto auto; column-gap: 8px; align-items: center; text-align: left;
  border: 1px solid #000; background: #FFF; padding: 5px 10px; cursor: pointer; font: inherit; min-width: 230px; }
.run-btn .dot { grid-row: 1 / 3; }
.run-title { font-weight: 700; font-size: 12px; }
.run-sub { grid-column: 2; font-family: 'JetBrains Mono', monospace; font-size: 10px; color: #666; }
.caret { grid-column: 3; grid-row: 1 / 3; color: #999; }
.menu { position: absolute; top: calc(100% + 6px); left: 0; width: 360px; max-height: 60vh; overflow-y: auto; background: #FFF; border: 2px solid #000;
  box-shadow: 6px 6px 0 #000; z-index: 50; padding: 6px; }
.menu-head { font-family: 'JetBrains Mono', monospace; font-size: 10px; letter-spacing: .08em; text-transform: uppercase; color: #999; padding: 4px 6px 6px; }
.menu-item { width: 100%; display: flex; align-items: center; gap: 10px; border: none; background: #FFF; padding: 7px 6px; cursor: pointer; text-align: left; font: inherit; }
.menu-item:hover, .menu-item.on { background: #FFF3EE; }
.mi-main { flex: 1; min-width: 0; display: flex; flex-direction: column; }
.mi-title { font-size: 12px; font-weight: 600; }
.mi-sub { font-family: 'JetBrains Mono', monospace; font-size: 10px; color: #777; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.tag { font-family: 'JetBrains Mono', monospace; font-size: 9px; text-transform: uppercase; border: 1px solid #000; padding: 1px 5px; flex: none; }
.tag.current { background: #000; color: #FFF; }
.tag.audit_only { border-style: dashed; color: #888; border-color: #BBB; }
.menu-empty { font-size: 12px; color: #999; padding: 8px; }
.dot { width: 9px; height: 9px; border-radius: 50%; background: #BDBDBD; display: inline-block; flex: none; }
.dot.done { background: #4CAF50; }
.dot.live { background: #FF5722; animation: pulse 1.4s ease-in-out infinite; }
.dot.bad { background: #C62828; }

.strip { display: flex; align-items: center; overflow-x: auto; min-width: 0; padding: 4px 2px 6px; scrollbar-width: thin; }
.empty { font-size: 11px; color: #999; white-space: nowrap; }
.link { flex: none; width: 10px; border-top: 2px solid #000; }
.link.pending { border-top-style: dashed; border-color: #BDBDBD; }
.blk { flex: none; display: flex; flex-direction: column; align-items: stretch; gap: 3px; width: 44px; padding: 4px 4px 3px; border: 2px solid #000; background: #FFF;
  font: inherit; cursor: pointer; box-shadow: 2px 2px 0 #000; transition: transform .1s ease, opacity .15s ease; }
.blk.pending { border-style: dashed; box-shadow: 2px 2px 0 #BDBDBD; }
.blk.sent { border-color: #FF9800; }
.blk:hover { transform: translateY(-1px); border-color: #FF5722; }
.blk.on { background: #000; color: #FFF; box-shadow: 2px 2px 0 #FF5722; }
.blk.hot { box-shadow: 0 0 0 2px #FF5722, 2px 2px 0 #000; }
.blk.ghost { border-style: dashed; border-color: #BDBDBD; color: #999; box-shadow: none; cursor: default; text-align: center; }
.bh { font-family: 'JetBrains Mono', monospace; font-size: 10px; font-weight: 800; text-align: center; }
.bs { height: 3px; display: block; }

.focus { display: flex; align-items: center; gap: 6px; }
.chip { border: 1px solid #FF5722; background: #FFF3EE; color: #000; padding: 4px 8px; font: inherit; font-size: 11px; cursor: pointer; white-space: nowrap; max-width: 200px; overflow: hidden; text-overflow: ellipsis; }
.chip b { color: #FF5722; margin-left: 4px; }
.rc-link { border: 1px solid #000; background: #FFF; color: #000; padding: 6px 10px; font-family: 'JetBrains Mono', monospace; font-size: 11px; font-weight: 700; text-decoration: none; white-space: nowrap; }
.rc-link:hover { background: #000; color: #FFF; }
.inspect { border: 1px solid #000; background: #000; color: #FFF; padding: 6px 10px; font-family: 'JetBrains Mono', monospace; font-size: 11px; font-weight: 700; cursor: pointer; white-space: nowrap; }
.inspect.on, .inspect:hover { background: #FF5722; border-color: #FF5722; }
.past-note { grid-column: 1 / -1; margin: 0; font-size: 12px; color: #6B5300; }
.past-note button { border: none; background: none; text-decoration: underline; cursor: pointer; font: inherit; color: #000; font-weight: 600; }
@keyframes pulse { 50% { opacity: .35; } }
@media (prefers-reduced-motion: reduce) { .dot.live { animation: none; } .blk { transition: none; } }
@media (max-width: 900px) { .run-bar { grid-template-columns: minmax(0, 1fr); padding: 8px 16px; } .run-btn { min-width: 0; width: 100%; } }
</style>
