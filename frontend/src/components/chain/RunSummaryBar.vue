<template>
  <section v-if="visible" class="run-bar" :class="tone">
    <div class="state">
      <i class="dot" :class="tone"></i>
      <div class="text">
        <strong>{{ headline }}</strong>
        <span class="sub">{{ detail }}</span>
      </div>
    </div>
    <div class="actions">
      <button v-if="chain && chain.blocks.length" type="button" class="btn ghost"
              @click="openAudit(simulationId, { type: 'chain', focus: chain.blocks[chain.blocks.length - 1].batch_id })">
        Latest block #{{ String(chain.blocks.length - 1).padStart(3, '0') }}
      </button>
      <button v-if="chain" type="button" class="btn ghost" @click="openAudit(simulationId, { type: 'chain' })">Full chain ⛓</button>
      <router-link class="btn primary" :to="{ name: 'SimulationRun', params: { simulationId } }">View run →</router-link>
    </div>
  </section>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { getRunStatus } from '../../api/simulation'
import { openAudit, useAuditTrail } from '../../composables/auditTrail'

// "This simulation already has a run" bar for Step 2 and other non-run pages.
// It never starts or stops anything; it links to the run and its chain.
const props = defineProps({ simulationId: { type: String, required: true } })
const status = ref(null)
const trail = useAuditTrail(computed(() => props.simulationId))
const chain = trail.chain
let timer = null

async function load () {
  try {
    const res = await getRunStatus(props.simulationId)
    status.value = res.success ? res.data : null
  } catch (e) { status.value = null }
}

const state = computed(() => status.value?.runner_status || 'idle')
const visible = computed(() => state.value !== 'idle')
const tone = computed(() => ['running', 'starting', 'stopping', 'paused'].includes(state.value) ? 'live' : state.value === 'failed' ? 'bad' : 'done')
const headline = computed(() => ({
  running: 'A run is in progress', starting: 'A run is starting', stopping: 'The run is finishing',
  paused: 'The run is paused', completed: 'This simulation has a finished run', stopped: 'This simulation has a stopped run',
  failed: 'The last run failed'
}[state.value] || `Run status: ${state.value}`))
const detail = computed(() => {
  const s = status.value || {}
  const parts = [`round ${s.current_round || 0}/${s.total_rounds || '?'}`, `${s.total_actions_count || 0} actions`]
  const run = chain.value?.run
  if (run) parts.push(`${chain.value.blocks.length} blocks · ${run.finalized_records}/${run.records} records finalized on Solana`)
  return parts.join(' · ')
})

onMounted(() => { load(); timer = setInterval(() => { if (!document.hidden) load() }, 5000) })
onBeforeUnmount(() => clearInterval(timer))
watch(() => props.simulationId, load)
</script>

<style scoped>
.run-bar {
  flex: none; display: flex; align-items: center; justify-content: space-between; gap: 16px; flex-wrap: wrap;
  padding: 10px 24px; border-bottom: 1px solid #EAEAEA; background: #FAFAFA; font-family: 'Space Grotesk', system-ui, sans-serif;
}
.run-bar.live { background: #FFF6F2; border-bottom-color: #FFD3C2; }
.state { display: flex; align-items: center; gap: 10px; min-width: 0; }
.text { display: flex; flex-direction: column; min-width: 0; }
.text strong { font-size: 13px; }
.sub { font-family: 'JetBrains Mono', monospace; font-size: 11px; color: #666; }
.dot { width: 9px; height: 9px; border-radius: 50%; background: #4CAF50; flex: none; }
.dot.live { background: #FF5722; animation: pulse 1.4s ease-in-out infinite; }
.dot.bad { background: #C62828; }
.actions { display: flex; gap: 8px; flex-wrap: wrap; }
.btn { font-family: 'JetBrains Mono', monospace; font-size: 11px; border: 1px solid #000; padding: 6px 10px; text-decoration: none; color: #000; background: #FFF; cursor: pointer; }
.btn.primary { background: #000; color: #FFF; }
.btn:hover { background: #FF5722; border-color: #FF5722; color: #FFF; }
@keyframes pulse { 50% { opacity: .35; } }
@media (prefers-reduced-motion: reduce) { .dot.live { animation: none; } }
@media (max-width: 720px) { .run-bar { padding: 10px 16px; } }
</style>
