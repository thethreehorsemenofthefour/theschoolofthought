<template>
  <div class="tx-page">
    <header class="topbar">
      <router-link to="/" class="brand"><BrandMark /> <span>/ TRANSACTION</span></router-link>
      <div class="links">
        <router-link v-if="sim" class="btn" :to="{ name: 'Chain', params: { simulationId: sim } }">Chain dashboard</router-link>
        <router-link v-if="sim && !sim.startsWith('test-') && !sim.startsWith('demo-')" class="btn"
                     :to="{ name: 'SimulationRun', params: { simulationId: sim } }"><PhArrowLeft :size="14" weight="bold" />Back to run</router-link>
      </div>
    </header>
    <main class="content">
      <TxDetail v-if="sim" :simulation-id="sim" :signature="signature" :embedded="false" />
      <p v-else class="muted">Open this page from a simulation's chain so the transaction can be matched to its block.</p>
    </main>
  </div>
</template>

<script setup>
import BrandMark from '../components/BrandMark.vue'
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import { PhArrowLeft } from '@phosphor-icons/vue'
import TxDetail from '../components/chain/TxDetail.vue'

// Standalone view of one anchoring transaction: /tx/<signature>?sim=<simulation id>
defineProps({ signature: { type: String, required: true } })
const route = useRoute()
const sim = computed(() => (typeof route.query.sim === 'string' ? route.query.sim : ''))
</script>

<style scoped>
.tx-page { min-height: 100vh; background: #FFF; color: #000; font-family: 'Space Grotesk', system-ui, sans-serif; }
.topbar { display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap; padding: 14px 24px; border-bottom: 2px solid #000; }
.brand { font-weight: 800; letter-spacing: .04em; color: #000; text-decoration: none; }
.brand span { color: #999; font-weight: 500; }
.links { display: flex; gap: 8px; flex-wrap: wrap; }
.btn { border: 2px solid #000; background: #FFF; color: #000; padding: 6px 12px; font-size: 13px; font-weight: 700; text-decoration: none; display: inline-flex; align-items: center; gap: 6px; }
.btn:hover { background: #000; color: #FFF; }
.content { max-width: 760px; margin: 0 auto; padding: 24px 16px 48px; }
.muted { color: #888; font-size: 13px; }
</style>
