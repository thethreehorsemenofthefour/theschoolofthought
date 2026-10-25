<template>
  <Transition name="dock">
    <aside v-if="inspector.open && sim" class="inspector" :class="{ wide: inspector.wide }" aria-label="Solana audit inspector">
      <!-- breadcrumb: widen the focus by clicking a level -->
      <header class="bar">
        <nav class="crumbs" aria-label="Focus">
          <button type="button" class="crumb" :class="{ on: level === 'overview' }" @click="clearFocus(sim)">
            {{ runs.isCurrent.value ? 'This run' : 'Earlier run' }}
          </button>
          <template v-if="focus.agentId">
            <span class="sep">›</span>
            <button type="button" class="crumb" :class="{ on: level === 'agent' }" @click="clearFocus(sim, ['batchId', 'eventId'])">
              {{ trail.agentName(focus.agentId) }}
            </button>
          </template>
          <template v-if="block">
            <span class="sep">›</span>
            <button type="button" class="crumb" :class="{ on: level === 'block' }" @click="clearFocus(sim, ['eventId'])">
              {{ blockName(block) }}
            </button>
          </template>
          <template v-if="focus.eventId">
            <span class="sep">›</span>
            <button type="button" class="crumb" :class="{ on: level === 'record' }" @click="clearFocus(sim, [])">
              {{ decision ? decision.action.replace('_', ' ').toLowerCase() : 'record' }}
            </button>
          </template>
          <template v-if="focus.tx">
            <span class="sep">›</span>
            <span class="crumb on">transaction</span>
          </template>
        </nav>
        <button type="button" class="icon" :title="inspector.wide ? 'Narrower' : 'Wider'" @click="inspector.wide = !inspector.wide">{{ inspector.wide ? '⇥' : '⇤' }}</button>
        <button type="button" class="icon" title="Close" @click="closeInspector">✕</button>
      </header>

      <div class="body">
        <p v-if="!trail.hasTrail.value" class="muted">No audit trail for this run yet. Records appear as agents act; each round closes into a block on Solana.</p>

        <!-- ================= transaction ================= -->
        <TxDetail v-else-if="level === 'tx'" :simulation-id="sim" :signature="focus.tx" />

        <!-- ================= record ================= -->
        <template v-else-if="level === 'record'">
          <template v-if="decision">
            <section class="who">
              <button type="button" class="agent-link" @click="setFocus(sim, { agentId: String(decision.agent_id), eventId: null, batchId: null })">
                <span class="avatar">{{ (trail.agentName(decision.agent_id) || 'A')[0] }}</span>{{ trail.agentName(decision.agent_id) }}
              </button>
              <span class="chip">{{ worldName(decision.platform) }}</span>
              <span class="chip">R{{ decision.round }}</span>
              <span class="chip dark">{{ decision.action }}</span>
            </section>
            <p v-if="decision.content" class="quote">{{ decision.content }}</p>
            <section class="card">
              <h4>Why <small>{{ decision.summary_source === 'system' ? 'system event' : 'stated by the agent' }}</small></h4>
              <p class="lead">{{ decision.decision_summary }}</p>
              <ul v-if="decision.selection_reasons?.length" class="ticks"><li v-for="r in decision.selection_reasons" :key="r">{{ r }}</li></ul>
              <template v-if="decision.salient_observations?.length">
                <h5>Noticed</h5>
                <ul class="dots"><li v-for="o in decision.salient_observations" :key="o">{{ o }}</li></ul>
              </template>
              <details v-if="detail?.reasoning" class="raw-box">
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
                <span v-for="a in decision.annotation.assumptions" :key="a" class="assumption"><b>{{ a }}</b>{{ assumptionText(a) }}</span>
              </div>
            </section>
          </template>
          <section v-if="decision && reactionsOf(decision.event_id).length" class="card">
            <h4>Who it affected <small>{{ cascadeSize(decision.event_id) }} reactions downstream</small></h4>
            <InfluenceTree :simulation-id="sim" :roots="reactionsOf(decision.event_id)" />
          </section>
          <section v-if="detail && !decision" class="card">
            <h4>{{ detail.record.kind.replace('_', ' ') }}</h4>
            <p class="lead">{{ recordLine(detail.record) }}</p>
            <button v-if="parentDecision" type="button" class="row-link" @click="setFocus(sim, { eventId: parentDecision.event_id })">
              ↖ belongs to {{ trail.agentName(parentDecision.agent_id) }}'s {{ parentDecision.action }}
            </button>
          </section>
          <p v-if="!decision && !detail" class="muted">Loading record…</p>

          <section class="card chain-card">
            <h4>On Solana</h4>
            <template v-if="anchorBlock">
              <button type="button" class="row-link block-link" @click="setFocus(sim, { batchId: anchorBlock.batch_id, eventId: null })">
                <b class="mono">#{{ pad(anchorBlock.index) }}</b> {{ blockName(anchorBlock) }} · <i class="dot" :class="anchorBlock.state"></i>{{ anchorBlock.state }}
              </button>
              <BlockTree v-if="anchorFull" :leaves="anchorFull.leaves || []" :selected-id="focus.eventId" :agent-name="trail.agentName"
                         @select="id => setFocus(sim, { eventId: id })" />
              <dl class="facts">
                <dt>record id</dt><dd class="mono" :title="focus.eventId">{{ short(focus.eventId, 10) }}</dd>
                <dt>Merkle root</dt><dd class="mono" :title="anchorBlock.root">{{ short(anchorBlock.root, 10) }}</dd>
                <template v-if="detail?.proof"><dt>proof</dt><dd class="mono">leaf {{ detail.proof.leaf_index + 1 }} of {{ detail.proof.leaf_count }} · {{ detail.proof.steps.length }} steps</dd></template>
                <template v-if="anchorTx">
                  <dt>transaction</dt>
                  <dd><button type="button" class="tx-link mono" title="Open the transaction" @click="setFocus(sim, { tx: anchorTx.signature })">{{ short(anchorTx.signature, 8) }} →</button>
                    <span v-if="anchorTx.slot" class="muted"> slot {{ anchorTx.slot }}</span></dd>
                </template>
              </dl>
              <button type="button" class="btn primary" :disabled="verifying" @click="verify">{{ verifying ? 'Checking on Solana…' : 'Verify on Solana' }}</button>
              <div v-if="verdict" class="verdict" :class="verdict.status">
                <strong>{{ verdictTitle }}</strong>
                <span v-if="verdict.reason">{{ verdict.reason }}</span>
                <span v-else-if="verdict.status === 'verified'">Record hash → Merkle proof → root in a finalized memo transaction.</span>
              </div>
            </template>
            <p v-else class="muted">Not in a block yet: it is sealed when its round closes.</p>
          </section>
        </template>

        <!-- ================= block ================= -->
        <template v-else-if="level === 'block'">
          <section class="block-head">
            <span class="big mono">#{{ pad(block.index) }}</span>
            <div>
              <div class="lbl">{{ block.label }}</div>
              <div class="muted"><i class="dot" :class="block.state"></i>{{ block.state }} · {{ block.record_count }} records · {{ block.mode }} anchoring</div>
            </div>
          </section>
          <section class="card">
            <h4>Merkle tree <small>{{ focus.agentId ? `${trail.agentName(focus.agentId)}'s records in orange` : 'click a leaf' }}</small></h4>
            <BlockTree :leaves="block.leaves || []" :is-hot="belongs" :dim-others="!!focus.agentId" :agent-name="trail.agentName"
                       @select="id => setFocus(sim, { eventId: id })" />
            <dl class="facts">
              <dt>Merkle root</dt><dd class="mono" :title="block.root">{{ short(block.root, 12) }}</dd>
              <template v-for="t in block.transactions" :key="t.signature">
                <dt>transaction</dt><dd><button type="button" class="tx-link mono" title="Open the transaction" @click="setFocus(sim, { tx: t.signature })">{{ short(t.signature, 8) }} →</button>
                  <span class="muted"> {{ t.state }}{{ t.slot ? ` · slot ${t.slot}` : '' }}</span></dd>
              </template>
              <template v-if="block.avg_stance != null"><dt>avg stance</dt><dd><StanceMeter compact :value="block.avg_stance" /></dd></template>
            </dl>
          </section>
          <h4 class="list-h">{{ focus.agentId ? `${trail.agentName(focus.agentId)} in this block` : 'Records in this block' }}</h4>
          <ul class="records">
            <li v-for="l in blockRecords" :key="l.id">
              <button type="button" @click="setFocus(sim, { eventId: l.id })">
                <span class="kind" :class="l.kind">{{ l.kind.replace('_', ' ') }}</span>
                <span class="txt">{{ leafLine(l) }}</span>
                <StanceMeter v-if="l.kind === 'annotation' && l.stance != null" compact :value="l.stance" />
              </button>
            </li>
          </ul>
        </template>

        <!-- ================= agent ================= -->
        <template v-else-if="level === 'agent'">
          <section class="block-head">
            <span class="avatar big-avatar">{{ (trail.agentName(focus.agentId) || 'A')[0] }}</span>
            <div>
              <div class="lbl">{{ trail.agentName(focus.agentId) }}</div>
              <div class="muted">{{ agentList.length }} decisions on chain<span v-if="agentFailures"> · {{ agentFailures }} turns without a valid tool call</span></div>
            </div>
          </section>
          <section v-if="focus.entity && focus.entity.agentId === focus.agentId && focus.entity.summary" class="card">
            <h4>Profile <small><i class="type-dot" :style="{ background: focus.entity.color }"></i>{{ focus.entity.type }} · knowledge graph</small></h4>
            <p class="profile">{{ focus.entity.summary }}</p>
          </section>
          <section v-if="agentRounds.length" class="card">
            <h4>Stance by round <small>click a bar to focus that round</small></h4>
            <StanceBars :rounds="agentRounds" @pick="pickRound" />
          </section>
          <section v-if="agentAssumptions.length" class="card">
            <h4>Assumptions it relied on</h4>
            <div class="assumptions">
              <span v-for="a in agentAssumptions" :key="a.id" class="assumption"><b>{{ a.id }}</b>×{{ a.n }} {{ assumptionText(a.id) }}</span>
            </div>
          </section>
          <section v-if="dependsOn.length || influenced.length" class="card">
            <h4>Influence <small>what it reacted to · % of the reacting agent's decisions</small></h4>
            <div v-if="dependsOn.length" class="dep-group">
              <span class="k">Depended on</span>
              <button v-for="e in dependsOn" :key="`d${e.source}`" type="button" class="dep-row" @click="setFocus(sim, { agentId: String(e.source), eventId: null, batchId: null })">
                <span class="name">{{ trail.agentName(e.source) }}</span>
                <span class="dep-bar"><i :style="{ width: `${e.pct}%`, opacity: 0.2 + 0.8 * e.pct / 100 }"></i></span>
                <span class="dep-n mono">{{ e.pct }}% · {{ e.count }}×</span>
              </button>
            </div>
            <div v-if="influenced.length" class="dep-group">
              <span class="k">Influenced</span>
              <button v-for="e in influenced" :key="`i${e.target}`" type="button" class="dep-row" @click="setFocus(sim, { agentId: String(e.target), eventId: null, batchId: null })">
                <span class="name">{{ trail.agentName(e.target) }}</span>
                <span class="dep-bar"><i :style="{ width: `${e.pct}%`, opacity: 0.2 + 0.8 * e.pct / 100 }"></i></span>
                <span class="dep-n mono">{{ e.pct }}% · {{ e.count }}×</span>
              </button>
            </div>
          </section>
          <section v-if="agentTopRoots.length" class="card">
            <h4>Who its decisions affected</h4>
            <InfluenceTree :simulation-id="sim" :roots="agentTopRoots" :max-depth="4" />
          </section>
          <h4 class="list-h">Its records on the chain</h4>
          <FullChain :simulation-id="sim" />
        </template>

        <!-- ================= run overview ================= -->
        <template v-else>
          <section class="stats">
            <div><span class="k">Decisions</span><span class="v">{{ modelDecisions.length }}</span></div>
            <div><span class="k">Blocks</span><span class="v">{{ chain?.blocks.length || 0 }}</span></div>
            <div><span class="k">Finalized</span><span class="v">{{ chain?.run.finalized_records ?? 0 }}<small>/{{ chain?.run.records ?? 0 }}</small></span></div>
            <div><span class="k">Failed turns</span><span class="v">{{ failures }}</span></div>
          </section>
          <p v-if="data.question" class="question">{{ data.question }}</p>
          <section v-if="runRounds.length" class="card">
            <h4>Stance by round <small>all agents · click a bar to focus that round</small></h4>
            <StanceBars :rounds="runRounds" @pick="pickRound" />
          </section>
          <section v-if="topRoots.length" class="card">
            <h4>Who was affected most <small>decisions with the largest reaction trees</small></h4>
            <InfluenceTree :simulation-id="sim" :roots="topRoots" :max-depth="4" />
          </section>
          <section v-if="agentRows.length" class="card">
            <h4>Who leans which way <small>click to focus an agent</small></h4>
            <ul class="agents">
              <li v-for="a in agentRows" :key="a.id">
                <button type="button" @click="setFocus(sim, { agentId: String(a.id), eventId: null, batchId: null })">
                  <span class="name">{{ a.name }}</span><StanceMeter compact :value="a.stance" />
                </button>
              </li>
            </ul>
          </section>
          <section v-if="assumptionRows.length" class="card">
            <h4>Assumptions the agents relied on</h4>
            <div class="assumptions">
              <span v-for="a in assumptionRows" :key="a.id" class="assumption"><b>{{ a.id }}</b>×{{ a.n }} {{ a.text }}</span>
            </div>
          </section>
          <h4 class="list-h">The chain</h4>
          <FullChain :simulation-id="sim" />
          <router-link class="dash-link" :to="{ name: 'Chain', params: { simulationId: sim } }">Standalone chain dashboard ↗</router-link>
        </template>
      </div>
    </aside>
  </Transition>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { getAuditEvent, verifyEvent } from '../../api/audit'
import {
  blockKind, blockRound, clearFocus, closeInspector, focusOf, inspector, setFocus, useAuditTrail, worldName
} from '../../composables/auditTrail'
import BlockTree from './BlockTree.vue'
import FullChain from './FullChain.vue'
import InfluenceTree from './InfluenceTree.vue'
import StanceBars from './StanceBars.vue'
import StanceMeter from './StanceMeter.vue'
import TxDetail from './TxDetail.vue'

// The docked panel on the right. It shows whatever is focused: the run, an agent, a
// block or a record, and every click in it changes the shared focus.
const sim = computed(() => inspector.simulationId)
const trail = useAuditTrail(sim)
const runs = trail.runs
const data = computed(() => trail.data.value || {})
const chain = trail.chain
const focus = computed(() => focusOf(sim.value))

const level = computed(() => (focus.value.tx ? 'tx' : focus.value.eventId ? 'record' : focus.value.batchId ? 'block' : focus.value.agentId ? 'agent' : 'overview'))
const decision = computed(() => (focus.value.eventId ? trail.index.value.byId.get(focus.value.eventId) || null : null))
const block = computed(() => (chain.value?.blocks || []).find(b => b.batch_id === focus.value.batchId) || null)

// ---- record ----
const detail = ref(null)
const verifying = ref(false)
const verdict = ref(null)
watch(() => [sim.value, focus.value.eventId, trail.auditRunId.value], async ([s, id, runId]) => {
  detail.value = null
  verdict.value = null
  if (!s || !id) return
  try { detail.value = (await getAuditEvent(s, id, runId || undefined)).data } catch (e) { detail.value = null }
}, { immediate: true })
const anchorFull = computed(() => {
  const id = decision.value?.block?.batch_id || detail.value?.batch?.batch_id
  return (chain.value?.blocks || []).find(b => b.batch_id === id) || null
})
const anchorBlock = computed(() => anchorFull.value || decision.value?.block || null)
const anchorTx = computed(() => anchorFull.value?.transactions?.[0] || (decision.value?.block?.signature
  ? { signature: decision.value.block.signature, url: decision.value.block.url, slot: decision.value.block.slot } : null))
const parentDecision = computed(() => {
  const id = detail.value?.record?.decision_id
  return id ? trail.index.value.byId.get(id) || null : null
})
async function verify () {
  verifying.value = true
  try { verdict.value = (await verifyEvent(sim.value, trail.auditRunId.value || undefined, focus.value.eventId)).data } catch (e) {
    verdict.value = { status: 'unavailable', reason: e.message }
  } finally { verifying.value = false }
}
const verdictTitle = computed(() => ({
  verified: 'Verified on Solana', mismatch: 'Does not match the chain', pending: 'Not final yet', unavailable: 'Could not check'
}[verdict.value?.status] || verdict.value?.status))

// ---- block ----
const belongs = l => !!focus.value.agentId && (String(l.agent_id) === focus.value.agentId || String(l.subject) === focus.value.agentId)
const blockRecords = computed(() => {
  const leaves = block.value?.leaves || []
  return focus.value.agentId ? leaves.filter(belongs) : leaves
})

// ---- agent ----
const agentList = computed(() => (focus.value.agentId ? trail.agentDecisions(focus.value.agentId).filter(d => d.summary_source === 'model') : []))
const agentFailures = computed(() => (focus.value.agentId ? trail.index.value.errorsByAgent.get(focus.value.agentId) || 0 : 0))
const agentRounds = computed(() => roundsOf(agentList.value))
const agentAssumptions = computed(() => countAssumptions(agentList.value))

// ---- overview ----
const modelDecisions = computed(() => (data.value.decisions || []).filter(d => d.summary_source === 'model'))
const failures = computed(() => (data.value.capture_errors || []).filter(e => e.reason?.startsWith('Model turn returned')).length)
const runRounds = computed(() => roundsOf(modelDecisions.value))
const agentRows = computed(() => {
  const by = new Map()
  for (const d of modelDecisions.value) {
    const key = String(d.agent_id)
    if (!by.has(key)) by.set(key, { id: d.agent_id, name: trail.agentName(d.agent_id), xs: [] })
    if (typeof d.annotation?.stance === 'number') by.get(key).xs.push(d.annotation.stance)
  }
  return [...by.values()].map(a => ({ ...a, stance: a.xs.length ? a.xs.reduce((x, y) => x + y, 0) / a.xs.length : null }))
    .sort((a, b) => (b.stance ?? -9) - (a.stance ?? -9))
})
const assumptionRows = computed(() => countAssumptions(modelDecisions.value).map(a => ({ ...a, text: assumptionText(a.id) })))

function roundsOf (decisions) {
  const by = new Map()
  for (const d of decisions) {
    const s = d.annotation?.stance
    if (typeof s !== 'number' || d.round == null) continue
    if (!by.has(d.round)) by.set(d.round, [])
    by.get(d.round).push(s)
  }
  return [...by.entries()].sort((a, b) => a[0] - b[0]).map(([round, xs]) => ({ round, n: xs.length, value: xs.reduce((a, b) => a + b, 0) / xs.length }))
}
function countAssumptions (decisions) {
  const counts = new Map()
  for (const d of decisions) for (const a of d.annotation?.assumptions || []) counts.set(a, (counts.get(a) || 0) + 1)
  return [...counts.entries()].sort((a, b) => b[1] - a[1]).map(([id, n]) => ({ id, n }))
}
// ---- influence (who reacted to whom, from the audit trail) ----
const influenceData = computed(() => data.value.influence || { edges: [], reactions: {}, agents: {} })
const reactionsOf = id => (influenceData.value.reactions[id] || []).filter(c => trail.index.value.byId.get(c))
function cascadeSize (id, seen = new Set()) {
  if (seen.has(id)) return 0
  seen.add(id)
  return reactionsOf(id).reduce((n, c) => n + 1 + cascadeSize(c, seen), 0)
}
const rootsBySize = ids => ids.map(id => ({ id, n: cascadeSize(id) })).filter(r => r.n > 0).sort((a, b) => b.n - a.n)
// Roots only: decisions that are not themselves reactions, so trees do not repeat inside each other
const reactedIds = computed(() => new Set(Object.values(influenceData.value.reactions).flat()))
const topRoots = computed(() => rootsBySize(Object.keys(influenceData.value.reactions).filter(id => !reactedIds.value.has(id))).slice(0, 3).map(r => r.id))
const agentTopRoots = computed(() => rootsBySize(agentList.value.map(d => d.event_id)).slice(0, 3).map(r => r.id))
const decisionsOfAgent = id => influenceData.value.agents?.[String(id)]?.decisions || 0
const pct = (count, total) => (total ? Math.round((count / total) * 100) : 0)
const dependsOn = computed(() => (focus.value.agentId ? influenceData.value.edges.filter(e => String(e.target) === focus.value.agentId) : [])
  .map(e => ({ ...e, pct: pct(e.count, decisionsOfAgent(e.target)) })).sort((a, b) => b.weight - a.weight))
const influenced = computed(() => (focus.value.agentId ? influenceData.value.edges.filter(e => String(e.source) === focus.value.agentId) : [])
  .map(e => ({ ...e, pct: pct(e.count, decisionsOfAgent(e.target)) })).sort((a, b) => b.weight - a.weight))

function pickRound (round) {
  const b = trail.blockOfRound(round)
  if (b) setFocus(sim.value, { batchId: b.batch_id, eventId: null })
}

// ---- helpers ----
const pad = n => (typeof n === 'number' ? String(n).padStart(3, '0') : n)
const short = (s, n = 6) => (!s ? '—' : s.length <= n * 2 + 1 ? s : `${s.slice(0, n)}…${s.slice(-4)}`)
const assumptionText = id => (data.value.assumptions || []).find(a => a.id === id)?.text || ''
function blockName (b) {
  const kind = blockKind(b)
  if (kind === 'round') return `Round ${blockRound(b)}`
  if (kind === 'interview') return 'Interview'
  if (kind === 'closed') return 'Run closed'
  return b.index === 0 ? 'Setup' : `Block ${pad(b.index)}`
}
function leafLine (l) {
  const who = trail.agentName(l.agent_id ?? l.subject)
  if (l.kind === 'decision') return `${who} · ${l.action} — ${l.summary || ''}`
  if (l.kind === 'outcome' || l.kind === 'outcome_unknown') return `${who} · ${l.action || ''} result`
  if (l.kind === 'annotation') return `observer tags for ${who}`
  if (l.kind === 'round_manifest') return `${worldName(l.platform)} round ${l.round} sealed`
  if (l.kind === 'command_manifest') return `${worldName(l.platform)} interview sealed`
  if (l.kind === 'capture_error') return `${who} · turn rejected`
  return l.kind.replace('_', ' ')
}
function recordLine (r) {
  if (r.kind === 'annotation') return (r.main_points || [])[0] || 'observer tags'
  if (r.kind === 'assumption') return `${r.assumption_id}: ${r.text}`
  if (r.kind === 'question') return r.text
  if (r.kind === 'outcome') return `${r.action} ${r.success === false ? 'failed' : 'executed'}`
  if (r.kind === 'capture_error') return r.reason
  if (r.kind === 'round_manifest') return `${worldName(r.platform)} round ${r.round_num} sealed · ${r.record_count} records`
  if (r.kind === 'run_start') return `Run started · ${(r.agents || []).length} agents`
  if (r.kind === 'recovery_manifest') return `Run closed after an interruption · ${r.unknown_outcomes ?? 0} unknown outcomes`
  return r.kind.replace('_', ' ')
}
</script>

<style scoped>
.inspector {
  position: fixed; top: 60px; right: 0; bottom: 0; width: var(--inspector-width, 460px); z-index: 900;
  background: #FFF; border-left: 2px solid #000; display: flex; flex-direction: column; font-family: 'Space Grotesk', system-ui, sans-serif; color: #000;
}
.bar { display: flex; align-items: center; gap: 6px; padding: 10px 12px; border-bottom: 1px solid #000; min-height: 46px; }
.crumbs { flex: 1; min-width: 0; display: flex; align-items: center; gap: 4px; overflow: hidden; }
.crumb { border: none; background: none; padding: 3px 4px; font: inherit; font-size: 12px; color: #777; cursor: pointer; white-space: nowrap; max-width: 160px; overflow: hidden; text-overflow: ellipsis; }
.crumb:hover { color: #000; text-decoration: underline; }
.crumb.on { color: #000; font-weight: 700; cursor: default; text-decoration: none; }
.sep { color: #CCC; }
.icon { border: 1px solid #000; background: #FFF; width: 28px; height: 28px; cursor: pointer; flex: none; font-size: 13px; }
.icon:hover { background: #000; color: #FFF; }
/* no scroll anchoring: the chain loads below the summary and must not drag the view down */
.body { flex: 1; overflow-y: auto; overflow-anchor: none; padding: 14px; display: flex; flex-direction: column; gap: 12px; }
.body > * { flex-shrink: 0; }
.muted { color: #888; font-size: 12px; }
.mono { font-family: 'JetBrains Mono', monospace; }
.who { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; }
.agent-link { display: inline-flex; align-items: center; gap: 8px; border: none; background: none; font: inherit; font-weight: 700; cursor: pointer; padding: 0; margin-right: 4px; }
.agent-link:hover { text-decoration: underline; }
.avatar { width: 24px; height: 24px; display: inline-grid; place-items: center; background: #000; color: #FFF; font-size: 12px; font-weight: 700; }
.big-avatar { width: 42px; height: 42px; font-size: 19px; }
.chip { font-family: 'JetBrains Mono', monospace; font-size: 10px; border: 1px solid #CCC; padding: 2px 6px; text-transform: uppercase; }
.chip.dark { background: #000; color: #FFF; border-color: #000; }
.quote { font-size: 14px; line-height: 1.5; border-left: 3px solid #000; padding: 2px 0 2px 12px; margin: 0; }
.card { border: 1px solid #E0E0E0; padding: 11px; display: flex; flex-direction: column; gap: 7px; }
.chain-card { border: 2px solid #000; box-shadow: 4px 4px 0 #000; }
h4 { font-family: 'JetBrains Mono', monospace; font-size: 10px; letter-spacing: .08em; text-transform: uppercase; display: flex; justify-content: space-between; gap: 8px; margin: 0; }
h4 small { text-transform: none; letter-spacing: 0; color: #999; font-weight: 400; }
h5 { font-size: 11px; color: #666; font-weight: 600; margin: 0; }
.lead { font-size: 14px; line-height: 1.45; font-weight: 500; margin: 0; }
.ticks, .dots { padding-left: 18px; margin: 0; font-size: 13px; line-height: 1.45; display: flex; flex-direction: column; gap: 3px; }
.ticks li::marker { content: '✓  '; color: #2E7D32; }
.raw-box summary { cursor: pointer; font-size: 12px; color: #555; }
.raw-box pre { white-space: pre-wrap; font-size: 11px; background: #FAFAFA; border: 1px solid #EEE; padding: 8px; max-height: 260px; overflow: auto; font-family: 'JetBrains Mono', monospace; }
.assumptions { display: flex; flex-direction: column; gap: 4px; }
.assumptions .k { font-size: 11px; color: #666; }
.assumption { font-size: 12px; line-height: 1.35; }
.assumption b { font-family: 'JetBrains Mono', monospace; border: 1px solid #000; padding: 0 4px; margin-right: 5px; font-size: 10px; }
.row-link { display: flex; align-items: center; gap: 6px; border: 1px solid #000; background: #FFF; padding: 7px 9px; font: inherit; font-size: 12px; cursor: pointer; text-align: left; }
.row-link:hover { background: #FFF3EE; border-color: #FF5722; }
.facts { display: grid; grid-template-columns: 100px minmax(0, 1fr); gap: 4px 10px; font-size: 12px; margin: 0; }
.facts dt { color: #777; }
.facts dd { margin: 0; min-width: 0; overflow-wrap: anywhere; }
.facts a { color: #000; }
.tx-link { border: none; background: none; padding: 0; font-size: 12px; color: #000; text-decoration: underline; cursor: pointer; }
.tx-link:hover { color: #FF5722; }
.dot { width: 8px; height: 8px; border-radius: 50%; background: #BDBDBD; display: inline-block; margin-right: 4px; }
.dot.finalized { background: #4CAF50; }
.dot.sent { background: #FF9800; }
.btn { border: 2px solid #000; background: #FFF; padding: 8px 12px; font: inherit; font-weight: 700; cursor: pointer; }
.btn.primary { background: #000; color: #FFF; }
.btn.primary:hover:not(:disabled) { background: #FF5722; border-color: #FF5722; }
.btn:disabled { opacity: .6; cursor: progress; }
.verdict { display: flex; flex-direction: column; gap: 2px; padding: 8px 10px; font-size: 12px; border: 1px solid; }
.verdict.verified { background: #EAF7EC; border-color: #2E7D32; color: #1B5E20; }
.verdict.mismatch, .verdict.unavailable { background: #FDECEA; border-color: #C62828; color: #B71C1C; }
.verdict.pending { background: #FFF6E5; border-color: #FF9800; color: #8A5300; }
.block-head { display: flex; align-items: center; gap: 12px; }
.block-head .big { font-size: 28px; font-weight: 800; }
.block-head .lbl { font-weight: 700; }
.list-h { margin-top: 4px; }
.records { list-style: none; padding: 0; margin: 0; display: flex; flex-direction: column; border-top: 1px solid #EEE; }
.records li button { width: 100%; display: flex; align-items: center; gap: 8px; padding: 7px 2px; border: none; border-bottom: 1px solid #EEE; background: #FFF; font: inherit; font-size: 12px; text-align: left; cursor: pointer; }
.records li button:hover { background: #FFF3EE; }
.kind { flex: none; font-family: 'JetBrains Mono', monospace; font-size: 9px; text-transform: uppercase; border: 1px solid #000; padding: 1px 5px; }
.kind.decision { background: #000; color: #FFF; }
.kind.annotation { border-color: #FF5722; color: #FF5722; }
.kind.capture_error { border-color: #C62828; color: #C62828; }
.txt { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.stats { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 8px; }
.stats > div { border: 1px solid #E0E0E0; padding: 7px 9px; display: flex; flex-direction: column; gap: 2px; }
.stats .k { font-family: 'JetBrains Mono', monospace; font-size: 9px; letter-spacing: .08em; text-transform: uppercase; color: #999; }
.stats .v { font-size: 18px; font-weight: 700; }
.stats .v small { font-size: 11px; color: #999; font-weight: 400; }
.question { font-size: 15px; font-weight: 700; line-height: 1.35; margin: 0; }
.profile { font-size: 13px; line-height: 1.5; color: #333; margin: 0; display: -webkit-box; -webkit-line-clamp: 6; -webkit-box-orient: vertical; overflow: hidden; }
.type-dot { width: 8px; height: 8px; border-radius: 50%; display: inline-block; margin-right: 5px; }
.agents { list-style: none; padding: 0; margin: 0; display: grid; grid-template-columns: repeat(auto-fill, minmax(190px, 1fr)); column-gap: 14px; }
.agents button { width: 100%; display: flex; align-items: center; justify-content: space-between; gap: 8px; border: none; border-bottom: 1px solid #F2F2F2; background: none; padding: 5px 0; font: inherit; font-size: 12px; cursor: pointer; text-align: left; }
.agents button:hover .name { text-decoration: underline; }
.name { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; min-width: 0; }
.dash-link { font-size: 12px; color: #555; align-self: flex-start; }
.dep-group { display: flex; flex-direction: column; gap: 2px; }
.dep-group + .dep-group { margin-top: 6px; }
.dep-group .k { font-size: 11px; color: #666; margin-bottom: 2px; }
.dep-row { display: grid; grid-template-columns: minmax(0, 1fr) 90px 72px; align-items: center; gap: 8px; border: none; border-bottom: 1px solid #F2F2F2;
  background: none; padding: 5px 0; font: inherit; font-size: 12px; text-align: left; cursor: pointer; }
.dep-row:hover .name { text-decoration: underline; }
.dep-bar { height: 6px; background: #F2F2F2; display: block; }
/* strength as darkness, like the graph's influence lines */
.dep-bar i { display: block; height: 100%; background: #111; }
.dep-n { font-size: 10px; color: #555; text-align: right; }
.dock-enter-active, .dock-leave-active { transition: transform .2s cubic-bezier(.2, .8, .2, 1), opacity .2s ease; }
.dock-enter-from, .dock-leave-to { transform: translateX(30px); opacity: 0; }
@media (prefers-reduced-motion: reduce) { .dock-enter-active, .dock-leave-active { transition: none; } }
@media (max-width: 900px) { .inspector, .inspector.wide { width: 100vw; --inspector-width: 100vw; } }
</style>
