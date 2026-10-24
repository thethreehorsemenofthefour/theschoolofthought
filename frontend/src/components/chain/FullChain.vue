<template>
  <div class="full-chain">
    <p v-if="!data" class="muted">Loading the chain…</p>
    <template v-else>
      <!-- run header -->
      <section class="run">
        <div class="stats">
          <div><span class="k">Blocks</span><span class="v">{{ data.blocks.length }}</span></div>
          <div><span class="k">Records</span><span class="v">{{ data.run.records }}</span></div>
          <div><span class="k">Finalized</span><span class="v">{{ data.run.finalized_records }}<small>/{{ data.run.records }}</small></span></div>
          <div><span class="k">Transactions</span><span class="v">{{ data.run.transactions }}</span></div>
          <div class="signer"><span class="k">Signer</span>
            <a v-if="data.signer_url" :href="data.signer_url" target="_blank" rel="noopener" class="mono">{{ short(data.run.signer) }} ↗</a></div>
        </div>
        <p v-if="question" class="question">{{ question }}</p>
        <div class="controls">
          <label class="pick">
            <span>Follow an agent</span>
            <select v-model="agentFilter">
              <option value="">Everyone</option>
              <option v-for="(name, id) in data.agents" :key="id" :value="id">{{ name }}</option>
            </select>
          </label>
          <div class="legend">
            <span><i class="k-decision"></i>decision</span><span><i class="k-outcome"></i>outcome</span>
            <span><i class="k-annotation"></i>observer tag</span><span><i class="k-manifest"></i>round seal</span>
            <span><i class="k-system"></i>setup</span><span><i class="k-error"></i>rejected</span>
          </div>
        </div>
        <p v-if="agentFilter" class="following">
          Following <b>{{ data.agents[agentFilter] }}</b>: {{ agentLeafCount }} records in {{ agentBlocks }} blocks.
          Orange paths run from each of its records up to the block's Merkle root, which is the value written to Solana.
          <button type="button" @click="agentFilter = ''">clear</button>
        </p>
      </section>

      <!-- the chain -->
      <ol class="chain">
        <li class="genesis"><span class="g-ring"></span>genesis · {{ data.run.genesis_hash ? short(data.run.genesis_hash) : 'local validator' }}</li>
        <template v-for="(b, i) in data.blocks" :key="b.batch_id">
          <li class="link" aria-hidden="true">
            <span class="bar"></span>
            <span v-if="i > 0" class="seq mono">seq {{ data.blocks[i - 1].last_sequence }} → {{ b.first_sequence }}</span>
          </li>
          <li :ref="el => setRef(b.batch_id, el)" class="block"
              :class="[blockState(b), { open: expanded.has(b.batch_id), focus: b.batch_id === focusId, dim: agentFilter && !hasAgent(b) }]">
            <button type="button" class="head" @click="toggle(b.batch_id)">
              <span class="height mono">#{{ pad(b.index) }}</span>
              <span class="label">{{ b.label }}</span>
              <span class="state"><i class="dot" :class="blockState(b)"></i>{{ stateText(b) }}</span>
              <span class="chev">{{ expanded.has(b.batch_id) ? '▾' : '▸' }}</span>
            </button>
            <BlockTree :leaves="b.leaves || []" :is-hot="leafHot" :dim-others="!!agentFilter" :agent-name="agentName"
                       @select="id => pushAudit({ type: 'record', id })" />
            <div class="meta">
              <span class="mono" :title="b.root">root {{ short(b.root) }}</span>
              <span>{{ b.record_count }} records · {{ b.kinds.decision || 0 }} decisions</span>
              <StanceMeter v-if="b.avg_stance != null" compact :value="b.avg_stance" />
              <a v-for="t in b.transactions" :key="t.signature" class="mono tx" :href="t.url" target="_blank" rel="noopener"
                 @click.stop>tx {{ short(t.signature) }} ↗</a>
            </div>
            <ul v-if="expanded.has(b.batch_id)" class="records">
              <li v-for="l in visibleRecords(b)" :key="l.id">
                <button type="button" @click="pushAudit({ type: 'record', id: l.id })">
                  <span class="kind" :class="l.kind">{{ l.kind.replace('_', ' ') }}</span>
                  <span class="txt">{{ recordText(l) }}</span>
                  <StanceMeter v-if="l.kind === 'annotation' && l.stance != null" compact :value="l.stance" />
                </button>
              </li>
              <li class="more"><button type="button" @click="pushAudit({ type: 'block', id: b.batch_id })">Block details and Merkle proofs →</button></li>
            </ul>
          </li>
        </template>
        <li v-if="data.unbatched_records" class="link pending" aria-hidden="true"><span class="bar"></span></li>
        <li v-if="data.unbatched_records" class="block ghost">
          <div class="head static"><span class="height mono">next</span><span class="label">{{ data.unbatched_records }} records waiting for the round to close</span></div>
        </li>
      </ol>
    </template>
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { peekChainFull } from '../../api/audit'
import { pushAudit, useAuditTrail } from '../../composables/auditTrail'
import BlockTree from './BlockTree.vue'
import StanceMeter from './StanceMeter.vue'

// The whole audit chain, drawn: one card per block with its Merkle tree, linked in order.
const props = defineProps({
  simulationId: { type: String, required: true },
  agentId: { type: [String, Number], default: null },
  focus: { type: String, default: null } // batch id to open and scroll to
})
const data = ref(null)
const agentFilter = ref(props.agentId != null ? String(props.agentId) : '')
const expanded = reactive(new Set(props.focus ? [props.focus] : []))
const focusId = ref(props.focus)
const refs = new Map()
const trail = useAuditTrail(computed(() => props.simulationId))
const question = computed(() => trail.data.value?.question || '')
let timer = null
let first = true

async function load () {
  const fresh = await peekChainFull(props.simulationId)
  if (!fresh) return
  data.value = fresh
  if (first) {
    first = false
    await nextTick()
    scrollToStart()
  }
}
function scrollToStart () {
  const blocks = data.value?.blocks || []
  let target = props.focus
  if (!target && agentFilter.value) target = blocks.find(hasAgent)?.batch_id
  if (!target) target = blocks[blocks.length - 1]?.batch_id
  refs.get(target)?.scrollIntoView({ block: 'center' })
}
function setRef (id, el) { if (el) refs.set(id, el); else refs.delete(id) }
function toggle (id) { if (expanded.has(id)) expanded.delete(id); else expanded.add(id) }

const belongs = l => agentFilter.value !== '' && (String(l.agent_id) === agentFilter.value || String(l.subject) === agentFilter.value)
const leafHot = l => belongs(l)
const hasAgent = b => (b.leaves || []).some(belongs)
const agentLeafCount = computed(() => (data.value?.blocks || []).reduce((n, b) => n + (b.leaves || []).filter(belongs).length, 0))
const agentBlocks = computed(() => (data.value?.blocks || []).filter(hasAgent).length)
const visibleRecords = b => agentFilter.value ? (b.leaves || []).filter(belongs) : (b.leaves || [])
watch(agentFilter, async () => { await nextTick(); scrollToStart() })

const agentName = id => data.value?.agents?.[String(id)] || `agent ${id}`
const worldName = p => ({ twitter: 'Info Plaza', reddit: 'Topic Community' }[p] || p)
function recordText (l) {
  if (l.kind === 'decision') return `${agentName(l.agent_id)} · ${l.action} — ${l.summary || ''}`
  if (l.kind === 'outcome' || l.kind === 'outcome_unknown') return `${agentName(l.agent_id)} · ${l.action || ''} result`
  if (l.kind === 'annotation') return `observer tags for ${agentName(l.subject)}`
  if (l.kind === 'round_manifest') return `${worldName(l.platform)} round ${l.round} sealed`
  if (l.kind === 'capture_error') return `${agentName(l.agent_id)} · turn rejected`
  return l.kind.replace('_', ' ')
}
const pad = n => String(n).padStart(3, '0')
const short = s => (s && s.length > 14 ? `${s.slice(0, 6)}…${s.slice(-4)}` : s || '—')
function blockState (b) { return b.state === 'finalized' ? 'finalized' : b.transactions.length ? 'sent' : 'pending' }
function stateText (b) {
  if (b.state === 'finalized') return b.transactions[0]?.slot ? `finalized · slot ${b.transactions[0].slot}` : 'finalized'
  return b.transactions.length ? 'confirming' : 'not sent yet'
}

onMounted(() => { load(); timer = setInterval(() => { if (!document.hidden) load() }, 4000) })
onBeforeUnmount(() => clearInterval(timer))
</script>

<style scoped>
.full-chain { display: flex; flex-direction: column; gap: 16px; font-family: 'Space Grotesk', system-ui, sans-serif; }
.mono { font-family: 'JetBrains Mono', monospace; }
.muted { color: #888; font-size: 12px; }
.run { display: flex; flex-direction: column; gap: 10px; }
.stats { display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 8px; }
.stats > div { border: 1px solid #E0E0E0; padding: 8px 10px; display: flex; flex-direction: column; gap: 2px; min-width: 0; }
.k { font-family: 'JetBrains Mono', monospace; font-size: 9px; letter-spacing: .08em; text-transform: uppercase; color: #999; }
.v { font-size: 18px; font-weight: 700; font-variant-numeric: tabular-nums; }
.v small { font-size: 11px; color: #999; font-weight: 400; }
.signer a { font-size: 11px; color: #000; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.question { font-size: 15px; font-weight: 700; line-height: 1.35; }
.controls { display: flex; justify-content: space-between; align-items: flex-end; gap: 12px; flex-wrap: wrap; }
.pick { display: flex; flex-direction: column; gap: 3px; font-family: 'JetBrains Mono', monospace; font-size: 9px; letter-spacing: .08em; text-transform: uppercase; color: #666; }
.pick select { border: 1px solid #000; padding: 6px 8px; font-family: 'Space Grotesk', system-ui, sans-serif; font-size: 12px; text-transform: none; letter-spacing: 0; min-width: 200px; background: #FFF; }
.legend { display: flex; flex-wrap: wrap; gap: 10px; font-size: 11px; color: #555; }
.legend span { display: inline-flex; align-items: center; gap: 4px; }
.legend i { width: 9px; height: 9px; display: inline-block; }
.k-decision { background: #000; } .k-outcome { background: #9E9E9E; } .k-annotation { background: #FF5722; }
.k-manifest { background: #43A047; } .k-system { background: #1E88E5; } .k-error { background: #E53935; }
.following { font-size: 12px; line-height: 1.45; background: #FFF3EE; border-left: 3px solid #FF5722; padding: 8px 10px; }
.following button { border: none; background: none; text-decoration: underline; cursor: pointer; font: inherit; color: #FF5722; }

.chain { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; }
.genesis { display: flex; align-items: center; gap: 10px; font-family: 'JetBrains Mono', monospace; font-size: 10px; color: #777; text-transform: uppercase; letter-spacing: .06em; padding-left: 26px; }
.g-ring { width: 18px; height: 18px; border: 3px solid #000; border-radius: 50%; background: #FFF; }

/* chunky chain links between blocks */
.link { position: relative; height: 40px; padding-left: 32px; display: flex; align-items: center; }
.link .bar { position: relative; width: 4px; height: 100%; background: #000; }
.link .bar::before, .link .bar::after { content: ''; position: absolute; left: -8px; width: 16px; height: 15px; border: 3px solid #000; border-radius: 8px; background: #FFF; }
.link .bar::before { top: 2px; }
.link .bar::after { bottom: 2px; }
.link.pending .bar { background: repeating-linear-gradient(#BDBDBD 0 4px, transparent 4px 8px); }
.link.pending .bar::before, .link.pending .bar::after { border-color: #BDBDBD; border-style: dashed; }
.link .seq { margin-left: 18px; font-size: 9px; color: #AAA; }

.block { border: 2px solid #000; background: #FFF; box-shadow: 6px 6px 0 #000; padding: 10px 12px 12px; display: flex; flex-direction: column; gap: 8px; transition: opacity .15s ease, box-shadow .15s ease; }
.block.pending { border-style: dashed; box-shadow: 6px 6px 0 #BDBDBD; }
.block.focus { border-color: #FF5722; box-shadow: 6px 6px 0 #FF5722; }
.block.dim { opacity: .45; }
.block.ghost { border: 2px dashed #BDBDBD; box-shadow: none; color: #999; }
.head { display: flex; align-items: center; gap: 12px; border: none; background: none; padding: 0; font: inherit; cursor: pointer; text-align: left; color: inherit; }
.head.static { cursor: default; }
.height { font-size: 22px; font-weight: 800; }
.label { font-weight: 700; font-size: 14px; flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.state { display: inline-flex; align-items: center; gap: 6px; font-size: 11px; color: #555; font-family: 'JetBrains Mono', monospace; white-space: nowrap; }
.chev { font-size: 12px; color: #999; width: 12px; }
.dot { width: 9px; height: 9px; border-radius: 50%; background: #BDBDBD; display: inline-block; }
.dot.finalized { background: #4CAF50; }
.dot.sent { background: #FF9800; }
.meta { display: flex; align-items: center; gap: 14px; flex-wrap: wrap; font-size: 11px; color: #555; border-top: 1px dashed #E5E5E5; padding-top: 8px; }
.meta .tx { color: #000; margin-left: auto; }
.records { list-style: none; margin: 0; padding: 0; border-top: 1px solid #EEE; max-height: 320px; overflow-y: auto; }
.records li button { width: 100%; display: flex; align-items: center; gap: 8px; border: none; border-bottom: 1px solid #F2F2F2; background: #FFF; padding: 7px 2px; font: inherit; font-size: 12px; text-align: left; cursor: pointer; }
.records li button:hover { background: #FFF3EE; }
.records li.more button { color: #FF5722; font-weight: 600; justify-content: flex-end; }
.kind { flex: none; font-family: 'JetBrains Mono', monospace; font-size: 9px; text-transform: uppercase; border: 1px solid #000; padding: 1px 5px; }
.kind.decision { background: #000; color: #FFF; }
.kind.annotation { border-color: #FF5722; color: #FF5722; }
.kind.capture_error { border-color: #E53935; color: #E53935; }
.txt { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
@media (max-width: 640px) { .stats { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
@media (prefers-reduced-motion: reduce) { .block { transition: none; } }
</style>
