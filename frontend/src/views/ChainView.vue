<template>
  <div class="chain-page">
    <header class="topbar">
      <router-link to="/" class="brand"><BrandMark /> <span>/ AUDIT CHAIN</span></router-link>
      <div class="controls">
        <label class="field">
          <span>Simulation</span>
          <select v-model="simulationId" @change="onSimulationChange">
            <option v-if="!simulations.length" value="">No audit trails yet</option>
            <option v-for="s in simulations" :key="s.simulation_id" :value="s.simulation_id">{{ s.simulation_id }}{{ s.source === 'testing app' ? ' · testing app' : '' }}</option>
          </select>
        </label>
        <label class="field">
          <span>Run</span>
          <select v-model="runId" @change="loadChain(true)">
            <option v-for="r in runs" :key="r.run_id" :value="r.run_id">{{ r.run_id.slice(0, 8) }} · {{ r.status }}</option>
          </select>
        </label>
        <label class="live"><input v-model="live" type="checkbox"> Live</label>
        <button class="btn" @click="refreshAll">Refresh</button>
        <router-link v-if="simulationId && !simulationId.startsWith('test-') && !simulationId.startsWith('demo-')" class="btn"
                     :to="{ name: 'SimulationRun', params: { simulationId } }"><PhArrowLeft :size="13" />Back to run</router-link>
      </div>
    </header>

    <main v-if="error" class="notice error">{{ error }}</main>

    <main v-else-if="!simulations.length && loaded" class="notice">
      <h2>No audit trails yet</h2>
      <p>Run a simulation with auditing on, or create demo data from the backend folder:</p>
      <code class="cmd">python scripts/seed_audit_demo.py</code>
    </main>

    <main v-else-if="chain" class="content">
      <!-- summary -->
      <section class="summary">
        <div class="tile">
          <span class="k">Run status</span>
          <span class="v"><span class="dot" :class="runDot"></span>{{ humanStatus(chain.run.status) }}</span>
        </div>
        <div class="tile"><span class="k">Records</span><span class="v">{{ chain.run.records }}</span></div>
        <div class="tile">
          <span class="k">Finalized on Solana</span>
          <span class="v">{{ chain.run.finalized_records }} <small>/ {{ chain.run.records }}</small></span>
          <span class="meter"><span :style="{ width: pct(chain.run.finalized_records, chain.run.records) }"></span></span>
        </div>
        <div class="tile"><span class="k">Blocks</span><span class="v">{{ chain.blocks.length }}</span></div>
        <div class="tile"><span class="k">Transactions</span><span class="v">{{ chain.run.transactions }}</span></div>
        <div class="tile signer">
          <span class="k">Signer</span>
          <a v-if="chain.signer_url && chain.run.signer !== 'none'" :href="chain.signer_url" target="_blank" rel="noopener">{{ short(chain.run.signer) }} <PhArrowUpRight :size="12" /></a>
          <code v-else-if="chain.run.signer && chain.run.signer !== 'none'" class="v signer-key" :title="chain.run.signer">{{ short(chain.run.signer) }}</code>
          <span v-else class="v muted">not published</span>
        </div>
      </section>

      <!-- what the run is deciding, anchored in the setup block -->
      <section v-if="setupQuestion || Object.keys(setupAssumptions).length" class="decision">
        <div class="decision-q">
          <span class="k">Decision under test</span>
          <p>{{ setupQuestion || 'No question recorded' }}</p>
        </div>
        <ul v-if="Object.keys(setupAssumptions).length" class="decision-a">
          <li v-for="(text, id) in setupAssumptions" :key="id"><span class="assumption">{{ id }}</span>{{ text }}</li>
        </ul>
      </section>

      <!-- the chain -->
      <section class="strip">
        <div class="strip-head">
          <h2>Chain</h2>
          <p class="hint">Each block is one batch of records, closed at the end of a round and anchored by its Merkle root.</p>
          <div class="legend">
            <span><i class="dot finalized"></i>finalized</span>
            <span><i class="dot sent"></i>sent, waiting</span>
            <span><i class="dot pending"></i>not on chain yet</span>
          </div>
        </div>
        <div ref="stripEl" class="blocks">
          <template v-for="(b, i) in chain.blocks" :key="b.batch_id">
            <div v-if="i > 0" class="link" aria-hidden="true"><span></span></div>
            <button class="block" :class="[blockState(b), { selected: b.batch_id === selectedBatch }]" @click="selectBlock(b.batch_id)">
              <div class="block-top">
                <span class="height">#{{ String(b.index).padStart(3, '0') }}</span>
                <span class="mode">{{ b.mode }}</span>
              </div>
              <div class="block-label">{{ b.label }}</div>
              <div class="kinds">
                <span v-for="seg in segments(b)" :key="seg.kind" :style="{ flexGrow: seg.count, background: seg.color }" :title="`${seg.count} ${seg.kind}`"></span>
              </div>
              <div class="block-meta">
                <span>{{ b.record_count }} records</span>
                <span v-if="b.avg_stance !== null" :style="{ color: stanceText(b.avg_stance) }">stance {{ signed(b.avg_stance) }}</span>
              </div>
              <div class="hash"><span>root</span><code>{{ short(b.root || b.batch_id) }}</code></div>
              <div class="hash">
                <span>tx</span>
                <router-link v-if="b.transactions.length" :to="txRoute(b.transactions[0].signature)" @click.stop>{{ short(b.transactions[0].signature) }} <PhArrowRight :size="11" /></router-link>
                <code v-else class="muted">not sent</code>
              </div>
              <div class="state"><i class="dot" :class="blockState(b)"></i>{{ blockStateText(b) }}</div>
            </button>
          </template>
          <template v-if="chain.unbatched_records">
            <div class="link pending-link" aria-hidden="true"><span></span></div>
            <div class="block ghost">
              <div class="block-top"><span class="height">next</span></div>
              <div class="block-label">{{ chain.unbatched_records }} records waiting for the round to close</div>
            </div>
          </template>
        </div>
      </section>

      <!-- tabs -->
      <nav class="tabs">
        <button :class="{ active: tab === 'block' }" @click="tab = 'block'">Block</button>
        <button :class="{ active: tab === 'graph' }" @click="openGraph">Thought graph</button>
      </nav>

      <section v-if="tab === 'block'" class="detail" :class="{ inspecting: !!eventDetail }">
        <div v-if="!block" class="notice small">Pick a block above.</div>
        <template v-else>
          <div class="panel tree-panel">
            <div class="panel-head">
              <h3>Block #{{ String(block.block.index).padStart(3, '0') }} · {{ block.block.label }}</h3>
              <span class="muted">{{ block.records.length }} leaves <PhArrowRight class="inline-ico" :size="11" /> 1 root</span>
            </div>
            <MerkleTree v-if="block.tree" :tree="block.tree" :records="block.records" :selected-id="selectedEventId" @select="selectEvent" />
            <div v-else class="notice small">
              This block uses full-record anchoring: every record is on chain in {{ block.block.memo_parts }} memo parts.
            </div>
            <div class="root-line" v-if="block.block.root"><span>Merkle root</span><code>{{ block.block.root }}</code></div>
            <div class="tree-legend">
              <span v-for="(color, kind) in kindColors" :key="kind"><i :style="{ background: color }"></i>{{ kind.replace('_', ' ') }}</span>
            </div>
          </div>

          <div class="panel records-panel">
            <div class="panel-head">
              <h3>Records</h3>
              <div class="chips">
                <button v-for="f in filters" :key="f.id" :class="{ active: filter === f.id }" @click="filter = f.id">{{ f.label }}</button>
              </div>
            </div>
            <ul class="records">
              <li v-for="r in filteredRecords" :key="r.event_id" :class="{ selected: r.event_id === selectedEventId }" @click="selectEvent(r.event_id)">
                <div class="rec-top">
                  <span class="kind" :style="{ background: kindColors[r.kind] || '#2196F3' }">{{ r.kind.replace('_', ' ') }}</span>
                  <span class="who">{{ who(r) }}</span>
                  <span v-if="r.reasoning_sha256" class="badge" title="The model's exposed reasoning is stored locally; this record carries its hash">reasoning #</span>
                </div>
                <div class="rec-text">{{ recordText(r) }}</div>
                <div v-if="tagFor(r)" class="rec-tags">
                  <span class="stance-bar"><span :style="stanceBar(tagFor(r).stance)"></span></span>
                  <span class="stance-num" :style="{ color: stanceText(tagFor(r).stance) }">{{ signed(tagFor(r).stance) }}</span>
                  <span v-for="a in tagFor(r).assumptions" :key="a" class="assumption" :title="assumptionText(a)">{{ a }}</span>
                </div>
              </li>
            </ul>
          </div>
        </template>

        <aside v-if="eventDetail" class="panel inspector">
          <div class="panel-head">
            <h3>{{ eventDetail.record.kind.replace('_', ' ') }}</h3>
            <button class="close" @click="closeInspector" aria-label="Close" title="Close"><PhX :size="18" /></button>
          </div>
          <dl class="facts">
            <div><dt>Who</dt><dd>{{ who(eventDetail.record) }}</dd></div>
            <div><dt>Where</dt><dd>{{ worldName(eventDetail.record.platform) }} · round {{ eventDetail.record.round_num }}</dd></div>
            <div v-if="eventDetail.record.action"><dt>Action</dt><dd>{{ eventDetail.record.action }}</dd></div>
            <div><dt>Event id</dt><dd><code>{{ short(eventDetail.record.event_id) }}</code></dd></div>
            <div v-if="eventDetail.record.previous_id"><dt>Parent</dt><dd><code>{{ short(eventDetail.record.previous_id) }}</code></dd></div>
          </dl>

          <div v-if="eventDetail.record.decision_summary" class="block-text">
            <h4>Agent's own summary</h4>
            <p>{{ eventDetail.record.decision_summary }}</p>
            <ul v-if="eventDetail.record.selection_reasons?.length" class="bullets">
              <li v-for="(reason, i) in eventDetail.record.selection_reasons" :key="i">{{ reason }}</li>
            </ul>
          </div>

          <div v-if="eventDetail.annotation" class="block-text">
            <h4>Small-model annotation <span class="muted">· {{ eventDetail.annotation.annotator_model }} · from {{ eventDetail.annotation.basis.replace('_', ' ') }}</span></h4>
            <ul class="bullets"><li v-for="(p, i) in eventDetail.annotation.main_points" :key="i">{{ p }}</li></ul>
            <div class="rec-tags">
              <span class="stance-bar"><span :style="stanceBar(eventDetail.annotation.stance)"></span></span>
              <span class="stance-num" :style="{ color: stanceText(eventDetail.annotation.stance) }">stance {{ signed(eventDetail.annotation.stance) }}</span>
              <span v-for="a in eventDetail.annotation.assumptions" :key="a" class="assumption" :title="assumptionText(a)">{{ a }}</span>
            </div>
          </div>

          <div v-if="eventDetail.reasoning" class="block-text">
            <h4>Exposed reasoning <span class="muted">· {{ eventDetail.reasoning.chars }} chars, stored locally, hash on chain</span></h4>
            <button class="btn small" @click="showReasoning = !showReasoning">{{ showReasoning ? 'Hide' : 'Show' }} raw text</button>
            <pre v-if="showReasoning" class="raw">{{ eventDetail.reasoning.text }}</pre>
          </div>

          <div v-if="eventDetail.proof" class="block-text">
            <h4>Merkle proof <span class="muted">· leaf {{ eventDetail.proof.leaf_index + 1 }} of {{ eventDetail.proof.leaf_count }}</span></h4>
            <ol class="proof">
              <li><span class="side">leaf</span><code>H(event id)</code></li>
              <li v-for="(step, i) in eventDetail.proof.steps" :key="i">
                <span class="side">+ {{ step.side }}</span><code>{{ short(step.hash) }}</code>
              </li>
              <li class="root"><span class="side">= root</span><code>{{ short(eventDetail.proof.root) }}</code></li>
            </ol>
          </div>

          <div class="block-text">
            <h4>Check it on Solana</h4>
            <button class="btn primary" :disabled="verifying" @click="verifySelected">{{ verifying ? 'Checking…' : 'Verify this record' }}</button>
            <div v-if="verifyResult" class="result" :class="verifyResult.status">
              <strong>{{ resultTitle(verifyResult) }}</strong>
              <span v-if="verifyResult.reason">{{ verifyResult.reason }}</span>
              <router-link v-for="sig in verifyResult.signatures || []" :key="sig" :to="txRoute(sig)">{{ short(sig) }} <PhArrowRight :size="11" /></router-link>
            </div>
          </div>

          <div class="block-text">
            <h4>Tamper test</h4>
            <p class="muted">Change anything in this copy, then check it. Edits are caught because the id is a hash of the content.</p>
            <textarea v-model="tamperText" spellcheck="false" rows="8"></textarea>
            <button class="btn" :disabled="verifying" @click="verifyTampered">Verify this copy</button>
            <div v-if="tamperResult" class="result" :class="tamperResult.status">
              <strong>{{ resultTitle(tamperResult) }}</strong>
              <span v-if="tamperResult.reason">{{ tamperResult.reason }}</span>
            </div>
          </div>
        </aside>
      </section>

      <section v-else class="panel graph-panel">
        <div class="panel-head">
          <h3>Thought graph</h3>
          <span class="muted">One lane per agent, one column per round. Click a decision to inspect it.</span>
        </div>
        <ThoughtGraph v-if="graph" :graph="graph" :selected-id="selectedEventId" @select="selectFromGraph" />
        <div v-else class="notice small">Loading…</div>
      </section>
    </main>
  </div>
</template>

<script setup>
import BrandMark from '../components/BrandMark.vue'
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { PhArrowLeft, PhArrowRight, PhArrowUpRight, PhX } from '@phosphor-icons/vue'
import MerkleTree from '../components/chain/MerkleTree.vue'
import ThoughtGraph from '../components/chain/ThoughtGraph.vue'
import {
  getAuditEvent, getBlock, getChain, getThoughtGraph, listAuditRuns, listAuditSimulations, verifyEvent, verifyRecord
} from '../api/audit'

const route = useRoute()
const router = useRouter()

const simulations = ref([])
const runs = ref([])
const simulationId = ref(route.params.simulationId || '')
const runId = ref('')
const chain = ref(null)
const block = ref(null)
const selectedBatch = ref(null)
const eventDetail = ref(null)
const selectedEventId = ref(null)
const graph = ref(null)
const tab = ref('block')
const filter = ref('all')
const live = ref(true)
const loaded = ref(false)
const error = ref('')
const verifying = ref(false)
const verifyResult = ref(null)
const tamperText = ref('')
const tamperResult = ref(null)
const showReasoning = ref(false)
const stripEl = ref(null)
let timer = null

const kindColors = {
  decision: '#000000', outcome: '#9E9E9E', annotation: '#FF5722', round_manifest: '#4CAF50', system: '#2196F3'
}
const filters = [
  { id: 'all', label: 'All' }, { id: 'decision', label: 'Decisions' },
  { id: 'annotation', label: 'Annotations' }, { id: 'other', label: 'Other' }
]

const filteredRecords = computed(() => {
  const records = block.value?.records || []
  if (filter.value === 'all') return records
  if (filter.value === 'other') return records.filter(r => !['decision', 'annotation'].includes(r.kind))
  return records.filter(r => r.kind === filter.value)
})

const assumptions = computed(() => {
  // Assumptions live in the setup block; collect them from whatever we have loaded.
  const map = {}
  for (const r of block.value?.records || []) if (r.kind === 'assumption') map[r.assumption_id] = r.text
  return { ...setupAssumptions.value, ...map }
})
const setupAssumptions = ref({})
const setupAgentNames = ref({})
const setupQuestion = ref('')

const runDot = computed(() => {
  const s = chain.value?.run?.status
  if (s === 'completed') return 'finalized'
  if (['capture_failed', 'interrupted'].includes(s)) return 'failed'
  return 'sent'
})

async function loadSimulations () {
  const res = await listAuditSimulations()
  simulations.value = res.data
  loaded.value = true
  if (!simulationId.value && simulations.value.length) simulationId.value = simulations.value[0].simulation_id
}

async function loadRuns () {
  if (!simulationId.value) return
  const res = await listAuditRuns(simulationId.value)
  runs.value = res.data
  if (!runs.value.find(r => r.run_id === runId.value)) runId.value = runs.value[0]?.run_id || ''
}

async function loadChain (reset = false) {
  if (!simulationId.value) return
  const res = await getChain(simulationId.value, runId.value)
  const grew = chain.value && res.data.blocks.length > chain.value.blocks.length
  chain.value = res.data
  if (reset || !selectedBatch.value || !chain.value.blocks.find(b => b.batch_id === selectedBatch.value)) {
    const blocks = chain.value.blocks
    if (blocks.length) await selectBlock(blocks[blocks.length - 1].batch_id, false)
    else block.value = null
    if (blocks.length) loadSetupAssumptions(blocks[0].batch_id)
  } else if (block.value && blockChanged()) {
    await selectBlock(selectedBatch.value, false)
  }
  if (grew) scrollStripToEnd()
}

function blockChanged () {
  const fresh = chain.value.blocks.find(b => b.batch_id === selectedBatch.value)
  return fresh && (fresh.state !== block.value.block.state || fresh.transactions.length !== block.value.block.transactions.length)
}

async function loadSetupAssumptions (batchId) {
  try {
    const res = await getBlock(simulationId.value, batchId, runId.value)
    const map = {}
    const names = {}
    let question = ''
    for (const r of res.data.records) {
      if (r.kind === 'assumption') map[r.assumption_id] = r.text
      if (r.kind === 'question') question = r.text
      if (r.kind === 'run_start') for (const a of r.agents || []) if (a.name) names[a.agent_id] = a.name
    }
    setupAssumptions.value = map
    setupAgentNames.value = names
    setupQuestion.value = question
  } catch (e) { /* the setup block is optional context */ }
}

async function selectBlock (batchId, clearEvent = true) {
  selectedBatch.value = batchId
  const res = await getBlock(simulationId.value, batchId, runId.value)
  block.value = res.data
  if (clearEvent) closeInspector()
  tab.value = 'block'
}

async function selectEvent (eventId) {
  if (!eventId) return
  selectedEventId.value = eventId
  verifyResult.value = null
  tamperResult.value = null
  showReasoning.value = false
  const res = await getAuditEvent(simulationId.value, eventId, runId.value)
  eventDetail.value = res.data
  tamperText.value = JSON.stringify(res.data.record, null, 2)
}

async function selectFromGraph (eventId) {
  const res = await getAuditEvent(simulationId.value, eventId, runId.value)
  if (res.data.batch) await selectBlock(res.data.batch.batch_id, false)
  await selectEvent(eventId)
  tab.value = 'block'
}

function closeInspector () {
  eventDetail.value = null
  selectedEventId.value = null
}

async function openGraph () {
  tab.value = 'graph'
  const res = await getThoughtGraph(simulationId.value, runId.value)
  graph.value = res.data
}

async function verifySelected () {
  verifying.value = true
  try {
    verifyResult.value = (await verifyEvent(simulationId.value, runId.value, selectedEventId.value)).data
  } catch (e) {
    verifyResult.value = { status: 'unavailable', reason: e.message }
  } finally { verifying.value = false }
}

async function verifyTampered () {
  let record
  try { record = JSON.parse(tamperText.value) } catch (e) {
    tamperResult.value = { status: 'mismatch', reason: 'That is not valid JSON.' }
    return
  }
  verifying.value = true
  try {
    tamperResult.value = (await verifyRecord(simulationId.value, runId.value, record)).data
  } catch (e) {
    tamperResult.value = { status: 'unavailable', reason: e.message }
  } finally { verifying.value = false }
}

async function onSimulationChange () {
  router.replace({ name: 'Chain', params: { simulationId: simulationId.value } })
  runId.value = ''
  graph.value = null
  await loadRuns()
  await loadChain(true)
}

async function refreshAll () {
  error.value = ''
  try {
    await loadSimulations()
    await loadRuns()
    await loadChain()
    if (tab.value === 'graph') await openGraph()
  } catch (e) {
    error.value = `Couldn't reach the audit API: ${e.message}`
  }
}

function scrollStripToEnd () {
  requestAnimationFrame(() => { if (stripEl.value) stripEl.value.scrollLeft = stripEl.value.scrollWidth })
}

function startTimer () {
  stopTimer()
  timer = setInterval(async () => {
    if (!live.value || document.hidden || !simulationId.value) return
    try { await loadRuns(); await loadChain() } catch (e) { /* keep the last good view */ }
  }, 4000)
}
function stopTimer () { if (timer) clearInterval(timer) }

watch(live, on => { if (on) startTimer() })

onMounted(async () => {
  await refreshAll()
  // Deep links from the MiroFish screens: ?event=<record id> or ?block=<batch id>
  try {
    if (typeof route.query.event === 'string') await selectFromGraph(route.query.event)
    else if (typeof route.query.block === 'string') await selectBlock(route.query.block)
  } catch (e) { /* an unknown id just leaves the latest block selected */ }
  scrollStripToEnd()
  startTimer()
})
onBeforeUnmount(stopTimer)

// ---- formatting ----
// MiroFish's names for its two simulated worlds (internal keys twitter/reddit)
const worldName = p => ({ twitter: 'Info Plaza', reddit: 'Topic Community' }[p] || p)
const short = h => (h && h.length > 14 ? `${h.slice(0, 6)}…${h.slice(-4)}` : h || '')
const pct = (a, b) => (b ? `${Math.round((a / b) * 100)}%` : '0%')
const signed = n => (n === null || n === undefined ? 'n/a' : (n > 0 ? '+' : '') + Number(n).toFixed(2))
const humanStatus = s => ({ waiting_for_finality: 'waiting for finality', capture_failed: 'capture failed' }[s] || s)
function blockState (b) {
  if (b.state === 'finalized') return 'finalized'
  if (b.transactions.length) return 'sent'
  return 'pending'
}
function blockStateText (b) {
  if (b.state === 'finalized') {
    const slot = b.transactions[0]?.slot
    return slot ? `finalized · slot ${slot}` : 'finalized'
  }
  if (b.transactions.length) return `${b.transactions[0].state}, waiting`
  return 'not on chain yet'
}
function segments (b) {
  const groups = { decision: 0, outcome: 0, annotation: 0, system: 0 }
  for (const [kind, count] of Object.entries(b.kinds)) {
    if (kind in groups) groups[kind] += count
    else groups.system += count
  }
  return Object.entries(groups).filter(([, c]) => c).map(([kind, count]) => ({
    kind, count, color: kindColors[kind] || kindColors.system
  }))
}
function who (r) {
  if (r.kind === 'annotation') return `annotator for ${agentName(r.subject_agent_id)}`
  if (r.agent_id !== null && r.agent_id !== undefined) return agentName(r.agent_id)
  return r.platform === 'system' ? 'system' : `${worldName(r.platform)} system`
}
const agentNames = computed(() => {
  const map = {}
  for (const r of block.value?.records || []) {
    if (r.kind === 'run_start') for (const a of r.agents || []) map[a.agent_id] = a.name
  }
  return map
})
const agentName = id => setupAgentNames.value[id] || agentNames.value[id] || graphAgentName(id) || `agent ${id}`
const graphAgentName = id => graph.value?.nodes.find(n => n.agent_id === id)?.agent
function recordText (r) {
  return r.decision_summary || (r.main_points || []).join(' ') || r.text ||
    (r.kind === 'outcome' ? `${r.action} ${r.success === false ? 'failed' : 'succeeded'}` : '') ||
    (r.kind === 'round_manifest' ? `${r.record_count} records, ${r.participants?.length || 0} agents` : '') ||
    (r.item ? JSON.stringify(r.item) : r.kind)
}
function tagFor (r) {
  if (r.kind === 'annotation') return r
  if (r.kind === 'decision') return block.value?.annotations?.[r.event_id] || null
  return null
}
const assumptionText = id => assumptions.value[id] || id
function stanceBar (stance) {
  const width = Math.abs(stance) * 50
  return stance >= 0
    ? { left: '50%', width: `${width}%`, background: '#4CAF50' }
    : { left: `${50 - width}%`, width: `${width}%`, background: '#F44336' }
}
const stanceText = s => (s > 0.15 ? '#2E7D32' : s < -0.15 ? '#C62828' : '#666')
function resultTitle (r) {
  return {
    verified: 'Verified on Solana', mismatch: 'Does not match', pending: 'Not on chain yet',
    unavailable: "Couldn't check", not_found: 'Not found'
  }[r.status] || r.status
}
// Transactions open in MiroFish's own view: the public Explorer cannot read a local validator
const txRoute = signature => ({ name: 'Transaction', params: { signature }, query: { sim: simulationId.value } })
</script>

<style scoped>
.chain-page { min-height: 100vh; background: #FFF; color: #000; font-family: 'Space Grotesk', system-ui, sans-serif; }
code, .height, .mode, .hash, .k, .chips button, .tabs button, .kind, .badge, .assumption, .stance-num, .proof, .facts dd, select, .cmd {
  font-family: 'JetBrains Mono', monospace;
}
.topbar { display: flex; justify-content: space-between; align-items: center; gap: 16px; flex-wrap: wrap;
  padding: 14px 28px; border-bottom: 1px solid #000; position: sticky; top: 0; background: #FFF; z-index: 5; }
.brand { font-family: 'JetBrains Mono', monospace; font-weight: 800; letter-spacing: .08em; color: #000; text-decoration: none; }
.brand span { color: #FF5722; font-weight: 500; }
.controls { display: flex; align-items: flex-end; gap: 12px; flex-wrap: wrap; min-width: 0; max-width: 100%; }
.field { display: flex; flex-direction: column; gap: 2px; font-size: 10px; text-transform: uppercase; letter-spacing: .08em; color: #666; min-width: 0; max-width: 100%; }
select { border: 1px solid #000; background: #FFF; padding: 6px 8px; font-size: 12px; min-width: 160px; max-width: 100%; }
@media (max-width: 720px) {
  .topbar { position: static; padding: 12px 16px; }
  .content { padding: 16px 16px 40px; }
}
.live { display: flex; align-items: center; gap: 6px; font-size: 12px; padding-bottom: 6px; }
.btn { border: 1px solid #000; background: #FFF; padding: 7px 12px; font-size: 12px; cursor: pointer; color: #000; text-decoration: none; display: inline-flex; align-items: center; gap: 6px; }
.btn:hover:not(:disabled) { background: #000; color: #FFF; }
.btn.primary { background: #000; color: #FFF; }
.btn.primary:hover:not(:disabled) { background: #FF5722; border-color: #FF5722; }
.btn.small { padding: 4px 8px; font-size: 11px; }
.btn:disabled { opacity: .5; cursor: wait; }
.btn:focus-visible, select:focus-visible, button:focus-visible { outline: 2px solid #FF5722; outline-offset: 2px; }

.content { padding: 20px 28px 48px; display: flex; flex-direction: column; gap: 20px; }
.notice { margin: 48px auto; max-width: 640px; text-align: center; color: #333; display: flex; flex-direction: column; gap: 12px; align-items: center; }
.notice.small { margin: 24px auto; font-size: 13px; color: #666; }
.notice.error { color: #C62828; }
.cmd { background: #F5F5F5; padding: 8px 12px; border: 1px solid #E0E0E0; }

.summary { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 10px; }
.tile { border: 1px solid #E0E0E0; padding: 10px 12px; display: flex; flex-direction: column; gap: 4px; min-width: 0; }
.tile .k { font-size: 10px; text-transform: uppercase; letter-spacing: .08em; color: #999; }
.tile .v { font-size: 20px; font-weight: 600; display: flex; align-items: center; gap: 8px; font-variant-numeric: tabular-nums; }
.tile .v small { font-size: 12px; color: #999; font-weight: 400; }
.tile a { font-family: 'JetBrains Mono', monospace; font-size: 13px; color: #000; display: inline-flex; align-items: center; gap: 4px; }
.tile .signer-key { font-size: 13px; font-weight: 500; }
.meter { height: 4px; background: #EEE; display: block; }
.meter span { display: block; height: 100%; background: #4CAF50; }
.muted { color: #999; }

.dot { width: 8px; height: 8px; border-radius: 50%; display: inline-block; background: #BDBDBD; flex: none; }
.dot.finalized { background: #4CAF50; }
.dot.sent { background: #FF9800; animation: pulse 1.2s infinite; }
.dot.pending { background: #BDBDBD; }
.dot.failed { background: #F44336; }
@keyframes pulse { 50% { opacity: .35; } }
@media (prefers-reduced-motion: reduce) { .dot.sent { animation: none; } }

.decision { border: 1px solid #E0E0E0; padding: 12px 14px; display: grid; grid-template-columns: minmax(220px, 1fr) 2fr; gap: 14px; }
.decision .k { font-size: 10px; text-transform: uppercase; letter-spacing: .08em; color: #999; }
.decision-q p { font-size: 16px; font-weight: 600; margin-top: 4px; }
.decision-a { list-style: none; margin: 0; padding: 0; display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: 4px 16px; font-size: 12px; color: #333; }
.decision-a li { display: flex; gap: 8px; align-items: baseline; }
@media (max-width: 720px) { .decision { grid-template-columns: 1fr; } }
.strip-head { display: flex; align-items: baseline; gap: 16px; flex-wrap: wrap; margin-bottom: 10px; }
.strip-head h2 { font-size: 18px; }
.hint { font-size: 12px; color: #666; flex: 1; min-width: 240px; }
.legend { display: flex; gap: 14px; font-size: 11px; color: #666; }
.legend span { display: inline-flex; align-items: center; gap: 6px; }
.blocks { display: flex; align-items: stretch; overflow-x: auto; padding: 6px 4px 14px; scroll-behavior: smooth; }
.link { flex: none; width: 34px; display: flex; align-items: center; }
.link span { display: block; width: 100%; height: 0; border-top: 3px solid #000; position: relative; }
.link span::before, .link span::after { content: ''; position: absolute; top: -7px; width: 12px; height: 11px; border: 2px solid #000; border-radius: 6px; background: #FFF; }
.link span::before { left: 3px; } .link span::after { right: 3px; }
.pending-link span { border-top-style: dashed; border-color: #BDBDBD; }
.pending-link span::before, .pending-link span::after { border-color: #BDBDBD; }
.block { flex: none; width: 196px; text-align: left; border: 2px solid #000; background: #FFF; padding: 10px; cursor: pointer;
  display: flex; flex-direction: column; gap: 6px; box-shadow: 4px 4px 0 #000; transition: transform .08s, box-shadow .08s; }
.block:hover { transform: translate(-1px, -1px); box-shadow: 5px 5px 0 #000; }
.block.selected { box-shadow: 4px 4px 0 #FF5722; border-color: #FF5722; }
.block.pending { border-style: dashed; box-shadow: 4px 4px 0 #BDBDBD; }
.block.pending.selected { box-shadow: 4px 4px 0 #FF5722; }
.block.ghost { border: 2px dashed #BDBDBD; box-shadow: none; color: #999; cursor: default; }
.block-top { display: flex; justify-content: space-between; align-items: center; }
.height { font-weight: 800; font-size: 15px; }
.mode { font-size: 9px; text-transform: uppercase; letter-spacing: .1em; background: #000; color: #FFF; padding: 2px 5px; }
.block-label { font-size: 13px; font-weight: 600; min-height: 34px; }
.kinds { display: flex; height: 6px; gap: 1px; background: #EEE; }
.kinds span { display: block; min-width: 2px; }
.block-meta { display: flex; justify-content: space-between; font-size: 11px; color: #666; }
.hash { display: flex; gap: 6px; align-items: baseline; font-size: 11px; }
.hash span { width: 28px; color: #999; flex: none; }
.hash a, .hash code { color: #000; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.hash a { display: inline-flex; align-items: center; gap: 3px; min-width: 0; }
.state { display: flex; align-items: center; gap: 6px; font-size: 11px; color: #333; border-top: 1px solid #EEE; padding-top: 6px; }

.tabs { display: flex; border-bottom: 1px solid #000; gap: 0; }
.tabs button { border: 1px solid #000; border-bottom: none; background: #FFF; padding: 8px 16px; font-size: 12px; cursor: pointer; margin-right: -1px; }
.tabs button.active { background: #000; color: #FFF; }

.detail { display: grid; grid-template-columns: minmax(0, 1.25fr) minmax(0, 1fr); gap: 16px; align-items: start; }
@media (min-width: 1500px) { .detail.inspecting { padding-right: 440px; } }
@media (max-width: 860px) { .detail { grid-template-columns: minmax(0, 1fr); } }
.panel { border: 1px solid #E0E0E0; padding: 14px; display: flex; flex-direction: column; gap: 12px; min-width: 0; }
.panel-head { display: flex; justify-content: space-between; align-items: baseline; gap: 12px; flex-wrap: wrap; }
.panel-head h3 { font-size: 15px; }
.panel-head .muted { font-size: 12px; }
.root-line { display: flex; gap: 10px; align-items: baseline; font-size: 11px; }
.root-line span { color: #999; text-transform: uppercase; letter-spacing: .08em; font-size: 10px; flex: none; }
.root-line code { word-break: break-all; }
.tree-legend { display: flex; flex-wrap: wrap; gap: 12px; font-size: 11px; color: #666; }
.tree-legend span { display: inline-flex; align-items: center; gap: 5px; }
.tree-legend i { width: 10px; height: 10px; display: inline-block; }

.chips { display: flex; gap: 4px; flex-wrap: wrap; }
.chips button { border: 1px solid #CCC; background: #FFF; font-size: 11px; padding: 3px 8px; cursor: pointer; }
.chips button.active { border-color: #000; background: #000; color: #FFF; }
.records { list-style: none; display: flex; flex-direction: column; max-height: 560px; overflow-y: auto; border-top: 1px solid #EEE; }
.records li { padding: 9px 4px; border-bottom: 1px solid #EEE; cursor: pointer; display: flex; flex-direction: column; gap: 4px; }
.records li:hover { background: #FAFAFA; }
.records li.selected { background: #FFF3EE; box-shadow: inset 3px 0 0 #FF5722; }
.rec-top { display: flex; gap: 8px; align-items: center; font-size: 12px; }
.kind { color: #FFF; font-size: 9px; text-transform: uppercase; letter-spacing: .08em; padding: 2px 5px; flex: none; }
.who { font-weight: 600; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.badge { font-size: 9px; border: 1px solid #000; padding: 1px 4px; margin-left: auto; flex: none; }
.rec-text { font-size: 13px; color: #222; line-height: 1.4; }
.rec-tags { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
.stance-bar { width: 80px; height: 6px; background: #EEE; position: relative; display: inline-block; flex: none; }
.stance-bar::after { content: ''; position: absolute; left: 50%; top: -2px; height: 10px; border-left: 1px solid #999; }
.stance-bar span { position: absolute; top: 0; height: 100%; }
.stance-num { font-size: 11px; font-weight: 600; font-variant-numeric: tabular-nums; }
.assumption { font-size: 10px; border: 1px solid #000; padding: 1px 5px; cursor: help; }

.inspector { position: fixed; top: 64px; right: 0; bottom: 0; width: min(420px, 100vw); overflow-y: auto; z-index: 6;
  background: #FFF; border: none; border-left: 2px solid #000; box-shadow: -8px 0 24px rgba(0, 0, 0, .12); }
.inspector h3 { text-transform: capitalize; }
.close { border: none; background: none; font-size: 22px; line-height: 1; cursor: pointer; display: inline-flex; align-items: center; justify-content: center; padding: 2px; }
.inline-ico { vertical-align: -2px; }
.facts { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; }
.facts dt { font-size: 10px; text-transform: uppercase; letter-spacing: .08em; color: #999; }
.facts dd { font-size: 12px; overflow: hidden; text-overflow: ellipsis; }
.block-text { display: flex; flex-direction: column; gap: 6px; border-top: 1px solid #EEE; padding-top: 10px; }
.block-text h4 { font-size: 12px; text-transform: uppercase; letter-spacing: .06em; }
.block-text h4 .muted { text-transform: none; letter-spacing: 0; font-weight: 400; }
.block-text p { font-size: 13px; line-height: 1.45; }
.bullets { padding-left: 16px; font-size: 13px; line-height: 1.45; }
.raw { background: #F5F5F5; padding: 8px; font-size: 11px; white-space: pre-wrap; max-height: 200px; overflow: auto; font-family: 'JetBrains Mono', monospace; }
.proof { list-style: none; display: flex; flex-direction: column; gap: 3px; font-size: 11px; }
.proof li { display: flex; gap: 8px; }
.proof .side { width: 60px; color: #999; flex: none; }
.proof .root code { font-weight: 700; color: #FF5722; }
textarea { width: 100%; font-family: 'JetBrains Mono', monospace; font-size: 11px; border: 1px solid #CCC; padding: 8px; resize: vertical; }
.result { display: flex; flex-direction: column; gap: 4px; padding: 10px; font-size: 12px; border-left: 4px solid #BDBDBD; background: #F5F5F5; }
.result.verified { border-color: #4CAF50; background: #EEF7EE; }
.result.mismatch { border-color: #F44336; background: #FDEDEC; }
.result.pending { border-color: #FF9800; background: #FFF6E5; }
.result a { color: #000; font-family: 'JetBrains Mono', monospace; display: inline-flex; align-items: center; gap: 3px; }
.graph-panel { gap: 10px; }
</style>
