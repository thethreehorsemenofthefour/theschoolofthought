<template>
  <section class="run-bar" :class="{ past: !runs.isCurrent.value }" aria-label="Run and audit chain">
    <!-- which run -->
    <div class="switcher" ref="switcherEl">
      <button type="button" class="run-btn" :aria-expanded="open" :title="selected ? `${statusWord(selected)}\n${tokenBreakdown(selected)}` : ''" @click="open = !open">
        <i class="dot" :class="tone(selected)"></i>
        <span class="run-title">{{ selected ? runTitle(selected) : 'No runs yet' }}</span>
        <span v-if="selected" class="run-sub">{{ runSub(selected) }}</span>
        <PhCaretDown class="caret" :size="12" />
      </button>
      <div v-if="open" class="menu" role="listbox" aria-label="Runs">
        <button v-for="r in runs.runs.value" :key="r.id" type="button" class="menu-item" :class="[r.kind, { on: selected && r.id === selected.id }]"
                role="option" :aria-selected="selected && r.id === selected.id" :title="statusWord(r)" @click="choose(r)">
          <i class="dot" :class="tone(r)"></i>
          <span class="mi-title">{{ runTitle(r) }}</span>
          <span class="mi-sub">{{ runSub(r) }}</span>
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
          {{ shortLabel(b) }}
        </button>
      </template>
      <span v-if="chain && chain.unbatched_records" class="link pending" aria-hidden="true"></span>
      <span v-if="chain && chain.unbatched_records" class="blk ghost" title="Records waiting for the round to close">+{{ chain.unbatched_records }}</span>
    </div>

    <!-- what is focused -->
    <div class="focus">
      <button v-if="focus.agentId" type="button" class="chip" title="Clear agent" @click="clearFocus(simulationId, ['agentId', 'eventId'])">
        <PhUserFocus :size="13" /><span class="nm">{{ trail.agentName(focus.agentId) }}</span><PhX class="x" :size="10" weight="bold" />
      </button>
      <button v-if="focusedBlock" type="button" class="chip" title="Clear block" @click="clearFocus(simulationId, ['batchId', 'eventId'])">
        <PhCube :size="13" /><span class="nm">{{ shortLabel(focusedBlock) }}</span><PhX class="x" :size="10" weight="bold" />
      </button>
      <button type="button" class="inspect" :class="{ on: inspector.open && inspector.simulationId === simulationId }"
              aria-label="Open the chain" title="Open the chain" @click="toggleInspector">
        <PhLinkSimple :size="15" weight="bold" />
      </button>
    </div>

    <p v-if="!runs.isCurrent.value" class="past-note">
      Earlier run, read-only.
      <button type="button" @click="choose(runs.runs.value.find(r => r.kind === 'current') || runs.runs.value[0])">Back to the latest</button>
    </p>
  </section>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { PhCaretDown, PhCube, PhLinkSimple, PhUserFocus, PhX } from '@phosphor-icons/vue'
import {
  blockKind, blockRound, clearFocus, closeInspector, focusOf, inspector, openInspector, selectRun, setFocus, useAuditTrail
} from '../../composables/auditTrail'

// The one bar under the header on every simulation page: which run, its chain, and
// what is focused. Clicking a block focuses that round everywhere.
const props = defineProps({ simulationId: { type: String, required: true } })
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
const hasFocusedAgent = b => !!focus.value.agentId &&
  (b.leaves || []).some(l => String(l.agent_id) === focus.value.agentId || String(l.subject) === focus.value.agentId)

function when (iso) {
  if (!iso) return ''
  const d = new Date(/[zZ]|[+-]\d\d:?\d\d$/.test(iso) ? iso : iso)
  return isNaN(d) ? '' : d.toLocaleString([], { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' })
}
// Runs are numbered in the order they started: Run 1 is the first
const runNumber = r => {
  const ordered = [...runs.runs.value].sort((a, b) => String(a.started_at || '').localeCompare(String(b.started_at || '')))
  return ordered.findIndex(x => x.id === r.id) + 1
}
const runTitle = r => `Run ${runNumber(r)} · ${when(r.started_at)}`
function runSub (r) {
  const parts = []
  if (r.total_rounds) parts.push(`R${r.current_round ?? 0}/${r.total_rounds}`)
  if (r.total_actions_count != null) parts.push(`${r.total_actions_count} actions`)
  if (r.tokens?.total) parts.push(`${tokenCount(r.tokens.total)} tokens`)
  return parts.join(' · ') || (r.kind === 'audit_only' ? 'chain only' : '')
}
const statusWord = r => {
  const status = { running: 'Running', starting: 'Starting', stopping: 'Stopping', completed: 'Completed', stopped: 'Stopped', failed: 'Failed' }[r?.runner_status] || 'Idle'
  return r?.kind === 'audit_only' ? `${status} · only the chain was kept` : status
}
// Exact model tokens the gateway logged during the run (shown once there are any)
const tokenCount = n => (n >= 1e6 ? `${(n / 1e6).toFixed(2)}M` : n >= 1e3 ? `${Math.round(n / 1e3)}k` : String(n))
const KIND_NAMES = { agents: 'agents', knowledge_graph: 'knowledge graph', annotator: 'annotator', structured: 'report/config', text: 'other' }
function tokenBreakdown (r) {
  const t = r?.tokens
  if (!t?.total) return ''
  const kinds = Object.entries(t.by_kind || {}).sort((a, b) => b[1] - a[1])
    .map(([k, n]) => `${KIND_NAMES[k] || k} ${tokenCount(n)}`).join(' · ')
  return `${t.calls} model calls · ${tokenCount(t.prompt)} in, ${tokenCount(t.completion)} out\n${kinds}`
}
const tone = r => {
  if (!r) return 'idle'
  if (['running', 'starting', 'stopping'].includes(r.runner_status)) return 'live'
  if (r.runner_status === 'failed') return 'bad'
  return r.runner_status === 'completed' ? 'done' : 'stopped'
}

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
  --ink: #161616; --muted: #6B6B6B; --faint: #A3A3A3; --line: #E8E8E8; --line-2: #D7D7D7; --accent: #D4531F;
  --ok: #2F7D4F; --sent: #B7791F; --bad: #B42318;
  flex: none; display: grid; grid-template-columns: auto minmax(0, 1fr) auto; align-items: center; gap: 12px;
  height: 52px; padding: 0 20px; border-bottom: 1px solid var(--line); background: #FAFAFA;
  font-family: 'Space Grotesk', system-ui, sans-serif; position: relative; z-index: 20;
}
.run-bar.past { background: #FFF8EC; height: auto; min-height: 52px; padding-top: 6px; padding-bottom: 6px; }
.switcher { position: relative; }
.run-btn {
  display: grid; grid-template-columns: auto auto auto; grid-template-rows: auto auto; column-gap: 8px; align-items: center;
  height: 36px; padding: 0 10px; border: 1px solid var(--line-2); border-radius: 8px; background: #FFF; cursor: pointer; font: inherit; text-align: left;
  transition: border-color 0.2s;
}
.run-btn:hover { border-color: var(--ink); }
.run-btn .dot { grid-row: 1 / 3; }
.run-title { font-weight: 600; font-size: 12.5px; line-height: 1.2; color: var(--ink); white-space: nowrap; }
.run-sub { grid-column: 2; font: 10.5px/1.2 'JetBrains Mono', monospace; color: var(--muted); white-space: nowrap; }
.caret { grid-column: 3; grid-row: 1 / 3; color: var(--faint); }
.menu {
  position: absolute; top: calc(100% + 6px); left: 0; width: 300px; max-height: 60vh; overflow-y: auto; padding: 6px;
  background: #FFF; border: 1px solid var(--line-2); border-radius: 10px; box-shadow: 0 16px 36px -18px rgba(22, 22, 22, 0.35); z-index: 50;
}
.menu-item {
  width: 100%; display: grid; grid-template-columns: auto 1fr; grid-template-rows: auto auto; column-gap: 10px; align-items: center;
  border: 0; border-radius: 7px; background: none; padding: 7px 8px; cursor: pointer; text-align: left; font: inherit;
}
.menu-item .dot { grid-row: 1 / 3; }
.menu-item:hover { background: #F4F4F4; }
.menu-item.on { background: #F1F1F1; box-shadow: inset 2px 0 0 var(--ink); }
.menu-item.audit_only { opacity: 0.6; }
.mi-title { font-size: 12.5px; font-weight: 600; color: var(--ink); }
.mi-sub { grid-column: 2; font: 10.5px 'JetBrains Mono', monospace; color: var(--muted); }
.menu-empty { font-size: 12px; color: var(--faint); padding: 8px; }
.dot { width: 8px; height: 8px; border-radius: 50%; background: var(--faint); display: inline-block; flex: none; }
.dot.done { background: var(--ok); }
.dot.stopped { background: var(--faint); }
.dot.live { background: var(--accent); animation: pulse 1.4s ease-in-out infinite; }
.dot.bad { background: var(--bad); }

/* the chain: one tile per block, state by colour (finalized green, sent amber, pending dashed grey) */
.strip { display: flex; align-items: center; height: 36px; overflow-x: auto; overflow-y: hidden; min-width: 0; scrollbar-width: thin; }
.empty { font-size: 11.5px; color: var(--faint); white-space: nowrap; }
.link { flex: none; width: 8px; height: 1px; background: var(--line-2); }
.link.pending { background: none; border-top: 1px dashed var(--line-2); }
.blk {
  flex: none; height: 30px; min-width: 40px; padding: 0 8px; display: inline-flex; align-items: center; justify-content: center;
  border: 1px solid var(--line-2); border-left: 3px solid var(--ok); border-radius: 6px; background: #FFF; color: var(--ink);
  font: 600 11px 'JetBrains Mono', monospace; cursor: pointer; transition: border-color 0.15s, background 0.15s, transform 0.15s;
}
.blk.sent { border-left-color: var(--sent); }
.blk.pending { border-style: dashed; border-left: 3px dashed var(--faint); color: var(--muted); }
.blk:hover { transform: translateY(-1px); border-color: var(--ink); }
.blk.on { background: var(--ink); color: #FFF; border-color: var(--ink); }
.blk.hot { box-shadow: 0 0 0 2px var(--accent); }
.blk.ghost { border-style: dashed; border-left-width: 1px; color: var(--faint); cursor: default; }

.focus { display: flex; align-items: center; gap: 6px; height: 36px; }
.chip {
  display: inline-flex; align-items: center; gap: 5px; height: 30px; padding: 0 9px; max-width: 200px; white-space: nowrap; cursor: pointer;
  border: 1px solid var(--line-2); border-radius: 7px; background: #FFF; color: var(--ink); font: 500 12px 'Space Grotesk', sans-serif;
  box-shadow: inset 2px 0 0 var(--accent);
}
.chip svg { flex: none; }
.chip .nm { min-width: 0; overflow: hidden; text-overflow: ellipsis; }
.chip .x { color: var(--muted); margin-left: 2px; }
.chip:hover { border-color: var(--ink); }
.inspect {
  display: inline-flex; align-items: center; justify-content: center; width: 36px; height: 36px; border-radius: 8px;
  border: 1px solid var(--ink); background: var(--ink); color: #FFF; cursor: pointer; transition: background 0.2s, border-color 0.2s;
}
.inspect.on, .inspect:hover { background: var(--accent); border-color: var(--accent); }
button:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
.past-note { grid-column: 1 / -1; margin: 0; font-size: 12px; color: #6B5300; }
.past-note button { border: none; background: none; text-decoration: underline; cursor: pointer; font: inherit; color: var(--ink); font-weight: 600; }
@keyframes pulse { 50% { opacity: .35; } }
@media (prefers-reduced-motion: reduce) { .dot.live { animation: none; } .blk { transition: none; } }
@media (max-width: 900px) { .run-bar { grid-template-columns: minmax(0, 1fr); height: auto; padding: 8px 16px; } }
</style>
