<template>
  <section class="chain-strip" aria-label="Solana audit chain for this simulation">
    <div class="head">
      <span class="title">Solana audit</span>
      <span class="sub">{{ subtitle }}</span>
      <span v-if="question" class="q" :title="question">Q: {{ question }}</span>
    </div>
    <div ref="row" class="blocks">
      <span v-if="!chain || !chain.blocks.length" class="empty">
        Waiting for the first round to close. Each round becomes one block, anchored by its Merkle root.
      </span>
      <template v-for="(b, i) in recent" :key="b.batch_id">
        <span v-if="i > 0" class="link" aria-hidden="true"></span>
        <button type="button" class="block" :class="blockState(b)" :title="`Open block #${pad(b.index)} · Merkle root ${b.root || b.batch_id}`"
                @click="openAudit(simulationId, { type: 'chain', focus: b.batch_id })">
          <span class="h">#{{ pad(b.index) }}<StanceMeter v-if="b.avg_stance != null" class="s" compact :value="b.avg_stance" /></span>
          <span class="l">{{ b.label }}</span>
          <span class="m"><i class="dot" :class="blockState(b)"></i>{{ b.record_count }} rec · {{ stateText(b) }}</span>
        </button>
      </template>
      <template v-if="chain && chain.unbatched_records">
        <span class="link pending" aria-hidden="true"></span>
        <span class="block ghost">
          <span class="h">next</span>
          <span class="l">{{ chain.unbatched_records }} records</span>
          <span class="m">waiting for round end</span>
        </span>
      </template>
    </div>
    <button type="button" class="open" @click="openAudit(simulationId, { type: 'chain' })">Open full chain ⛓</button>
  </section>
</template>

<script setup>
import { computed, nextTick, ref, watch } from 'vue'
import { openAudit, useAuditTrail } from '../../composables/auditTrail'
import StanceMeter from './StanceMeter.vue'

// Live strip of this simulation's audit blocks; clicking a block opens it in place.
const props = defineProps({ simulationId: { type: String, required: true } })
const trail = useAuditTrail(computed(() => props.simulationId))
const chain = trail.chain
const question = computed(() => trail.data.value?.question || '')
const row = ref(null)

const dashboard = computed(() => ({ name: 'Chain', params: { simulationId: props.simulationId } }))
const recent = computed(() => (chain.value?.blocks || []).slice(-12))
const subtitle = computed(() => {
  const run = chain.value?.run
  if (!run) return 'local validator · no records yet'
  return `${run.finalized_records}/${run.records} records finalized · ${chain.value.blocks.length} blocks · ${run.transactions} tx`
})
const pad = n => String(n).padStart(3, '0')

function blockState (b) {
  if (b.state === 'finalized') return 'finalized'
  return b.transactions.length ? 'sent' : 'pending'
}
function stateText (b) {
  if (b.state === 'finalized') return b.transactions[0]?.slot ? `slot ${b.transactions[0].slot}` : 'finalized'
  return b.transactions.length ? 'confirming' : 'not sent'
}

watch(() => chain.value?.blocks.length || 0, async (count, before) => {
  if (count > (before || 0)) {
    await nextTick()
    if (row.value) row.value.scrollLeft = row.value.scrollWidth
  }
})
</script>

<style scoped>
.chain-strip {
  flex: none; display: grid; grid-template-columns: 220px minmax(0, 1fr) auto; align-items: center; gap: 16px;
  padding: 10px 24px; border-bottom: 1px solid #EAEAEA; background: #FAFAFA;
  font-family: 'JetBrains Mono', monospace;
}
.head { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
.title { font-weight: 800; font-size: 12px; letter-spacing: .06em; text-transform: uppercase; }
.sub { font-size: 10px; color: #666; font-variant-numeric: tabular-nums; }
.q { font-size: 10px; color: #000; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-family: 'Space Grotesk', system-ui, sans-serif; }
.blocks { display: flex; align-items: center; overflow-x: auto; min-width: 0; padding: 2px 2px 6px; scrollbar-width: thin; }
.empty { font-size: 11px; color: #999; white-space: nowrap; }
.link { flex: none; width: 18px; border-top: 2px solid #000; }
.link.pending { border-top-style: dashed; border-color: #BDBDBD; }
.block {
  flex: none; display: grid; gap: 1px; padding: 5px 8px; width: 156px; text-decoration: none; color: #000; text-align: left;
  border: 2px solid #000; background: #FFF; box-shadow: 3px 3px 0 #000; font: inherit; cursor: pointer;
}
.block.pending { border-style: dashed; box-shadow: 3px 3px 0 #BDBDBD; }
.block.ghost { border: 2px dashed #BDBDBD; box-shadow: none; color: #999; cursor: default; }
.block:hover:not(.ghost) { box-shadow: 3px 3px 0 #FF5722; border-color: #FF5722; transform: translate(-1px, -1px); }
.h { font-weight: 800; font-size: 12px; display: flex; align-items: center; justify-content: space-between; gap: 6px; }
.l { font-size: 10px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.m { font-size: 10px; color: #555; display: flex; align-items: center; gap: 5px; white-space: nowrap; }
.dot { width: 7px; height: 7px; border-radius: 50%; background: #BDBDBD; display: inline-block; }
.dot.finalized { background: #4CAF50; }
.dot.sent { background: #FF9800; }
.open { font: inherit; font-size: 11px; font-weight: 700; color: #FFF; background: #000; border: 1px solid #000; padding: 7px 12px; text-decoration: none; white-space: nowrap; cursor: pointer; }
.open:hover { background: #FF5722; border-color: #FF5722; }
.block:focus-visible, .open:focus-visible { outline: 2px solid #FF5722; outline-offset: 2px; }
@media (max-width: 900px) { .chain-strip { grid-template-columns: minmax(0, 1fr); padding: 10px 16px; } }
</style>
