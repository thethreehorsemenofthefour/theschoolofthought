<template>
  <!-- With a simulation: open its full chain in the side panel; otherwise list all chains -->
  <button v-if="simulationId" type="button" class="chain-link" :title="title" @click="openAudit(simulationId, { type: 'chain' })">
    <span class="dot" :class="state"></span>
    <PhLinkSimple class="icon" :size="14" aria-hidden="true" />
    <span class="text">Chain</span>
    <span v-if="count" class="count">{{ count }}</span>
  </button>
  <router-link v-else :to="target" class="chain-link" :title="title">
    <span class="dot" :class="state"></span>
    <PhLinkSimple class="icon" :size="14" aria-hidden="true" />
    <span class="text">Chain</span>
  </router-link>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { PhLinkSimple } from '@phosphor-icons/vue'
import { peekChain } from '../../api/audit'
import { openAudit } from '../../composables/auditTrail'

// Header link to the Solana audit dashboard, with a live finalized/total count.
const props = defineProps({ simulationId: { type: String, default: '' } })
const chain = ref(null)
let timer = null

const target = computed(() => (props.simulationId
  ? { name: 'Chain', params: { simulationId: props.simulationId } }
  : { name: 'Chain' }))
const count = computed(() => (chain.value?.run?.records
  ? `${chain.value.run.finalized_records}/${chain.value.run.records}`
  : ''))
const state = computed(() => {
  const run = chain.value?.run
  if (!run || !run.records) return 'idle'
  return run.finalized_records === run.records ? 'finalized' : 'pending'
})
const title = computed(() => (chain.value
  ? `${chain.value.blocks.length} blocks · ${count.value} records finalized on Solana`
  : 'Agent decisions anchored on Solana'))

async function load () { chain.value = await peekChain(props.simulationId) }

onMounted(() => { load(); timer = setInterval(() => { if (!document.hidden) load() }, 5000) })
onBeforeUnmount(() => clearInterval(timer))
watch(() => props.simulationId, load)
</script>

<style scoped>
.chain-link {
  display: inline-flex; align-items: center; gap: 6px; padding: 4px 8px; flex: none;
  border: 1px solid #000; color: #000; background: #FFF; text-decoration: none; white-space: nowrap; cursor: pointer;
  font-family: 'JetBrains Mono', monospace; font-size: 12px;
}
.chain-link:hover { background: #000; color: #FFF; }
.chain-link:focus-visible { outline: 2px solid #FF5722; outline-offset: 2px; }
.icon { flex: none; }
.dot { width: 8px; height: 8px; border-radius: 50%; background: #BDBDBD; }
.dot.finalized { background: #4CAF50; }
.dot.pending { background: #FF9800; animation: pulse 1.2s infinite; }
.count { color: #666; font-variant-numeric: tabular-nums; }
.chain-link:hover .count { color: #CCC; }
@media (max-width: 1500px) { .count { display: none; } }
@keyframes pulse { 50% { opacity: .35; } }
@media (prefers-reduced-motion: reduce) { .dot.pending { animation: none; } }
</style>
