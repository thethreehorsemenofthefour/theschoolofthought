<template>
  <Teleport to="body">
    <Transition name="drawer">
      <div v-if="auditPanel.open" class="audit-layer" @keydown.esc="closeAudit">
        <div class="backdrop" @click="closeAudit"></div>
        <aside ref="panel" class="audit-drawer" :class="{ wide: view.type === 'chain' }" role="dialog" aria-modal="true" :aria-label="title" tabindex="-1">
          <header class="bar">
            <button v-if="auditPanel.stack.length > 1" class="icon-btn" title="Back" @click="backAudit">←</button>
            <div class="bar-title">
              <span class="eyebrow">Solana audit</span>
              <span class="name">{{ title }}</span>
            </div>
            <button class="icon-btn" title="Close (Esc)" @click="closeAudit">✕</button>
          </header>

          <div class="body">
            <p v-if="!trail.hasTrail.value" class="muted">This simulation has no audit trail yet.</p>

            <!-- ============ the whole chain ============ -->
            <template v-else-if="view.type === 'chain'">
              <FullChain :key="`${view.agent ?? ''}-${view.focus ?? ''}`" :simulation-id="auditPanel.simulationId"
                         :agent-id="view.agent ?? null" :focus="view.focus ?? null" />
              <router-link class="dash-link" :to="{ name: 'Chain', params: { simulationId: auditPanel.simulationId } }" @click="closeAudit">
                Open the standalone dashboard ↗
              </router-link>
            </template>

            <!-- ============ one record ============ -->
            <template v-else-if="view.type === 'record'">
              <template v-if="decision">
                <section class="who">
                  <button class="agent-link" @click="pushAudit({ type: 'agent', id: decision.agent_id })">
                    <span class="avatar">{{ (agentName(decision) || 'A')[0] }}</span>{{ agentName(decision) }}
                  </button>
                  <span class="chip">{{ platformName(decision.platform) }}</span>
                  <span class="chip">R{{ decision.round }}</span>
                  <span class="chip dark">{{ decision.action }}</span>
                </section>
                <p v-if="decision.content" class="quote">{{ decision.content }}</p>

                <section class="card">
                  <h4>Why the agent did it <small>{{ decision.summary_source === 'system' ? 'system event' : 'stated by the agent' }}</small></h4>
                  <p class="lead">{{ decision.decision_summary }}</p>
                  <ul v-if="decision.selection_reasons?.length" class="ticks">
                    <li v-for="r in decision.selection_reasons" :key="r">{{ r }}</li>
                  </ul>
                  <template v-if="decision.salient_observations?.length">
                    <h5>Noticed</h5>
                    <ul class="dots"><li v-for="o in decision.salient_observations" :key="o">{{ o }}</li></ul>
                  </template>
                  <details v-if="detail?.reasoning" class="reasoning">
                    <summary>Exposed reasoning · {{ detail.reasoning.chars }} chars, kept off-chain (hash anchored)</summary>
                    <pre>{{ detail.reasoning.text }}</pre>
                  </details>
                </section>

                <section v-if="decision.annotation" class="card">
                  <h4>Observer tags <small>{{ decision.annotation.model }}</small></h4>
                  <StanceMeter :value="decision.annotation.stance" />
                  <ul class="dots"><li v-for="p in decision.annotation.main_points" :key="p">{{ p }}</li></ul>
                  <div v-if="decision.annotation.assumptions?.length" class="assumptions">
                    <span class="k">Relies on</span>
                    <span v-for="a in decision.annotation.assumptions" :key="a" class="assumption" :title="assumptionText(a)">
                      <b>{{ a }}</b> {{ assumptionText(a) }}
                    </span>
                  </div>
                </section>

                <section v-if="decision.outcome" class="card compact">
                  <h4>Outcome</h4>
                  <span class="chip" :class="decision.outcome.success === false ? 'bad' : 'good'">
                    {{ decision.outcome.known ? (decision.outcome.success === false ? 'failed' : 'executed') : 'unknown (run interrupted)' }}
                  </span>
                  <span v-for="(v, k) in createdIds(decision.outcome.result)" :key="k" class="chip">{{ k }} {{ v }}</span>
                </section>
              </template>

              <template v-else-if="detail">
                <section class="who"><span class="chip dark">{{ detail.record.kind.replace('_', ' ') }}</span>
                  <span v-if="detail.record.platform" class="chip">{{ platformName(detail.record.platform) }}</span>
                  <span v-if="detail.record.round_num >= 0" class="chip">R{{ detail.record.round_num }}</span></section>
                <section class="card">
                  <p class="lead">{{ recordLine(detail.record) }}</p>
                  <button v-if="parentDecision" class="block-link" @click="pushAudit({ type: 'record', id: parentDecision.event_id })">
                    <span class="h">↖</span><span>{{ detail.record.kind === 'annotation' ? 'Tags' : 'Result of' }} {{ agentName(parentDecision) }}'s {{ parentDecision.action }}</span>
                    <span class="go">open decision →</span>
                  </button>
                  <details class="reasoning"><summary>Raw record (what is hashed into the Merkle tree)</summary><pre>{{ pretty(detail.record) }}</pre></details>
                </section>
              </template>
              <p v-else class="muted">Loading record…</p>

              <section class="card chain">
                <h4>On Solana</h4>
                <template v-if="anchor">
                  <button class="block-link" @click="pushAudit({ type: 'block', id: anchor.batch_id })">
                    <span class="h">#{{ pad(anchor.index) }}</span>
                    <span><i class="dot" :class="anchor.state"></i>{{ anchor.state === 'finalized' ? 'finalized' : 'waiting for finality' }}</span>
                    <span class="go">view block →</span>
                  </button>
                  <dl class="facts">
                    <dt>record id</dt><dd class="mono" :title="view.id">{{ short(view.id, 10) }}</dd>
                    <dt>Merkle root</dt><dd class="mono" :title="anchor.root">{{ short(anchor.root, 10) }}</dd>
                    <template v-if="detail?.proof">
                      <dt>leaf</dt><dd class="mono">{{ detail.proof.leaf_index + 1 }} of {{ detail.proof.leaf_count }} · {{ detail.proof.steps.length }}-step proof</dd>
                    </template>
                    <template v-if="anchor.signature">
                      <dt>transaction</dt>
                      <dd><a class="mono" :href="anchor.url" target="_blank" rel="noopener">{{ short(anchor.signature, 8) }} ↗</a>
                        <span v-if="anchor.slot" class="muted"> slot {{ anchor.slot }}</span></dd>
                    </template>
                  </dl>
                  <button class="btn primary" :disabled="verifying" @click="verify">
                    {{ verifying ? 'Checking on Solana…' : 'Verify this record on Solana' }}
                  </button>
                  <div v-if="verdict" class="verdict" :class="verdict.status">
                    <strong>{{ verdictTitle }}</strong>
                    <span v-if="verdict.reason">{{ verdict.reason }}</span>
                    <span v-if="verdict.status === 'unavailable' && /history/i.test(verdict.reason || '')">
                      The validator no longer stores this transaction. A local test validator prunes old ledger history
                      unless it is started with a larger --limit-ledger-size.</span>
                    <span v-else-if="verdict.status === 'verified'">Hash → Merkle proof → root in a finalized memo transaction.</span>
                  </div>
                </template>
                <p v-else class="muted">Not in a block yet. It is sealed with its round and anchored when the round closes.</p>
                <router-link class="dash-link" :to="{ name: 'Chain', params: { simulationId: auditPanel.simulationId }, query: { event: view.id } }" @click="closeAudit">
                  Open in chain dashboard ↗
                </router-link>
              </section>
            </template>

            <!-- ============ one block ============ -->
            <template v-else-if="view.type === 'block'">
              <p v-if="!block" class="muted">Loading block…</p>
              <template v-else>
                <section class="block-head">
                  <span class="big">#{{ pad(block.block.index) }}</span>
                  <div>
                    <div class="lbl">{{ block.block.label }}</div>
                    <div class="muted"><i class="dot" :class="block.block.state"></i>{{ block.block.state }} · {{ block.block.record_count }} records · {{ block.block.mode }} anchoring</div>
                  </div>
                </section>
                <dl class="facts card">
                  <dt>Merkle root</dt><dd class="mono" :title="block.block.root">{{ short(block.block.root, 12) }}</dd>
                  <template v-for="t in block.block.transactions" :key="t.signature">
                    <dt>transaction</dt><dd><a class="mono" :href="t.url" target="_blank" rel="noopener">{{ short(t.signature, 8) }} ↗</a>
                      <span class="muted"> {{ t.state }}{{ t.slot ? ` · slot ${t.slot}` : '' }}</span></dd>
                  </template>
                  <template v-if="block.block.avg_stance != null">
                    <dt>avg stance</dt><dd><StanceMeter :value="block.block.avg_stance" compact /></dd>
                  </template>
                </dl>
                <div v-if="block.tree" class="card tree">
                  <h4>Merkle tree <small>click a leaf</small></h4>
                  <MerkleTree :tree="block.tree" :records="block.records" @select="id => pushAudit({ type: 'record', id })" />
                </div>
                <h4 class="list-h">Records in this block</h4>
                <ul class="records">
                  <li v-for="r in block.records" :key="r.event_id">
                    <button @click="pushAudit({ type: 'record', id: r.event_id })">
                      <span class="kind" :class="r.kind">{{ r.kind.replace('_', ' ') }}</span>
                      <span class="txt">{{ recordLine(r) }}</span>
                      <StanceMeter v-if="r.kind === 'decision' && tagOf(r)" :value="tagOf(r).stance" compact />
                    </button>
                  </li>
                </ul>
              </template>
            </template>

            <!-- ============ one agent ============ -->
            <template v-else-if="view.type === 'agent'">
              <section class="block-head">
                <span class="avatar big-avatar">{{ (agentTitle || 'A')[0] }}</span>
                <div>
                  <div class="lbl">{{ agentTitle }}</div>
                  <div class="muted">{{ agentList.length }} anchored decisions<span v-if="agentFailures"> · {{ agentFailures }} turns without a valid tool call</span></div>
                </div>
              </section>
              <button type="button" class="btn primary" @click="pushAudit({ type: 'chain', agent: view.id })">
                Follow {{ agentTitle }} on the full chain →
              </button>
              <div v-if="stanceByRound.length" class="card">
                <h4>Stance on the question, by round <small>observer tags</small></h4>
                <p v-if="trail.data.value?.question" class="question">{{ trail.data.value.question }}</p>
                <svg class="spark" :viewBox="`0 0 ${sparkW} 64`" preserveAspectRatio="none" role="img" aria-label="Stance by round">
                  <line x1="0" :x2="sparkW" y1="32" y2="32" class="axis" />
                  <polyline :points="sparkPoints" class="trend" />
                  <g v-for="p in sparkDots" :key="p.round"><circle :cx="p.x" :cy="p.y" r="3.5" /><title>R{{ p.round }}: {{ p.value.toFixed(2) }}</title></g>
                </svg>
                <div class="spark-axis"><span>R{{ stanceByRound[0].round }}</span><span>+1 for · −1 against</span><span>R{{ stanceByRound[stanceByRound.length - 1].round }}</span></div>
              </div>
              <div v-if="topAssumptions.length" class="card">
                <h4>Assumptions it leaned on</h4>
                <div class="assumptions">
                  <span v-for="a in topAssumptions" :key="a.id" class="assumption" :title="assumptionText(a.id)"><b>{{ a.id }}</b> ×{{ a.n }} {{ assumptionText(a.id) }}</span>
                </div>
              </div>
              <div class="chain-head">
                <h4 class="list-h">Decision chain <small>each block hash-links to the one before</small></h4>
                <div v-if="agentPlatforms.length > 1" class="tabs">
                  <button v-for="p in agentPlatforms" :key="p" type="button" :class="{ on: chainPlatform === p }" @click="chainPlatform = p">
                    {{ platformName(p) }} · {{ agentList.filter(d => d.platform === p).length }}
                  </button>
                </div>
              </div>
              <DecisionChain :decisions="chainDecisions" :platform="chainPlatform" @select="id => pushAudit({ type: 'record', id })" />
            </template>
          </div>
        </aside>
      </div>
    </Transition>
  </Teleport>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { getAuditEvent, getBlock, verifyEvent } from '../../api/audit'
import { auditPanel, backAudit, closeAudit, pushAudit, useAuditTrail } from '../../composables/auditTrail'
import DecisionChain from './DecisionChain.vue'
import FullChain from './FullChain.vue'
import MerkleTree from './MerkleTree.vue'
import StanceMeter from './StanceMeter.vue'

const trail = useAuditTrail(computed(() => auditPanel.simulationId))
const panel = ref(null)
const view = computed(() => auditPanel.stack[auditPanel.stack.length - 1] || {})

const detail = ref(null)
const block = ref(null)
const verifying = ref(false)
const verdict = ref(null)

const decision = computed(() => view.value.type === 'record' ? trail.index.value.byId.get(view.value.id) || null : null)
const anchor = computed(() => {
  if (decision.value?.block) return decision.value.block
  const batch = detail.value?.batch
  if (!batch) return null
  const fromChain = trail.chain.value?.blocks?.find(b => b.batch_id === batch.batch_id)
  return {
    index: fromChain ? fromChain.index : '?', batch_id: batch.batch_id, state: batch.state, root: batch.root,
    signature: detail.value.receipts?.[0]?.signature || fromChain?.transactions?.[0]?.signature,
    url: detail.value.receipts?.[0]?.url || fromChain?.transactions?.[0]?.url,
    slot: fromChain?.transactions?.[0]?.slot
  }
})
// Outcomes and annotations point at the decision they belong to.
const parentDecision = computed(() => {
  const id = detail.value?.record?.decision_id
  return id ? trail.index.value.byId.get(id) || null : null
})

const title = computed(() => {
  if (view.value.type === 'chain') return view.value.agent != null ? `Full chain · following ${trail.data.value?.agents?.[String(view.value.agent)] || 'agent'}` : 'Full chain'
  if (view.value.type === 'block') return block.value ? `Block #${pad(block.value.block.index)}` : 'Block'
  if (view.value.type === 'agent') return agentTitle.value || 'Agent'
  if (decision.value) return `${decision.value.action} · ${agentName(decision.value)}`
  return 'Record'
})

watch(view, async v => {
  detail.value = null
  verdict.value = null
  if (v.type === 'record') {
    try { detail.value = (await getAuditEvent(auditPanel.simulationId, v.id)).data } catch (e) { detail.value = null }
  } else if (v.type === 'block') {
    block.value = null
    try { block.value = (await getBlock(auditPanel.simulationId, v.id)).data } catch (e) { block.value = null }
  }
}, { immediate: true })

watch(() => auditPanel.open, async open => { if (open) { await nextTick(); panel.value?.focus() } })

async function verify () {
  verifying.value = true
  try {
    verdict.value = (await verifyEvent(auditPanel.simulationId, undefined, view.value.id)).data
  } catch (e) {
    verdict.value = { status: 'unavailable', reason: e.message }
  } finally { verifying.value = false }
}
const verdictTitle = computed(() => ({
  verified: 'Verified on Solana', mismatch: 'Does not match the chain', pending: 'Not final yet', unavailable: 'Could not check'
}[verdict.value?.status] || verdict.value?.status))

// ---- agent view ----
const agentId = computed(() => view.value.type === 'agent' ? String(view.value.id) : null)
const agentList = computed(() => agentId.value ? trail.agentDecisions(agentId.value) : [])
// Each platform keeps its own hash chain per agent, so the chain is drawn per platform.
const agentPlatforms = computed(() => [...new Set(agentList.value.map(d => d.platform))])
const chainPlatform = ref('')
watch(agentPlatforms, ps => {
  if (!ps.includes(chainPlatform.value)) {
    const counts = ps.map(p => [p, agentList.value.filter(d => d.platform === p).length]).sort((a, b) => b[1] - a[1])
    chainPlatform.value = counts[0]?.[0] || ''
  }
}, { immediate: true })
const chainDecisions = computed(() => agentList.value.filter(d => d.platform === chainPlatform.value))
const agentTitle = computed(() => agentId.value ? (trail.data.value?.agents?.[agentId.value] || agentList.value[0]?.agent || `Agent ${agentId.value}`) : '')
const agentFailures = computed(() => agentId.value ? trail.index.value.errorsByAgent.get(agentId.value) || 0 : 0)
const stanceByRound = computed(() => {
  const rounds = new Map()
  for (const d of agentList.value) {
    const s = d.annotation?.stance
    if (typeof s !== 'number') continue
    if (!rounds.has(d.round)) rounds.set(d.round, [])
    rounds.get(d.round).push(s)
  }
  return [...rounds.entries()].sort((a, b) => a[0] - b[0]).map(([round, xs]) => ({ round, value: xs.reduce((a, b) => a + b, 0) / xs.length }))
})
const sparkW = 320
const sparkDots = computed(() => {
  const pts = stanceByRound.value
  const n = Math.max(pts.length - 1, 1)
  return pts.map((p, i) => ({ ...p, x: pts.length === 1 ? sparkW / 2 : 8 + (i / n) * (sparkW - 16), y: 32 - p.value * 26 }))
})
const sparkPoints = computed(() => sparkDots.value.map(p => `${p.x},${p.y}`).join(' '))
const topAssumptions = computed(() => {
  const counts = new Map()
  for (const d of agentList.value) for (const a of d.annotation?.assumptions || []) counts.set(a, (counts.get(a) || 0) + 1)
  return [...counts.entries()].sort((a, b) => b[1] - a[1]).map(([id, n]) => ({ id, n }))
})

// ---- helpers ----
const pad = n => typeof n === 'number' ? String(n).padStart(3, '0') : n
const short = (s, n = 6) => !s ? '—' : s.length <= n * 2 + 1 ? s : `${s.slice(0, n)}…${s.slice(-4)}`
const platformName = p => ({ twitter: 'Info Plaza', reddit: 'Topic Community' }[p] || p || 'system')
const agentName = d => d.agent || trail.data.value?.agents?.[String(d.agent_id)] || (d.agent_id != null ? `Agent ${d.agent_id}` : 'System')
const assumptionText = id => trail.data.value?.assumptions?.find(a => a.id === id)?.text || ''
const createdIds = result => Object.fromEntries(Object.entries(result || {}).filter(([k, v]) => k !== 'success' && v != null && k.endsWith('id')))
const pretty = r => JSON.stringify(r, null, 2)
const tagOf = r => trail.index.value.byId.get(r.event_id)?.annotation || block.value?.annotations?.[r.event_id] || null
function recordLine (r) {
  if (r.kind === 'decision') return `${agentName(r)} · ${r.action} — ${r.decision_summary || ''}`
  if (r.kind === 'annotation') return (r.main_points || [])[0] || 'observer tags'
  if (r.kind === 'assumption') return `${r.assumption_id}: ${r.text}`
  if (r.kind === 'question') return r.text
  if (r.kind === 'outcome') return `${r.action} ${r.success === false ? 'failed' : 'executed'}`
  if (r.kind === 'capture_error') return r.reason
  if (r.kind === 'round_manifest') return `${platformName(r.platform)} round ${r.round_num} sealed · ${r.record_count} records`
  if (r.kind === 'run_start') return `Run started · ${(r.agents || []).length} agents`
  if (r.kind === 'recovery_manifest') return `Run closed after an interruption · ${r.unknown_outcomes ?? 0} unknown outcomes`
  if (r.kind === 'outcome_unknown') return `${r.action || 'Action'} outcome unknown: ${r.reason || 'run interrupted'}`
  if (r.kind === 'annotation_error') return r.reason
  return r.platform ? platformName(r.platform) : r.kind.replace('_', ' ')
}

function onKey (e) { if (e.key === 'Escape' && auditPanel.open) closeAudit() }
onMounted(() => window.addEventListener('keydown', onKey))
onBeforeUnmount(() => window.removeEventListener('keydown', onKey))
</script>

<style scoped>
.audit-layer { position: fixed; inset: 0; z-index: 2000; }
.backdrop { position: absolute; inset: 0; background: rgba(0, 0, 0, .18); }
.audit-drawer {
  position: absolute; top: 0; right: 0; bottom: 0; width: min(460px, 100vw); background: #FFF;
  border-left: 2px solid #000; box-shadow: -8px 0 0 rgba(0, 0, 0, .08); display: flex; flex-direction: column;
  font-family: 'Space Grotesk', system-ui, sans-serif; color: #000; outline: none;
}
.audit-drawer.wide { width: min(860px, 100vw); }
.bar { display: flex; align-items: center; gap: 10px; padding: 12px 16px; border-bottom: 1px solid #000; }
.bar-title { flex: 1; min-width: 0; display: flex; flex-direction: column; }
.eyebrow { font-family: 'JetBrains Mono', monospace; font-size: 10px; letter-spacing: .1em; text-transform: uppercase; color: #FF5722; }
.name { font-weight: 700; font-size: 15px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.icon-btn { border: 1px solid #000; background: #FFF; width: 30px; height: 30px; cursor: pointer; font-size: 14px; flex: none; }
.icon-btn:hover { background: #000; color: #FFF; }
.body { flex: 1; overflow-y: auto; padding: 16px; display: flex; flex-direction: column; gap: 14px; }
.body > * { flex-shrink: 0; }
.muted { color: #777; font-size: 12px; }
.mono { font-family: 'JetBrains Mono', monospace; }
.who { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; }
.agent-link { display: inline-flex; align-items: center; gap: 8px; border: none; background: none; font: inherit; font-weight: 700; cursor: pointer; padding: 0; margin-right: 4px; }
.agent-link:hover { text-decoration: underline; }
.avatar { width: 24px; height: 24px; display: inline-grid; place-items: center; background: #000; color: #FFF; font-size: 12px; font-weight: 700; }
.big-avatar { width: 44px; height: 44px; font-size: 20px; }
.chip { font-family: 'JetBrains Mono', monospace; font-size: 10px; border: 1px solid #CCC; padding: 2px 6px; text-transform: uppercase; }
.chip.dark { background: #000; color: #FFF; border-color: #000; }
.chip.good { border-color: #2E7D32; color: #2E7D32; }
.chip.bad { border-color: #C62828; color: #C62828; }
.quote { font-size: 14px; line-height: 1.5; border-left: 3px solid #000; padding: 2px 0 2px 12px; }
.card { border: 1px solid #E0E0E0; padding: 12px; display: flex; flex-direction: column; gap: 8px; }
.card.compact { flex-direction: row; flex-wrap: wrap; align-items: center; }
.card.compact h4 { width: 100%; }
.card.chain { border: 2px solid #000; box-shadow: 4px 4px 0 #000; }
h4 { font-size: 11px; letter-spacing: .08em; text-transform: uppercase; font-family: 'JetBrains Mono', monospace; display: flex; justify-content: space-between; gap: 8px; }
h4 small { text-transform: none; letter-spacing: 0; color: #999; font-weight: 400; }
h5 { font-size: 11px; color: #666; font-weight: 600; margin-top: 2px; }
.lead { font-size: 14px; line-height: 1.45; font-weight: 500; }
.ticks, .dots { padding-left: 18px; font-size: 13px; line-height: 1.45; display: flex; flex-direction: column; gap: 3px; }
.ticks li::marker { content: '✓  '; color: #2E7D32; }
.reasoning summary { cursor: pointer; font-size: 12px; color: #555; }
.reasoning pre, .raw { white-space: pre-wrap; font-size: 11px; background: #FAFAFA; border: 1px solid #EEE; padding: 8px; max-height: 280px; overflow: auto; font-family: 'JetBrains Mono', monospace; }
.assumptions { display: flex; flex-direction: column; gap: 4px; }
.assumptions .k { font-size: 11px; color: #666; }
.assumption { font-size: 12px; line-height: 1.35; }
.assumption b { font-family: 'JetBrains Mono', monospace; border: 1px solid #000; padding: 0 4px; margin-right: 4px; font-size: 10px; }
.question { font-size: 12px; color: #444; font-style: italic; }
.block-link { display: flex; align-items: center; gap: 12px; border: 1px solid #000; background: #FFF; padding: 8px 10px; cursor: pointer; font: inherit; text-align: left; }
.block-link:hover { background: #FFF3EE; border-color: #FF5722; }
.block-link .h { font-family: 'JetBrains Mono', monospace; font-weight: 800; }
.block-link .go { margin-left: auto; font-size: 12px; color: #FF5722; }
.facts { display: grid; grid-template-columns: 110px minmax(0, 1fr); gap: 4px 10px; font-size: 12px; margin: 0; }
.facts dt { color: #777; }
.facts dd { margin: 0; min-width: 0; overflow-wrap: anywhere; }
.facts a { color: #000; }
.dot { width: 8px; height: 8px; border-radius: 50%; background: #BDBDBD; display: inline-block; margin-right: 6px; flex: none; }
.dot.finalized { background: #4CAF50; }
.dot.sent, .dot.confirmed, .dot.published { background: #FF9800; }
.btn { border: 2px solid #000; background: #FFF; padding: 9px 12px; font: inherit; font-weight: 700; cursor: pointer; }
.btn.primary { background: #000; color: #FFF; }
.btn.primary:hover:not(:disabled) { background: #FF5722; border-color: #FF5722; }
.btn:disabled { opacity: .6; cursor: progress; }
.verdict { display: flex; flex-direction: column; gap: 2px; padding: 8px 10px; font-size: 12px; border: 1px solid; }
.verdict.verified { background: #EAF7EC; border-color: #2E7D32; color: #1B5E20; }
.verdict.mismatch, .verdict.unavailable { background: #FDECEA; border-color: #C62828; color: #B71C1C; }
.verdict.pending { background: #FFF6E5; border-color: #FF9800; color: #8A5300; }
.dash-link { font-size: 12px; color: #000; align-self: flex-start; }
.block-head { display: flex; align-items: center; gap: 14px; }
.block-head .big { font-family: 'JetBrains Mono', monospace; font-size: 30px; font-weight: 800; }
.block-head .lbl { font-weight: 700; }
.tree { overflow: hidden; }
.tree :deep(.tree-scroll) { overflow-x: auto; }
.list-h { margin-top: 4px; }
.chain-head { display: flex; flex-direction: column; gap: 8px; }
.tabs { display: flex; gap: 6px; flex-wrap: wrap; }
.tabs button { border: 1px solid #000; background: #FFF; padding: 4px 8px; font-family: 'JetBrains Mono', monospace; font-size: 10px; cursor: pointer; }
.tabs button.on { background: #000; color: #FFF; }
.records { list-style: none; padding: 0; margin: 0; display: flex; flex-direction: column; border-top: 1px solid #EEE; }
.records li button {
  width: 100%; display: flex; align-items: center; gap: 8px; padding: 8px 2px; border: none; border-bottom: 1px solid #EEE;
  background: #FFF; font: inherit; font-size: 12px; text-align: left; cursor: pointer;
}
.records li button:hover { background: #FFF3EE; }
.kind { flex: none; font-family: 'JetBrains Mono', monospace; font-size: 9px; text-transform: uppercase; border: 1px solid #000; padding: 1px 5px; max-width: 130px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.kind.decision { background: #000; color: #FFF; }
.kind.annotation { border-color: #FF5722; color: #FF5722; }
.kind.capture_error, .kind.annotation_error { border-color: #C62828; color: #C62828; }
.txt { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.spark { width: 100%; height: 64px; }
.spark .axis { stroke: #DDD; stroke-dasharray: 3 3; }
.spark .trend { fill: none; stroke: #FF5722; stroke-width: 2; vector-effect: non-scaling-stroke; }
.spark circle { fill: #000; }
.spark-axis { display: flex; justify-content: space-between; font-size: 10px; color: #999; font-family: 'JetBrains Mono', monospace; }
.drawer-enter-active, .drawer-leave-active { transition: opacity .18s ease; }
.drawer-enter-active .audit-drawer, .drawer-leave-active .audit-drawer { transition: transform .22s cubic-bezier(.2, .8, .2, 1); }
.drawer-enter-from, .drawer-leave-to { opacity: 0; }
.drawer-enter-from .audit-drawer, .drawer-leave-to .audit-drawer { transform: translateX(40px); }
@media (prefers-reduced-motion: reduce) { .drawer-enter-active .audit-drawer, .drawer-leave-active .audit-drawer { transition: none; } }
</style>
