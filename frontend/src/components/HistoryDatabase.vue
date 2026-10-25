<template>
  <section class="history" aria-labelledby="history-title">
    <div class="head">
      <h2 id="history-title" class="title">History</h2>
      <span v-if="items.length" class="count">{{ items.length }}</span>
      <span class="spacer"></span>
      <button v-if="items.length > PAGE" type="button" class="link-btn" @click="showAll = !showAll">
        {{ showAll ? 'Show fewer' : `Show all ${items.length}` }}
      </button>
    </div>

    <div v-if="loading && !items.length" class="grid" aria-busy="true">
      <div v-for="i in 3" :key="i" class="card skeleton-card">
        <span class="skeleton" style="width: 40%; height: 22px"></span>
        <span class="skeleton" style="width: 85%; height: 18px"></span>
        <span class="skeleton" style="width: 70%; height: 14px"></span>
      </div>
    </div>

    <p v-else-if="error && !items.length" class="empty">
      <PhWarningCircle :size="18" />History is unavailable: {{ error }}
    </p>

    <div v-else-if="!items.length" class="empty-state">
      <PhClock :size="22" />
      <p>Nothing here yet. Every brief, project and run appears here as soon as it starts.</p>
    </div>

    <ul v-else class="grid">
      <li v-for="(it, i) in shown" :key="keyOf(it)" class="card" :class="stage(it).tone" :style="{ '--i': i }">
        <button type="button" class="card-main" @click="open(it, primary(it))">
          <span class="pill" :class="stage(it).tone">
            <component :is="stage(it).icon" :size="14" :class="{ spin: stage(it).tone === 'live' && stage(it).icon === PhCircleNotch }" />
            {{ stage(it).label }}
          </span>
          <span class="card-title">{{ titleOf(it) }}</span>
          <span class="card-desc">{{ descOf(it) }}</span>
          <span v-if="progressOf(it) !== null" class="bar" aria-hidden="true">
            <span class="bar-fill" :style="{ transform: `scaleX(${progressOf(it)})` }"></span>
          </span>
          <span class="card-foot">
            <span class="when">{{ when(it.sort_at || it.created_at) }}</span>
            <span class="kind">{{ kindLabel(it) }}</span>
          </span>
        </button>
        <div class="actions">
          <button v-for="a in actions(it)" :key="a.id" type="button" class="action" :disabled="a.disabled"
                  :title="a.label" @click="open(it, a.id)">
            <component :is="a.icon" :size="15" />
            <span>{{ a.label }}</span>
          </button>
        </div>
      </li>
    </ul>
  </section>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import {
  PhArrowRight, PhChartBar, PhCheckCircle, PhCircleNotch, PhClock, PhFileText, PhGraph, PhLinkSimple,
  PhPlayCircle, PhStop, PhUsers, PhWarningCircle
} from '@phosphor-icons/vue'
import { getHistory } from '../api/history'

const router = useRouter()
const PAGE = 8
const items = ref([])
const loading = ref(true)
const error = ref('')
const showAll = ref(false)
let timer = null

const shown = computed(() => (showAll.value ? items.value : items.value.slice(0, PAGE)))

async function load () {
  try {
    items.value = (await getHistory()).data || []
    error.value = ''
  } catch (e) {
    error.value = e.message || 'request failed'
  } finally {
    loading.value = false
  }
}

const keyOf = it => `${it.kind}:${it.research_id || it.simulation_id || it.project_id}`

function titleOf (it) {
  if (it.kind === 'research') return it.title || 'Researching a decision'
  return it.title || firstSentence(it.simulation_requirement) || 'Untitled decision'
}
function descOf (it) {
  if (it.kind === 'research') return it.prompt || ''
  return it.simulation_requirement || ''
}
const firstSentence = text => String(text || '').split(/(?<=[.?!])\s/)[0].slice(0, 90)

function stage (it) {
  if (it.kind === 'research') {
    if (it.status === 'running') return { label: 'Researching', icon: PhCircleNotch, tone: 'live' }
    if (it.status === 'completed') return { label: 'Brief ready', icon: PhFileText, tone: 'ready' }
    return { label: it.status === 'interrupted' ? 'Research interrupted' : 'Research failed', icon: PhWarningCircle, tone: 'bad' }
  }
  if (it.kind === 'project') {
    if (it.status === 'failed') return { label: 'Graph failed', icon: PhWarningCircle, tone: 'bad' }
    if (it.status === 'graph_completed') return { label: 'Graph ready', icon: PhGraph, tone: 'ready' }
    return { label: 'Building graph', icon: PhCircleNotch, tone: 'live' }
  }
  const status = it.runner_status
  const round = it.total_rounds ? ` · ${it.current_round || 0}/${it.total_rounds}` : ''
  if (it.report_id) return { label: 'Report ready', icon: PhChartBar, tone: 'done' }
  if (status === 'running' || status === 'starting') return { label: `Running${round}`, icon: PhCircleNotch, tone: 'live' }
  if (status === 'completed') return { label: `Run complete${round}`, icon: PhCheckCircle, tone: 'done' }
  if (status === 'stopped' || status === 'failed') return { label: `Stopped${round}`, icon: PhStop, tone: 'muted' }
  if (it.status === 'ready' || it.config_generated) return { label: 'Ready to run', icon: PhPlayCircle, tone: 'ready' }
  return { label: 'Setting up agents', icon: PhUsers, tone: 'live' }
}
function progressOf (it) {
  if (it.kind === 'research' && it.status === 'running') return Math.min(1, (it.progress || 0) / 100)
  if (it.kind === 'simulation' && it.total_rounds && it.current_round) return Math.min(1, it.current_round / it.total_rounds)
  return null
}
const kindLabel = it => ({ research: 'Brief', project: 'Project', simulation: 'Simulation' }[it.kind])

function actions (it) {
  if (it.kind === 'research') {
    return [{ id: 'brief', label: it.status === 'completed' ? 'Open brief' : 'Open', icon: PhFileText }]
  }
  if (it.kind === 'project') return [{ id: 'graph', label: 'Open project', icon: PhGraph }]
  const ran = it.runner_status && it.runner_status !== 'idle'
  return [
    { id: ran ? 'run' : 'setup', label: 'Agents', icon: PhUsers },
    { id: 'report', label: 'Report', icon: PhChartBar, disabled: !it.report_id },
    { id: 'chain', label: 'Chain', icon: PhLinkSimple, disabled: !ran }
  ]
}
function primary (it) {
  if (it.kind === 'research') return 'brief'
  if (it.kind === 'project') return 'graph'
  if (it.report_id) return 'report'
  return it.runner_status && it.runner_status !== 'idle' ? 'run' : 'setup'
}
function open (it, action) {
  const sim = it.simulation_id
  const to = {
    brief: { path: '/', query: { brief: it.research_id } },
    graph: { name: 'Process', params: { projectId: it.project_id } },
    setup: { name: 'Simulation', params: { simulationId: sim } },
    run: { name: 'SimulationRun', params: { simulationId: sim } },
    report: { name: 'Report', params: { reportId: it.report_id } },
    chain: { name: 'Chain', params: { simulationId: sim } }
  }[action]
  if (to) router.push(to)
}

function when (iso) {
  if (!iso) return ''
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return ''
  const mins = Math.round((Date.now() - d.getTime()) / 60000)
  if (mins < 1) return 'just now'
  if (mins < 60) return `${mins} min ago`
  if (mins < 24 * 60) return `${Math.round(mins / 60)} h ago`
  return d.toLocaleDateString(undefined, { day: 'numeric', month: 'short' }) + ', ' +
    d.toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' })
}

onMounted(() => {
  load()
  timer = setInterval(() => { if (!document.hidden) load() }, 8000)
})
onBeforeUnmount(() => clearInterval(timer))
</script>

<style scoped>
.history {
  --ink: #161616; --ink-2: #3D3D3D; --muted: #6B6B6B; --faint: #A3A3A3;
  --line: #E8E8E8; --line-2: #D7D7D7; --wash: #F2F2F2; --surface: #FFFFFF; --bg: #FAFAFA;
  --accent: #D4531F; --accent-ink: #A9400F; --accent-soft: #FBEEE7; --danger: #B42318;
  --ease: cubic-bezier(0.16, 1, 0.3, 1);
  max-width: 1320px; margin: 0 auto; padding: 32px 40px 24px;
  font-family: 'Space Grotesk', system-ui, sans-serif; color: var(--ink);
}
.head { display: flex; align-items: baseline; gap: 10px; margin-bottom: 18px; }
.title { font: 500 24px/1.2 'Space Grotesk', sans-serif; letter-spacing: -0.02em; }
.count { font: 500 12px 'JetBrains Mono', monospace; color: var(--muted); }
.spacer { flex: 1; }
.link-btn { border: 0; background: none; cursor: pointer; font: 500 13.5px 'Space Grotesk', sans-serif; color: var(--ink); text-decoration: underline; text-underline-offset: 3px; text-decoration-color: var(--line-2); }
.link-btn:hover { text-decoration-color: var(--ink); }

.grid { list-style: none; display: grid; grid-template-columns: repeat(auto-fill, minmax(280px, 1fr)); gap: 12px; }
.card {
  display: flex; flex-direction: column; border-radius: 14px; background: var(--surface); border: 1px solid var(--line);
  overflow: hidden; transition: border-color 0.2s, transform 0.35s var(--ease), box-shadow 0.35s var(--ease);
  animation: rise 0.6s var(--ease) both; animation-delay: calc(var(--i, 0) * 40ms);
}
.card:hover { border-color: var(--line-2); transform: translateY(-2px); box-shadow: 0 14px 30px -22px rgba(22, 22, 22, 0.35); }
.card-main {
  display: flex; flex-direction: column; gap: 8px; align-items: flex-start; text-align: left;
  padding: 16px 16px 12px; border: 0; background: none; cursor: pointer; font: inherit; color: inherit; flex: 1;
}
.pill {
  display: inline-flex; align-items: center; gap: 6px; padding: 4px 8px; border-radius: 7px;
  font: 500 11.5px 'JetBrains Mono', monospace; background: var(--wash); color: var(--ink-2);
}
.pill.live { background: var(--accent-soft); color: var(--accent-ink); }
.pill.ready { background: var(--ink); color: #FAFAFA; }
.pill.done { background: var(--wash); color: var(--ink); }
.pill.bad { background: #FDF3F2; color: var(--danger); }
.card-title { font: 600 15.5px/1.3 'Space Grotesk', sans-serif; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
.card-desc { font-size: 13.5px; line-height: 1.5; color: var(--muted); display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
.bar { width: 100%; height: 3px; border-radius: 2px; background: var(--line); overflow: hidden; margin-top: 2px; }
.bar-fill { display: block; height: 100%; background: var(--accent); transform-origin: left; transition: transform 0.6s var(--ease); }
.card-foot { display: flex; justify-content: space-between; width: 100%; margin-top: auto; padding-top: 6px; font: 12px 'JetBrains Mono', monospace; color: var(--faint); }
.actions { display: flex; border-top: 1px solid var(--line); }
.action {
  flex: 1; display: inline-flex; align-items: center; justify-content: center; gap: 6px; padding: 9px 6px;
  border: 0; background: none; cursor: pointer; font: 500 12.5px 'Space Grotesk', sans-serif; color: var(--ink-2);
  transition: background 0.2s, color 0.2s;
}
.action + .action { border-left: 1px solid var(--line); }
.action:hover:not(:disabled) { background: var(--wash); color: var(--ink); }
.action:disabled { color: var(--faint); cursor: not-allowed; }
button:focus-visible { outline: 2px solid var(--accent); outline-offset: -2px; }
.spin { animation: spin 1.1s linear infinite; }

.empty, .empty-state { display: flex; align-items: center; gap: 10px; color: var(--muted); font-size: 14px; }
.empty-state { padding: 28px; border: 1px dashed var(--line-2); border-radius: 14px; justify-content: center; }
.skeleton-card { padding: 16px; gap: 10px; }
.skeleton { display: block; border-radius: 6px; background: linear-gradient(90deg, #EDEDED 0%, #F6F6F6 50%, #EDEDED 100%); background-size: 200% 100%; animation: shimmer 1.4s linear infinite; }

@keyframes rise { from { opacity: 0; transform: translateY(8px); } to { opacity: 1; transform: none; } }
@keyframes spin { to { transform: rotate(360deg); } }
@keyframes shimmer { from { background-position: 200% 0; } to { background-position: -200% 0; } }
@media (prefers-reduced-motion: reduce) { .card, .spin, .skeleton { animation: none; } }
@media (max-width: 640px) { .history { padding: 24px 16px; } .action span { display: none; } }
</style>
