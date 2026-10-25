<template>
  <div class="full-chain">
    <div class="controls">
      <select class="pick" aria-label="Follow an agent" :value="focus.agentId || ''"
              @change="e => setFocus(simulationId, { agentId: e.target.value || null, eventId: null })">
        <option value="">All agents</option>
        <option v-for="(name, id) in agents" :key="id" :value="id">{{ name }}</option>
      </select>
      <span v-if="focus.agentId" class="following mono" title="Accent paths run from its records up to each block's Merkle root, the value written to Solana">
        <i class="sw accent"></i>{{ agentLeafCount }} records · {{ agentBlocks }} blocks
      </span>
      <!-- the one legend for chain state in this view: block edges and transaction dots -->
      <span class="legend states" aria-label="Chain state">
        <span v-for="(t, s) in STATE_TEXT" :key="s" :title="t"><i class="bar" :class="`s-${s}`"></i>{{ STATE_SHORT[s] }}</span>
      </span>
    </div>
    <!-- leaf kinds in the Merkle trees -->
    <div class="legend" aria-label="Record kinds">
      <span><i class="sw k-decision"></i>decision</span><span><i class="sw k-outcome"></i>outcome</span>
      <span><i class="sw k-annotation"></i>tag</span><span><i class="sw k-manifest"></i>seal</span>
      <span><i class="sw k-system"></i>setup</span><span><i class="sw k-error"></i>rejected</span>
    </div>

    <p v-if="!chain" class="muted">Loading the chain…</p>
    <ol v-else class="chain">
      <li class="genesis mono" :title="chain.run.genesis_hash ? `Genesis hash ${chain.run.genesis_hash}` : 'Local validator'">
        <span class="g-ring"></span>genesis {{ short(chain.run.genesis_hash) }}
      </li>
      <template v-for="b in chain.blocks" :key="b.batch_id">
        <li class="link" aria-hidden="true"></li>
        <li :ref="el => setRef(b.batch_id, el)" class="block"
            :class="[`s-${blockState(b)}`, { on: b.batch_id === focus.batchId, dim: focus.agentId && !hasAgent(b) }]">
          <button type="button" class="head" :title="blockTitle(b)"
                  @click="setFocus(simulationId, { batchId: b.batch_id, eventId: null })">
            <span class="height mono">#{{ pad(b.index) }}</span>
            <span class="label">{{ b.label }}</span>
            <StanceMeter v-if="b.avg_stance != null" compact :value="b.avg_stance" />
          </button>
          <BlockTree :leaves="b.leaves || []" :is-hot="belongs" :dim-others="!!focus.agentId" :agent-name="trail.agentName"
                     :selected-id="focus.eventId" @select="id => setFocus(simulationId, { eventId: id })" />
          <div class="meta mono">
            <span :title="`Merkle root ${b.root}`">{{ short(b.root) }}</span>
            <span :title="`${b.kinds.decision || 0} decisions`">{{ b.record_count }} records</span>
            <button v-for="t in b.transactions" :key="t.signature" type="button" class="tx" :class="`s-${txState(t.state)}`"
                    :title="`${STATE_TEXT[txState(t.state)]}${t.slot ? ` · slot ${t.slot}` : ''} · open the transaction`"
                    @click="setFocus(simulationId, { tx: t.signature, batchId: b.batch_id, eventId: null })">
              <i class="dot"></i>{{ short(t.signature) }}<PhArrowRight :size="11" />
            </button>
          </div>
        </li>
      </template>
      <li v-if="chain.unbatched_records" class="link pending" aria-hidden="true"></li>
      <li v-if="chain.unbatched_records" class="block ghost s-none" :title="`${chain.unbatched_records} records waiting for the round to close`">
        <div class="head static"><span class="height mono">next</span><span class="label">{{ chain.unbatched_records }} records waiting</span></div>
      </li>
    </ol>
  </div>
</template>

<script setup>
import { computed, nextTick, watch } from 'vue'
import { PhArrowRight } from '@phosphor-icons/vue'
import { focusOf, setFocus, useAuditTrail } from '../../composables/auditTrail'
import BlockTree from './BlockTree.vue'
import StanceMeter from './StanceMeter.vue'

// The whole run's chain: one card per block with its Merkle tree, linked in order.
// It reads and writes the shared focus, so it moves with the feed and the graph.
// Chain state is shown by colour only (left edge of each block, dot on each transaction).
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

const STATE_TEXT = { finalized: 'Finalized on Solana', sent: 'Sent, not final yet', failed: 'Transaction failed', none: 'Not on chain yet' }
const STATE_SHORT = { finalized: 'final', sent: 'sending', failed: 'failed', none: 'not sent' }
const txState = s => (s === 'finalized' ? 'finalized' : s === 'failed' || s === 'expired' ? 'failed' : s ? 'sent' : 'none')
function blockState (b) {
  if (b.state === 'finalized') return 'finalized'
  const txs = b.transactions || []
  if (!txs.length) return 'none'
  return txs.every(t => txState(t.state) === 'failed') ? 'failed' : 'sent'
}
function blockTitle (b) {
  const slot = b.transactions?.[0]?.slot
  return `${STATE_TEXT[blockState(b)]}${slot ? ` · slot ${slot}` : ''} · seq ${b.first_sequence}–${b.last_sequence} · open the block`
}

const pad = n => String(n).padStart(3, '0')
const short = s => (s && s.length > 14 ? `${s.slice(0, 6)}…${s.slice(-4)}` : s || '')
</script>

<style scoped>
.full-chain {
  --ok: #2F7D4F; --ok-bg: #EEF6F1; --wait: #B7791F; --wait-bg: #FBF3E4; --bad: #B42318; --bad-bg: #FBEAE8; --none: #A3A3A3; --none-bg: #F5F5F5;
  display: flex; flex-direction: column; gap: 10px; font-family: 'Space Grotesk', system-ui, sans-serif; color: #161616;
}
.s-finalized { --s: var(--ok); --s-bg: var(--ok-bg); }
.s-sent { --s: var(--wait); --s-bg: var(--wait-bg); }
.s-failed { --s: var(--bad); --s-bg: var(--bad-bg); }
.s-none { --s: var(--none); --s-bg: var(--none-bg); }
.mono { font-family: 'JetBrains Mono', monospace; }
.muted { color: #6B6B6B; font-size: 12px; margin: 0; }
.controls { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
.pick { border: 1px solid #D7D7D7; border-radius: 6px; padding: 5px 8px; font: inherit; font-size: 12px; color: #161616; min-width: 170px; background: #FFF; cursor: pointer; }
.pick:focus-visible { outline: 2px solid #D4531F; outline-offset: 1px; }
.following { display: inline-flex; align-items: center; gap: 5px; font-size: 10.5px; color: #6B6B6B; }
.legend { display: flex; flex-wrap: wrap; align-items: center; gap: 4px 10px; font-family: 'JetBrains Mono', monospace; font-size: 9.5px; color: #6B6B6B; }
.legend span { display: inline-flex; align-items: center; gap: 4px; }
.legend.states { margin-left: auto; gap: 4px 8px; }
.sw { width: 8px; height: 8px; display: inline-block; flex: none; }
.legend .bar { width: 3px; height: 10px; display: inline-block; background: var(--s); }
.sw.accent { background: #D4531F; }
.k-decision { background: #161616; } .k-outcome { background: #C4C4C4; } .k-annotation { background: #8B6FCB; }
.k-manifest { background: #3D6FB6; } .k-system { background: #9BB3CC; } .k-error { background: #B42318; }
.chain { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; }
.genesis { display: flex; align-items: center; gap: 8px; font-size: 10px; color: #6B6B6B; padding-left: 12px; }
.g-ring { width: 10px; height: 10px; border: 2px solid #161616; border-radius: 50%; background: #FFF; flex: none; }
/* the hash link between consecutive blocks */
.link { height: 12px; margin-left: 16px; border-left: 2px solid #D7D7D7; }
.link.pending { border-left-style: dashed; }
.block {
  border: 1px solid #E8E8E8; border-left: 3px solid var(--s); border-radius: 6px; background: #FFF;
  padding: 8px 10px 8px; display: flex; flex-direction: column; gap: 6px; transition: opacity .15s ease, border-color .15s ease;
}
.block.on { border-color: #D4531F; border-left-color: var(--s); box-shadow: 0 0 0 1px #D4531F; }
.block.dim { opacity: .45; }
.block.ghost { border-style: dashed; border-left-style: solid; color: #6B6B6B; }
.head { display: flex; align-items: center; gap: 8px; border: none; background: none; padding: 0; font: inherit; cursor: pointer; text-align: left; color: inherit; min-width: 0; }
.head:hover .label { text-decoration: underline; }
.head.static { cursor: default; }
.height { font-size: 13px; font-weight: 700; }
.label { font-weight: 600; font-size: 13px; flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.meta { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; font-size: 10.5px; color: #6B6B6B; }
.meta .tx { margin-left: auto; color: #161616; border: none; background: none; padding: 0; font: inherit; cursor: pointer; display: inline-flex; align-items: center; gap: 4px; }
.meta .tx:hover { color: #D4531F; }
.dot { width: 7px; height: 7px; border-radius: 50%; display: inline-block; background: var(--s); flex: none; }
@media (prefers-reduced-motion: reduce) { .block { transition: none; } }
</style>
