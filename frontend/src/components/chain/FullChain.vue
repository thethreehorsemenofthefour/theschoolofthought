<template>
  <div class="full-chain">
    <div class="controls">
      <label class="pick">
        <span>Follow an agent</span>
        <select :value="focus.agentId || ''" @change="e => setFocus(simulationId, { agentId: e.target.value || null, eventId: null })">
          <option value="">Everyone</option>
          <option v-for="(name, id) in agents" :key="id" :value="id">{{ name }}</option>
        </select>
      </label>
      <div class="legend">
        <span><i class="k-decision"></i>decision</span><span><i class="k-outcome"></i>outcome</span>
        <span><i class="k-annotation"></i>observer tag</span><span><i class="k-manifest"></i>round seal</span>
        <span><i class="k-system"></i>setup</span><span><i class="k-error"></i>rejected</span>
      </div>
    </div>
    <p v-if="focus.agentId" class="following">
      <b>{{ trail.agentName(focus.agentId) }}</b>: {{ agentLeafCount }} records in {{ agentBlocks }} blocks. Orange paths run from its
      records up to each block's Merkle root, the value written to Solana.
    </p>

    <p v-if="!chain" class="muted">Loading the chain…</p>
    <ol v-else class="chain">
      <li class="genesis"><span class="g-ring"></span>genesis · {{ short(chain.run.genesis_hash) || 'local validator' }}</li>
      <template v-for="(b, i) in chain.blocks" :key="b.batch_id">
        <li class="link" aria-hidden="true">
          <span class="bar"></span>
          <span v-if="i > 0" class="seq mono">seq {{ chain.blocks[i - 1].last_sequence }} → {{ b.first_sequence }}</span>
        </li>
        <li :ref="el => setRef(b.batch_id, el)" class="block"
            :class="[state(b), { on: b.batch_id === focus.batchId, dim: focus.agentId && !hasAgent(b) }]">
          <button type="button" class="head" title="Focus this block: the feed shows its round"
                  @click="setFocus(simulationId, { batchId: b.batch_id, eventId: null })">
            <span class="height mono">#{{ pad(b.index) }}</span>
            <span class="label">{{ b.label }}</span>
            <span class="state"><i class="dot" :class="state(b)"></i>{{ stateText(b) }}</span>
          </button>
          <BlockTree :leaves="b.leaves || []" :is-hot="belongs" :dim-others="!!focus.agentId" :agent-name="trail.agentName"
                     :selected-id="focus.eventId" @select="id => setFocus(simulationId, { eventId: id })" />
          <div class="meta">
            <span class="mono" :title="b.root">root {{ short(b.root) }}</span>
            <span>{{ b.record_count }} records · {{ b.kinds.decision || 0 }} decisions</span>
            <StanceMeter v-if="b.avg_stance != null" compact :value="b.avg_stance" />
            <button v-for="t in b.transactions" :key="t.signature" type="button" class="mono tx" title="Open the transaction"
                    @click="setFocus(simulationId, { tx: t.signature, batchId: b.batch_id, eventId: null })">tx {{ short(t.signature) }} →</button>
          </div>
        </li>
      </template>
      <li v-if="chain.unbatched_records" class="link pending" aria-hidden="true"><span class="bar"></span></li>
      <li v-if="chain.unbatched_records" class="block ghost">
        <div class="head static"><span class="height mono">next</span><span class="label">{{ chain.unbatched_records }} records waiting for the round to close</span></div>
      </li>
    </ol>
  </div>
</template>

<script setup>
import { computed, nextTick, watch } from 'vue'
import { focusOf, setFocus, useAuditTrail } from '../../composables/auditTrail'
import BlockTree from './BlockTree.vue'
import StanceMeter from './StanceMeter.vue'

// The whole run's chain: one card per block with its Merkle tree, linked in order.
// It reads and writes the shared focus, so it moves with the feed and the graph.
const props = defineProps({ simulationId: { type: String, required: true } })
const trail = useAuditTrail(computed(() => props.simulationId))
const chain = trail.chain
const focus = computed(() => focusOf(props.simulationId))
const agents = computed(() => chain.value?.agents || trail.data.value?.agents || {})
const refs = new Map()

const belongs = l => !!focus.value.agentId && (String(l.agent_id) === focus.value.agentId || String(l.subject) === focus.value.agentId)
const hasAgent = b => (b.leaves || []).some(belongs)
const agentLeafCount = computed(() => (chain.value?.blocks || []).reduce((n, b) => n + (b.leaves || []).filter(belongs).length, 0))
const agentBlocks = computed(() => (chain.value?.blocks || []).filter(hasAgent).length)

function setRef (id, el) { if (el) refs.set(id, el); else refs.delete(id) }
// Bring a newly focused block into view (an agent focus keeps the summary above in view).
async function scrollToFocus () {
  await nextTick()
  if (focus.value.batchId) refs.get(focus.value.batchId)?.scrollIntoView({ block: 'nearest', behavior: 'smooth' })
}
watch(() => focus.value.batchId, scrollToFocus)

const pad = n => String(n).padStart(3, '0')
const short = s => (s && s.length > 14 ? `${s.slice(0, 6)}…${s.slice(-4)}` : s || '')
const state = b => (b.state === 'finalized' ? 'finalized' : b.transactions.length ? 'sent' : 'pending')
function stateText (b) {
  if (b.state === 'finalized') return b.transactions[0]?.slot ? `finalized · slot ${b.transactions[0].slot}` : 'finalized'
  return b.transactions.length ? 'confirming' : 'not sent yet'
}
</script>

<style scoped>
.full-chain { display: flex; flex-direction: column; gap: 12px; font-family: 'Space Grotesk', system-ui, sans-serif; }
.mono { font-family: 'JetBrains Mono', monospace; }
.muted { color: #888; font-size: 12px; }
.controls { display: flex; justify-content: space-between; align-items: flex-end; gap: 12px; flex-wrap: wrap; }
.pick { display: flex; flex-direction: column; gap: 3px; font-family: 'JetBrains Mono', monospace; font-size: 9px; letter-spacing: .08em; text-transform: uppercase; color: #666; }
.pick select { border: 1px solid #000; padding: 6px 8px; font-family: 'Space Grotesk', system-ui, sans-serif; font-size: 12px; text-transform: none; letter-spacing: 0; min-width: 190px; background: #FFF; }
.legend { display: flex; flex-wrap: wrap; gap: 8px; font-size: 10px; color: #555; }
.legend span { display: inline-flex; align-items: center; gap: 4px; }
.legend i { width: 8px; height: 8px; display: inline-block; }
.k-decision { background: #000; } .k-outcome { background: #9E9E9E; } .k-annotation { background: #FF5722; }
.k-manifest { background: #43A047; } .k-system { background: #1E88E5; } .k-error { background: #E53935; }
.following { font-size: 12px; line-height: 1.45; background: #FFF3EE; border-left: 3px solid #FF5722; padding: 8px 10px; margin: 0; }
.chain { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; }
.genesis { display: flex; align-items: center; gap: 10px; font-family: 'JetBrains Mono', monospace; font-size: 10px; color: #777; text-transform: uppercase; letter-spacing: .06em; padding-left: 22px; }
.g-ring { width: 16px; height: 16px; border: 3px solid #000; border-radius: 50%; background: #FFF; }
.link { position: relative; height: 34px; padding-left: 28px; display: flex; align-items: center; }
.link .bar { position: relative; width: 4px; height: 100%; background: #000; }
.link .bar::before, .link .bar::after { content: ''; position: absolute; left: -7px; width: 14px; height: 13px; border: 3px solid #000; border-radius: 7px; background: #FFF; }
.link .bar::before { top: 1px; }
.link .bar::after { bottom: 1px; }
.link.pending .bar { background: repeating-linear-gradient(#BDBDBD 0 4px, transparent 4px 8px); }
.link.pending .bar::before, .link.pending .bar::after { border-color: #BDBDBD; border-style: dashed; }
.link .seq { margin-left: 16px; font-size: 9px; color: #AAA; }
.block { border: 2px solid #000; background: #FFF; box-shadow: 5px 5px 0 #000; padding: 9px 11px 10px; display: flex; flex-direction: column; gap: 7px; transition: opacity .15s ease; }
.block.pending { border-style: dashed; box-shadow: 5px 5px 0 #BDBDBD; }
.block.on { border-color: #FF5722; box-shadow: 5px 5px 0 #FF5722; }
.block.dim { opacity: .4; }
.block.ghost { border: 2px dashed #BDBDBD; box-shadow: none; color: #999; }
.head { display: flex; align-items: center; gap: 10px; border: none; background: none; padding: 0; font: inherit; cursor: pointer; text-align: left; color: inherit; }
.head:hover .label { text-decoration: underline; }
.head.static { cursor: default; }
.height { font-size: 19px; font-weight: 800; }
.label { font-weight: 700; font-size: 13px; flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.state { display: inline-flex; align-items: center; gap: 6px; font-size: 10px; color: #555; font-family: 'JetBrains Mono', monospace; white-space: nowrap; }
.dot { width: 8px; height: 8px; border-radius: 50%; background: #BDBDBD; display: inline-block; }
.dot.finalized { background: #4CAF50; }
.dot.sent { background: #FF9800; }
.meta { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; font-size: 11px; color: #555; border-top: 1px dashed #E5E5E5; padding-top: 7px; }
.meta .tx { color: #000; margin-left: auto; border: none; background: none; padding: 0; font-size: inherit; text-decoration: underline; cursor: pointer; }
.meta .tx:hover { color: #FF5722; }
@media (prefers-reduced-motion: reduce) { .block { transition: none; } }
</style>
