<template>
  <section v-if="items.length" class="project-sims" aria-label="Simulations of this project">
    <span class="title">Simulations</span>
    <div class="rows">
      <div v-for="s in items" :key="s.simulation_id" class="row">
        <span class="id mono" :title="s.simulation_id">{{ s.simulation_id }}</span>
        <span class="state"><i class="dot" :class="tone(s)"></i>{{ s.runner_status || s.status }}<template v-if="s.total_rounds"> · R{{ s.current_round || 0 }}/{{ s.total_rounds }}</template></span>
        <span v-if="runCounts[s.simulation_id] > 1" class="runs" title="Earlier runs are kept; pick one from the run bar on the run page">{{ runCounts[s.simulation_id] }} runs kept</span>
        <button v-if="chains[s.simulation_id]?.blocks?.length" type="button" class="chain mono" title="Open the latest block"
                @click="openLatest(s.simulation_id)">
          <PhLinkSimple :size="12" weight="bold" /> {{ chains[s.simulation_id].blocks.length }} blocks · {{ chains[s.simulation_id].run.finalized_records }}/{{ chains[s.simulation_id].run.records }} on Solana
        </button>
        <span v-else class="chain none mono"><PhLinkSimple :size="12" weight="bold" /> no audit yet</span>
        <span class="links">
          <router-link :to="{ name: 'Simulation', params: { simulationId: s.simulation_id } }">Setup</router-link>
          <router-link v-if="hasRun(s)" :to="{ name: 'SimulationRun', params: { simulationId: s.simulation_id } }">Run</router-link>
          <router-link v-if="s.report_id" :to="{ name: 'Report', params: { reportId: s.report_id } }">Report</router-link>
          <router-link v-if="s.report_id" :to="{ name: 'Interaction', params: { reportId: s.report_id } }">Chat</router-link>
          <button v-if="chains[s.simulation_id]" type="button" class="chain-btn" @click="openAudit(s.simulation_id, { type: 'chain' })">Full chain <PhLinkSimple :size="12" weight="bold" /></button>
        </span>
      </div>
    </div>
  </section>
</template>

<script setup>
import { onMounted, reactive, ref, watch } from 'vue'
import { getSimulationHistory } from '../api/simulation'
import { peekChain, peekRuns } from '../api/audit'
import { openAudit } from '../composables/auditTrail'
import { PhLinkSimple } from '@phosphor-icons/vue'

// Existing simulations of a project, with their run and Solana audit status, so a
// project page leads back to its runs, reports and chains instead of only forward.
const props = defineProps({ projectId: { type: String, default: null } })
const emit = defineEmits(['latest'])
const items = ref([])
const chains = reactive({})
const runCounts = reactive({})

const hasRun = s => s.runner_status && s.runner_status !== 'idle'
const tone = s => ['running', 'starting', 'stopping'].includes(s.runner_status) ? 'live' : s.runner_status === 'failed' ? 'bad' : hasRun(s) ? 'done' : 'idle'

async function load () {
  if (!props.projectId || props.projectId === 'new') return
  try {
    const res = await getSimulationHistory(50)
    items.value = (res.data || []).filter(s => s.project_id === props.projectId)
    if (items.value.length) emit('latest', items.value[0].simulation_id)
    await Promise.all(items.value.map(async s => {
      chains[s.simulation_id] = await peekChain(s.simulation_id)
      runCounts[s.simulation_id] = (await peekRuns(s.simulation_id))?.length || 0
    }))
  } catch (e) { items.value = [] }
}
function openLatest (simulationId) {
  const blocks = chains[simulationId]?.blocks || []
  if (blocks.length) openAudit(simulationId, { type: 'chain', focus: blocks[blocks.length - 1].batch_id })
}

onMounted(load)
watch(() => props.projectId, load)
</script>

<style scoped>
.project-sims { flex: none; display: flex; gap: 16px; align-items: flex-start; padding: 10px 24px; border-bottom: 1px solid #EAEAEA; background: #FAFAFA; font-family: 'Space Grotesk', system-ui, sans-serif; }
.title { font-family: 'JetBrains Mono', monospace; font-size: 11px; font-weight: 800; letter-spacing: .06em; text-transform: uppercase; padding-top: 5px; flex: none; }
.rows { display: flex; flex-direction: column; gap: 6px; min-width: 0; flex: 1; }
.row { display: flex; align-items: center; gap: 14px; flex-wrap: wrap; font-size: 12px; }
.mono { font-family: 'JetBrains Mono', monospace; }
.id { font-weight: 700; }
.state { display: inline-flex; align-items: center; gap: 6px; color: #444; }
.runs { font-family: 'JetBrains Mono', monospace; font-size: 11px; color: #666; }
.dot { width: 8px; height: 8px; border-radius: 50%; background: #BDBDBD; }
.dot.done { background: #4CAF50; }
.dot.live { background: #FF5722; }
.dot.bad { background: #C62828; }
.chain { display: inline-flex; align-items: center; gap: 5px; font-size: 11px; border: 1px solid #000; background: #FFF; padding: 3px 8px; cursor: pointer; box-shadow: 2px 2px 0 #000; }
.chain:hover { border-color: #FF5722; box-shadow: 2px 2px 0 #FF5722; }
.chain.none { border: 1px dashed #BDBDBD; box-shadow: none; color: #999; cursor: default; }
.links { display: inline-flex; gap: 10px; margin-left: auto; }
.links a { color: #000; font-weight: 600; text-decoration: none; border-bottom: 1px solid #000; }
.links a:hover { color: #FF5722; border-color: #FF5722; }
.chain-btn { display: inline-flex; align-items: center; gap: 4px; border: none; border-bottom: 1px solid #000; background: none; padding: 0; font: inherit; font-weight: 600; cursor: pointer; }
.chain-btn:hover { color: #FF5722; border-color: #FF5722; }
@media (max-width: 720px) { .project-sims { padding: 10px 16px; flex-direction: column; gap: 6px; } .links { margin-left: 0; } }
</style>
