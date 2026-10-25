<template>
  <Transition name="dock">
    <aside v-if="inspector.open && sim" class="inspector" aria-label="Solana audit inspector">
      <!-- drag the left edge to resize; double-click resets -->
      <div class="resize" :class="{ on: resizing }" role="separator" aria-orientation="vertical" aria-label="Resize the inspector"
           :aria-valuenow="width" :aria-valuemin="MIN_W" :aria-valuemax="maxW" tabindex="0" title="Drag to resize · double-click to reset"
           @pointerdown="startResize" @dblclick="resetWidth" @keydown="onResizeKey">
        <span class="grip"></span>
      </div>

      <!-- breadcrumb: widen the focus by clicking a level -->
      <header class="bar">
        <nav class="crumbs" aria-label="Focus">
          <button type="button" class="crumb" :class="{ on: level === 'overview' }" @click="clearFocus(sim)">
            {{ runs.isCurrent.value ? 'This run' : 'Earlier run' }}
          </button>
          <template v-if="focus.agentId">
            <PhCaretRight class="sep" :size="12" />
            <button type="button" class="crumb" :class="{ on: level === 'agent' }" @click="clearFocus(sim, ['batchId', 'eventId'])">
              {{ trail.agentName(focus.agentId) }}
            </button>
          </template>
          <template v-if="block">
            <PhCaretRight class="sep" :size="12" />
            <button type="button" class="crumb" :class="{ on: level === 'block' }" @click="clearFocus(sim, ['eventId'])">
              {{ blockName(block) }}
            </button>
          </template>
          <template v-if="focus.eventId">
            <PhCaretRight class="sep" :size="12" />
            <button type="button" class="crumb" :class="{ on: level === 'record' }" @click="clearFocus(sim, [])">
              {{ decision ? decision.action.replace('_', ' ').toLowerCase() : 'record' }}
            </button>
          </template>
          <template v-if="focus.tx">
            <PhCaretRight class="sep" :size="12" />
            <span class="crumb on">transaction</span>
          </template>
        </nav>
        <button type="button" class="icon" title="Close" aria-label="Close" @click="closeInspector"><PhX :size="14" /></button>
      </header>

      <div ref="bodyEl" class="body">
        <p v-if="!trail.hasTrail.value" class="muted">No audit trail yet. Each round closes into a block on Solana.</p>

        <!-- ================= transaction ================= -->
        <TxDetail v-else-if="level === 'tx'" :simulation-id="sim" :signature="focus.tx" />

        <!-- ================= record ================= -->
        <template v-else-if="level === 'record'">
          <template v-if="decision">
            <section class="who">
              <button type="button" class="agent-link" @click="setFocus(sim, { agentId: String(decision.agent_id), eventId: null, batchId: null })">
                <span class="avatar">{{ (trail.agentName(decision.agent_id) || 'A')[0] }}</span>{{ trail.agentName(decision.agent_id) }}
              </button>
              <span class="who-meta mono">
                <component :is="actionIcon(decision.action)" :size="12" />{{ actionWord(decision.action) }}<i>·</i>{{ worldName(decision.platform) }}<i>·</i>R{{ decision.round }}
              </span>
            </section>
            <p v-if="decision.content" class="quote">{{ decision.content }}</p>
            <section class="card">
              <h4>Why <small v-if="decision.summary_source === 'system'">system event</small></h4>
              <p class="lead">{{ decision.decision_summary }}</p>
              <ul v-if="decision.selection_reasons?.length" class="dots"><li v-for="r in decision.selection_reasons" :key="r">{{ r }}</li></ul>
              <template v-if="decision.salient_observations?.length">
                <h5>Noticed</h5>
                <ul class="dots"><li v-for="o in decision.salient_observations" :key="o">{{ o }}</li></ul>
              </template>
              <details v-if="detail?.reasoning" class="raw-box">
                <summary title="Kept off-chain; only its hash is anchored">Reasoning · {{ detail.reasoning.chars }} chars · off-chain</summary>
                <pre>{{ detail.reasoning.text }}</pre>
              </details>
            </section>
            <section v-if="decision.annotation" class="card">
              <h4 :title="`Observer model: ${decision.annotation.model}`">Observer tags</h4>
              <StanceMeter :value="decision.annotation.stance" />
              <ul class="dots"><li v-for="p in decision.annotation.main_points" :key="p">{{ p }}</li></ul>
              <ul v-if="decision.annotation.assumptions?.length" class="assumption-list plain">
                <li v-for="a in decision.annotation.assumptions" :key="a"><b class="mono">{{ a }}</b><span class="t">{{ assumptionText(a) }}</span></li>
              </ul>
            </section>
          </template>
          <section v-if="decision && reactionsOf(decision.event_id).length" class="card">
            <h4 :title="`${cascadeSize(decision.event_id)} reactions downstream`">Affected <small class="mono">{{ cascadeSize(decision.event_id) }}</small></h4>
            <InfluenceTree :simulation-id="sim" :roots="reactionsOf(decision.event_id)" />
          </section>
          <section v-if="detail && !decision" class="card">
            <h4>{{ detail.record.kind.replace('_', ' ') }}</h4>
            <p class="lead">{{ recordLine(detail.record) }}</p>
            <button v-if="parentDecision" type="button" class="row-link" @click="setFocus(sim, { eventId: parentDecision.event_id })">
              <PhArrowUpLeft :size="13" />{{ trail.agentName(parentDecision.agent_id) }} · {{ actionWord(parentDecision.action) }}
            </button>
          </section>
          <p v-if="!decision && !detail" class="muted">Loading record…</p>

          <section class="card">
            <h4>On Solana</h4>
            <template v-if="anchorBlock">
              <button type="button" class="row-link state-link" :class="`s-${anchorState}`" :title="`${STATE_TEXT[anchorState]} · open the block`"
                      @click="setFocus(sim, { batchId: anchorBlock.batch_id, eventId: null })">
                <b class="mono">#{{ pad(anchorBlock.index) }}</b>{{ blockName(anchorBlock) }}<PhArrowRight class="go" :size="13" />
              </button>
              <BlockTree v-if="anchorFull" :leaves="anchorFull.leaves || []" :selected-id="focus.eventId" :agent-name="trail.agentName"
                         @select="id => setFocus(sim, { eventId: id })" />
              <dl class="facts">
                <dt>record</dt><dd class="mono" :title="focus.eventId">{{ short(focus.eventId, 10) }}</dd>
                <dt>Merkle root</dt><dd class="mono" :title="anchorBlock.root">{{ short(anchorBlock.root, 10) }}</dd>
                <template v-if="detail?.proof"><dt>proof</dt><dd class="mono">leaf {{ detail.proof.leaf_index + 1 }}/{{ detail.proof.leaf_count }} · {{ detail.proof.steps.length }} steps</dd></template>
                <template v-if="anchorTx">
                  <dt>transaction</dt>
                  <dd class="tx-cell" :class="`s-${anchorTxState}`">
                    <i class="dot" :title="STATE_TEXT[anchorTxState]"></i>
                    <button type="button" class="tx-link mono" title="Open the transaction" @click="setFocus(sim, { tx: anchorTx.signature })">{{ short(anchorTx.signature, 8) }}<PhArrowRight :size="12" /></button>
                    <span v-if="anchorTx.slot" class="muted mono">slot {{ anchorTx.slot }}</span>
                  </dd>
                </template>
              </dl>
              <button type="button" class="btn primary" :disabled="verifying" @click="verify">{{ verifying ? 'Checking on Solana…' : 'Verify on Solana' }}</button>
              <div v-if="verdict" class="verdict" :class="verdict.status">
                <strong>{{ verdictTitle }}</strong>
                <span v-if="verdict.reason">{{ verdict.reason }}</span>
                <span v-else-if="verdict.status === 'verified'" class="flow-line">record hash <PhArrowRight :size="11" /> Merkle proof <PhArrowRight :size="11" /> root in the memo transaction</span>
              </div>
            </template>
            <p v-else class="muted">Sealed into a block when its round closes.</p>
          </section>
        </template>

        <!-- ================= block ================= -->
        <template v-else-if="level === 'block'">
          <section class="block-head" :class="`s-${blockState(block)}`" :title="blockTitle(block)">
            <span class="big mono">#{{ pad(block.index) }}</span>
            <div class="bh-main">
              <div class="lbl">{{ block.label }}</div>
              <div class="sub mono">{{ block.record_count }} records · {{ block.kinds?.decision || 0 }} decisions</div>
            </div>
            <StanceMeter v-if="block.avg_stance != null" compact :value="block.avg_stance" />
          </section>
          <section class="card">
            <h4>Merkle tree <small v-if="focus.agentId" class="agent-key"><i class="sw accent"></i>{{ trail.agentName(focus.agentId) }}</small></h4>
            <BlockTree :leaves="block.leaves || []" :is-hot="belongs" :dim-others="!!focus.agentId" :agent-name="trail.agentName"
                       @select="id => setFocus(sim, { eventId: id })" />
            <dl class="facts">
              <dt>Merkle root</dt><dd class="mono" :title="block.root">{{ short(block.root, 12) }}</dd>
              <template v-for="t in block.transactions" :key="t.signature">
                <dt>transaction</dt>
                <dd class="tx-cell" :class="`s-${txState(t.state)}`">
                  <i class="dot" :title="STATE_TEXT[txState(t.state)]"></i>
                  <button type="button" class="tx-link mono" title="Open the transaction" @click="setFocus(sim, { tx: t.signature })">{{ short(t.signature, 8) }}<PhArrowRight :size="12" /></button>
                  <span v-if="t.slot" class="muted mono">slot {{ t.slot }}</span>
                </dd>
              </template>
            </dl>
          </section>
          <h4 class="list-h">{{ focus.agentId ? trail.agentName(focus.agentId) : 'Records' }} <small class="mono">{{ blockRecords.length }}</small></h4>
          <ul class="records">
            <li v-for="l in blockRecords" :key="l.id">
              <button type="button" :title="l.kind.replace('_', ' ')" @click="setFocus(sim, { eventId: l.id })">
                <i class="sw" :class="kindClass(l.kind)"></i>
                <span class="r-main">
                  <span class="r-top"><b>{{ leafParts(l).who }}</b><span class="r-what mono">{{ leafParts(l).what }}</span></span>
                  <span v-if="leafParts(l).text" class="r-text">{{ leafParts(l).text }}</span>
                </span>
                <StanceMeter v-if="l.kind === 'annotation' && l.stance != null" compact :value="l.stance" />
              </button>
            </li>
          </ul>
        </template>

        <!-- ================= agent ================= -->
        <template v-else-if="level === 'agent'">
          <section class="agent-head">
            <span class="avatar big-avatar">{{ (trail.agentName(focus.agentId) || 'A')[0] }}</span>
            <div class="bh-main">
              <div class="lbl">{{ trail.agentName(focus.agentId) }}</div>
              <div class="sub mono">{{ agentList.length }} decisions<span v-if="agentFailures" class="bad" title="Turns without a valid tool call"> · {{ agentFailures }} failed</span></div>
            </div>
          </section>
          <section v-if="focus.entity && focus.entity.agentId === focus.agentId && focus.entity.summary" class="card">
            <h4>Profile <small><i class="type-dot" :style="{ background: focus.entity.color }"></i>{{ focus.entity.type }}</small></h4>
            <p class="profile">{{ focus.entity.summary }}</p>
          </section>
          <section v-if="agentRounds.length" class="card">
            <h4>Stance by round</h4>
            <StanceBars :rounds="agentRounds" @pick="pickRound" />
          </section>
          <section v-if="agentAssumptions.length" class="card">
            <h4>Assumptions</h4>
            <ul class="assumption-list">
              <li v-for="a in agentAssumptions" :key="a.id"><b class="mono">{{ a.id }}</b><span class="n mono">×{{ a.n }}</span><span class="t">{{ assumptionText(a.id) }}</span></li>
            </ul>
          </section>
          <section v-if="dependsOn.length || influenced.length" class="card">
            <h4 title="Who it reacted to and who reacted to it · % of the reacting agent's decisions">Influence</h4>
            <div v-if="dependsOn.length" class="dep-group">
              <span class="k">Depended on</span>
              <button v-for="e in dependsOn" :key="`d${e.source}`" type="button" class="dep-row" @click="setFocus(sim, { agentId: String(e.source), eventId: null, batchId: null })">
                <span class="name">{{ trail.agentName(e.source) }}</span>
                <span class="dep-bar"><i :style="{ width: `${e.pct}%`, opacity: 0.2 + 0.8 * e.pct / 100 }"></i></span>
                <span class="dep-n mono" :title="`${e.count} reactions`">{{ e.pct }}%</span>
              </button>
            </div>
            <div v-if="influenced.length" class="dep-group">
              <span class="k">Influenced</span>
              <button v-for="e in influenced" :key="`i${e.target}`" type="button" class="dep-row" @click="setFocus(sim, { agentId: String(e.target), eventId: null, batchId: null })">
                <span class="name">{{ trail.agentName(e.target) }}</span>
                <span class="dep-bar"><i :style="{ width: `${e.pct}%`, opacity: 0.2 + 0.8 * e.pct / 100 }"></i></span>
                <span class="dep-n mono" :title="`${e.count} reactions`">{{ e.pct }}%</span>
              </button>
            </div>
          </section>
          <section v-if="agentTopRoots.length" class="card">
            <h4>Affected</h4>
            <InfluenceTree :simulation-id="sim" :roots="agentTopRoots" :max-depth="4" />
          </section>
          <h4 class="list-h">Chain</h4>
          <FullChain :simulation-id="sim" />
        </template>

        <!-- ================= run overview ================= -->
        <template v-else>
          <section class="stats">
            <div class="stat chain-stat" :class="`s-${runChainState}`" :title="`${finalized} of ${records} records finalized on Solana`">
              <span class="v mono">{{ finalized }}<small>/{{ records }}</small></span>
              <span class="k">on Solana</span>
              <span class="meter" aria-hidden="true"><i :style="{ width: `${records ? (finalized / records) * 100 : 0}%` }"></i></span>
            </div>
            <div class="stat"><span class="v mono">{{ modelDecisions.length }}</span><span class="k">decisions</span></div>
            <div class="stat"><span class="v mono">{{ chain?.blocks.length || 0 }}</span><span class="k">blocks</span></div>
            <div class="stat" :class="{ bad: failures }" title="Turns without a valid tool call"><span class="v mono">{{ failures }}</span><span class="k">failed</span></div>
          </section>
          <p v-if="data.question" class="question" :title="data.question">{{ data.question }}</p>
          <section v-if="runRounds.length" class="card">
            <h4>Stance by round</h4>
            <StanceBars :rounds="runRounds" @pick="pickRound" />
          </section>
          <section v-if="topRoots.length" class="card">
            <h4 title="Decisions with the largest reaction trees">Most affected</h4>
            <InfluenceTree flat :simulation-id="sim" :roots="topRoots" />
          </section>
          <section v-if="agentRows.length" class="card">
            <h4>Agents by stance</h4>
            <ul class="agents">
              <li v-for="a in agentRows" :key="a.id">
                <button type="button" :title="`Focus ${a.name}`" @click="setFocus(sim, { agentId: String(a.id), eventId: null, batchId: null })">
                  <span class="name">{{ a.name }}</span><StanceMeter compact :value="a.stance" />
                </button>
              </li>
            </ul>
          </section>
          <section v-if="assumptionRows.length" class="card">
            <h4>Assumptions</h4>
            <ul class="assumption-list">
              <li v-for="a in assumptionRows" :key="a.id"><b class="mono">{{ a.id }}</b><span class="n mono">×{{ a.n }}</span><span class="t">{{ a.text }}</span></li>
            </ul>
          </section>
          <h4 class="list-h">Chain</h4>
          <FullChain :simulation-id="sim" />
        </template>
      </div>
    </aside>
  </Transition>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { PhArrowRight, PhArrowUpLeft, PhArrowUpRight, PhCaretRight, PhX } from '@phosphor-icons/vue'
import { getAuditEvent, verifyEvent } from '../../api/audit'
import {
  blockKind, blockRound, clearFocus, closeInspector, focusOf, inspector, setFocus, useAuditTrail, worldName
} from '../../composables/auditTrail'
import BlockTree from './BlockTree.vue'
import FullChain from './FullChain.vue'
import InfluenceTree, { actionIcon, actionWord } from './InfluenceTree.vue'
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
// A new subject starts at the top of the panel (the same scroll element serves every level)
const bodyEl = ref(null)
watch([level, () => focus.value.eventId, () => focus.value.tx, () => (level.value === 'block' ? focus.value.batchId : null)],
  () => nextTick(() => { if (bodyEl.value) bodyEl.value.scrollTop = 0 }))

// ---- width: drag the left edge (360px to 900px or 70% of the window), remembered in this browser ----
// It sets --inspector-width on <body>, which the docked page's margin reads (App.vue).
const WIDTH_KEY = 'got.inspector.width'
const MIN_W = 360
const DEFAULT_W = 460
const viewportW = () => document.documentElement.clientWidth || window.innerWidth
const vw = ref(viewportW())
const maxW = computed(() => Math.max(MIN_W, Math.min(900, Math.round(vw.value * 0.7))))
const clampW = w => Math.min(maxW.value, Math.max(MIN_W, Math.round(w)))
function readWidth () {
  try {
    const v = parseInt(localStorage.getItem(WIDTH_KEY), 10)
    return Number.isFinite(v) ? v : DEFAULT_W
  } catch (e) { return DEFAULT_W }
}
function saveWidth (w) { try { localStorage.setItem(WIDTH_KEY, String(w)) } catch (e) { /* storage unavailable */ } }
const storedWidth = ref(readWidth())
const width = computed(() => clampW(storedWidth.value))
const resizing = ref(false)
watch(width, w => document.body.style.setProperty('--inspector-width', `${w}px`), { immediate: true })
const relayout = () => setTimeout(() => window.dispatchEvent(new Event('resize')), 30) // the graph re-measures
const onWindowResize = () => { vw.value = viewportW() }
onMounted(() => window.addEventListener('resize', onWindowResize))
onBeforeUnmount(() => window.removeEventListener('resize', onWindowResize))

function startResize (e) {
  if (e.button !== 0) return
  e.preventDefault()
  const handle = e.currentTarget
  try { handle.setPointerCapture(e.pointerId) } catch (err) { /* not an active pointer */ }
  resizing.value = true
  document.body.classList.add('inspector-resizing') // no width transitions, no text selection
  let x = e.clientX
  let frame = 0
  const apply = () => { frame = 0; storedWidth.value = clampW(viewportW() - x) }
  const move = ev => { x = ev.clientX; if (!frame) frame = requestAnimationFrame(apply) }
  const up = () => {
    if (frame) cancelAnimationFrame(frame)
    apply()
    resizing.value = false
    document.body.classList.remove('inspector-resizing')
    window.removeEventListener('pointermove', move)
    window.removeEventListener('pointerup', up)
    window.removeEventListener('pointercancel', up)
    saveWidth(storedWidth.value)
    relayout()
  }
  window.addEventListener('pointermove', move)
  window.addEventListener('pointerup', up)
  window.addEventListener('pointercancel', up)
}
function setWidth (w) {
  storedWidth.value = clampW(w)
  saveWidth(storedWidth.value)
  relayout()
}
const resetWidth = () => setWidth(DEFAULT_W)
function onResizeKey (e) {
  if (e.key === 'ArrowLeft') { e.preventDefault(); setWidth(width.value + 24) }
  else if (e.key === 'ArrowRight') { e.preventDefault(); setWidth(width.value - 24) }
}

// ---- chain state, shown by colour (finalized green, sent amber, failed red, not on chain grey) ----
const STATE_TEXT = { finalized: 'Finalized on Solana', sent: 'Sent, not final yet', failed: 'Transaction failed', none: 'Not on chain yet' }
const txState = s => (s === 'finalized' ? 'finalized' : s === 'failed' || s === 'expired' ? 'failed' : s ? 'sent' : 'none')
function blockState (b) {
  if (!b) return 'none'
  if (b.state === 'finalized') return 'finalized'
  const txs = b.transactions
  if (!txs) return b.signature ? 'sent' : 'none' // the short block info on a decision
  if (!txs.length) return 'none'
  return txs.every(t => txState(t.state) === 'failed') ? 'failed' : 'sent'
}
function blockTitle (b) {
  const slot = b.transactions?.[0]?.slot
  return `${STATE_TEXT[blockState(b)]}${slot ? ` · slot ${slot}` : ''} · ${b.mode} anchoring`
}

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
const anchorState = computed(() => blockState(anchorBlock.value))
const anchorTxState = computed(() => (anchorTx.value?.state ? txState(anchorTx.value.state) : anchorState.value))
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
const finalized = computed(() => chain.value?.run.finalized_records ?? 0)
const records = computed(() => chain.value?.run.records ?? 0)
const runChainState = computed(() => {
  if (!records.value) return 'none'
  if (finalized.value >= records.value) return 'finalized'
  return (chain.value?.blocks || []).some(b => blockState(b) === 'failed') ? 'failed' : 'sent'
})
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
const topRoots = computed(() => rootsBySize(Object.keys(influenceData.value.reactions).filter(id => !reactedIds.value.has(id))).slice(0, 5).map(r => r.id))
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
// Leaf kinds share their colours with the Merkle tree (BlockTree) and its legend (FullChain)
const kindClass = k => ({
  decision: 'k-decision', outcome: 'k-outcome', outcome_unknown: 'k-outcome', annotation: 'k-annotation',
  round_manifest: 'k-manifest', command_manifest: 'k-manifest', capture_error: 'k-error', annotation_error: 'k-error'
}[k] || 'k-system')
function leafParts (l) {
  const who = trail.agentName(l.agent_id ?? l.subject)
  if (l.kind === 'decision') return { who, what: actionWord(l.action), text: l.summary || '' }
  if (l.kind === 'outcome') return { who, what: `${actionWord(l.action)} · result` }
  if (l.kind === 'outcome_unknown') return { who, what: `${actionWord(l.action)} · result unknown` }
  if (l.kind === 'annotation') return { who, what: 'observer tags' }
  if (l.kind === 'round_manifest') return { who: worldName(l.platform), what: `round ${l.round} sealed` }
  if (l.kind === 'command_manifest') return { who: worldName(l.platform), what: 'interview sealed' }
  if (l.kind === 'capture_error') return { who, what: 'turn rejected' }
  return { who: '', what: l.kind.replace('_', ' ') }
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
  --ink: #161616; --muted: #6B6B6B; --line: #E8E8E8; --line-2: #D7D7D7; --accent: #D4531F; --accent-bg: #FBEEE7;
  --ok: #2F7D4F; --ok-bg: #EEF6F1; --wait: #B7791F; --wait-bg: #FBF3E4; --bad: #B42318; --bad-bg: #FBEAE8; --none: #A3A3A3; --none-bg: #F5F5F5;
  position: fixed; top: 60px; right: 0; bottom: 0; width: var(--inspector-width, 460px); z-index: 900;
  background: #FFF; border-left: 1px solid var(--line-2); display: flex; flex-direction: column;
  font-family: 'Space Grotesk', system-ui, sans-serif; color: var(--ink);
}
.s-finalized { --s: var(--ok); --s-bg: var(--ok-bg); }
.s-sent { --s: var(--wait); --s-bg: var(--wait-bg); }
.s-failed { --s: var(--bad); --s-bg: var(--bad-bg); }
.s-none { --s: var(--none); --s-bg: var(--none-bg); }

/* resize handle on the left edge (same look as the page's split handle) */
.resize { position: absolute; top: 0; bottom: 0; left: -7px; width: 14px; z-index: 5; cursor: col-resize; touch-action: none; display: flex; align-items: center; justify-content: center; }
.resize::before { content: ''; position: absolute; top: 0; bottom: 0; left: 50%; width: 2px; transform: translateX(-50%); background: transparent; transition: background .15s; }
.resize .grip { position: relative; width: 6px; height: 44px; border-radius: 4px; background: #FFF; border: 1px solid var(--line-2); box-shadow: 0 2px 6px rgba(22, 22, 22, .08); transition: border-color .15s, background .15s; }
.resize:hover::before, .resize.on::before, .resize:focus-visible::before { background: var(--accent); }
.resize:hover .grip, .resize.on .grip, .resize:focus-visible .grip { border-color: var(--accent); background: var(--accent-bg); }
.resize:focus-visible { outline: none; }

.bar { display: flex; align-items: center; gap: 6px; padding: 8px 10px 8px 14px; border-bottom: 1px solid var(--line); min-height: 46px; }
/* crumbs wrap onto a second line rather than being cut off at the panel's edge */
.crumbs { flex: 1; min-width: 0; display: flex; flex-wrap: wrap; align-items: center; gap: 0 2px; }
.crumb { border: none; background: none; padding: 3px 4px; font: inherit; font-size: 12px; color: var(--muted); cursor: pointer; white-space: nowrap; max-width: 160px; overflow: hidden; text-overflow: ellipsis; border-radius: 4px; }
.crumb:hover { color: var(--ink); background: #F4F4F4; }
.crumb.on { color: var(--ink); font-weight: 600; cursor: default; background: none; }
.sep { color: var(--line-2); flex: none; }
.icon { border: 1px solid var(--line-2); border-radius: 6px; background: #FFF; color: var(--ink); width: 28px; height: 28px; cursor: pointer; flex: none; display: inline-flex; align-items: center; justify-content: center; padding: 0; }
.icon:hover { border-color: var(--ink); }
/* no scroll anchoring: the chain loads below the summary and must not drag the view down */
.body { flex: 1; overflow-y: auto; overflow-anchor: none; padding: 14px; display: flex; flex-direction: column; gap: 12px; container-type: inline-size; }
.body > * { flex-shrink: 0; }
.muted { color: var(--muted); font-size: 12px; margin: 0; }
.mono { font-family: 'JetBrains Mono', monospace; }
.bad { color: var(--bad); }

/* cards and headings */
.card { border: 1px solid var(--line); border-radius: 8px; padding: 11px 12px; display: flex; flex-direction: column; gap: 8px; }
h4 { font-family: 'JetBrains Mono', monospace; font-size: 9.5px; font-weight: 600; letter-spacing: .08em; text-transform: uppercase; color: var(--muted);
  display: flex; align-items: center; justify-content: space-between; gap: 8px; margin: 0; }
h4 small { text-transform: none; letter-spacing: 0; color: var(--muted); font-weight: 400; font-size: 10.5px; display: inline-flex; align-items: center; gap: 5px; min-width: 0; }
h4 small.mono { font-weight: 600; color: var(--ink); }
h5 { font-size: 11px; color: var(--muted); font-weight: 600; margin: 2px 0 0; }
.list-h { margin-top: 4px; }
.sw { width: 8px; height: 8px; display: inline-block; flex: none; }
.sw.accent { background: var(--accent); }
.agent-key { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }

/* record */
.who { display: flex; flex-wrap: wrap; align-items: center; gap: 6px 10px; }
.agent-link { display: inline-flex; align-items: center; gap: 8px; border: none; background: none; font: inherit; font-size: 14px; font-weight: 600; color: var(--ink); cursor: pointer; padding: 0; }
.agent-link:hover { text-decoration: underline; }
.who-meta { display: inline-flex; align-items: center; gap: 5px; font-size: 10.5px; color: var(--muted); }
.who-meta i { font-style: normal; color: var(--line-2); }
.avatar { width: 24px; height: 24px; display: inline-grid; place-items: center; background: var(--ink); color: #FFF; font-size: 12px; font-weight: 700; border-radius: 50%; flex: none; }
.big-avatar { width: 38px; height: 38px; font-size: 17px; }
.quote { font-size: 14px; line-height: 1.55; border-left: 2px solid var(--ink); padding: 2px 0 2px 12px; margin: 0; }
.lead { font-size: 13.5px; line-height: 1.5; font-weight: 500; margin: 0; }
.dots { padding-left: 16px; margin: 0; font-size: 12.5px; line-height: 1.5; display: flex; flex-direction: column; gap: 4px; color: #333; }
.dots li::marker { color: var(--line-2); }
.raw-box summary { cursor: pointer; font-size: 12px; color: var(--muted); }
.raw-box pre { white-space: pre-wrap; font-size: 11px; line-height: 1.5; background: #FAFAFA; border: 1px solid #F0F0F0; border-radius: 6px; padding: 8px; margin-top: 6px; max-height: 260px; overflow: auto; font-family: 'JetBrains Mono', monospace; }
.assumption-list { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 6px; font-size: 12px; line-height: 1.45; }
.assumption-list li { display: grid; grid-template-columns: auto auto minmax(0, 1fr); align-items: baseline; gap: 6px; }
.assumption-list.plain li { grid-template-columns: auto minmax(0, 1fr); }
.assumption-list b { font-size: 10px; font-weight: 600; border: 1px solid var(--line-2); border-radius: 3px; padding: 0 4px; }
.assumption-list .n { font-size: 10px; color: var(--muted); min-width: 24px; }
.assumption-list .t { color: #333; }
.row-link { display: flex; align-items: center; gap: 8px; border: 1px solid var(--line); border-radius: 6px; background: #FFF; padding: 7px 9px; font: inherit; font-size: 12px; color: var(--ink); cursor: pointer; text-align: left; }
.row-link:hover { border-color: var(--accent); }
.state-link { border-left: 3px solid var(--s); background: var(--s-bg); font-weight: 600; }
.state-link:hover { border-left-color: var(--s); }
.state-link b { font-weight: 700; }
.row-link .go { margin-left: auto; color: var(--muted); flex: none; }
.row-link:hover .go { color: var(--accent); }
.facts { display: grid; grid-template-columns: 92px minmax(0, 1fr); gap: 5px 10px; font-size: 12px; line-height: 1.4; margin: 0; align-items: center; }
.facts dt { color: var(--muted); }
.facts dd { margin: 0; min-width: 0; overflow-wrap: anywhere; }
.facts dd.mono { font-size: 11px; }
.tx-cell { display: flex; align-items: center; gap: 7px; flex-wrap: wrap; }
.tx-cell .muted { font-size: 10.5px; }
.tx-link { border: none; background: none; padding: 0; font-size: 11px; color: var(--ink); text-decoration: underline; text-decoration-color: var(--line-2); text-underline-offset: 2px; cursor: pointer; display: inline-flex; align-items: center; gap: 3px; }
.tx-link:hover { color: var(--accent); text-decoration-color: currentColor; }
.dot { width: 8px; height: 8px; border-radius: 50%; background: var(--s, var(--none)); display: inline-block; flex: none; }
.btn { border: 1px solid var(--ink); border-radius: 6px; background: #FFF; padding: 8px 12px; font: inherit; font-size: 13px; font-weight: 600; cursor: pointer; }
.btn.primary { background: var(--ink); color: #FFF; }
.btn.primary:hover:not(:disabled) { background: #333; }
.btn:disabled { opacity: .6; cursor: progress; }
.verdict { display: flex; flex-direction: column; gap: 3px; padding: 8px 10px; font-size: 12px; line-height: 1.4; border-left: 3px solid; border-radius: 6px; }
.verdict.verified { background: var(--ok-bg); border-color: var(--ok); color: var(--ok); }
.verdict.mismatch, .verdict.unavailable { background: var(--bad-bg); border-color: var(--bad); color: var(--bad); }
.verdict.pending { background: var(--wait-bg); border-color: var(--wait); color: #7A4F10; }
.flow-line { display: inline-flex; align-items: center; gap: 4px; flex-wrap: wrap; }

/* block and agent heads */
.block-head, .agent-head { display: flex; align-items: center; gap: 12px; }
.block-head { border-left: 3px solid var(--s); background: var(--s-bg); border-radius: 6px; padding: 9px 12px; }
.block-head .big { font-size: 22px; font-weight: 700; letter-spacing: -.01em; }
.bh-main { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 2px; }
.bh-main .lbl { font-weight: 600; font-size: 14px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.bh-main .sub { font-size: 10.5px; color: var(--muted); }

/* records inside a block: roomy rows, readable line height */
.records { list-style: none; padding: 0; margin: 0; display: flex; flex-direction: column; }
.records li + li { border-top: 1px solid #F0F0F0; }
.records li button { width: 100%; display: flex; align-items: flex-start; gap: 10px; padding: 10px 6px; border: none; background: none; font: inherit; color: var(--ink); text-align: left; cursor: pointer; border-radius: 6px; }
.records li button:hover { background: #F7F7F7; }
.records .sw { margin-top: 5px; }
.r-main { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 3px; }
.r-top { display: flex; align-items: baseline; gap: 8px; min-width: 0; font-size: 12.5px; line-height: 1.4; }
.r-top b { font-weight: 600; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; min-width: 0; }
.r-what { flex: none; font-size: 10.5px; color: var(--muted); }
.r-text { font-size: 12.5px; line-height: 1.5; color: #444; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
.records .stance { margin-top: 2px; }
.k-decision { background: #161616; } .k-outcome { background: #C4C4C4; } .k-annotation { background: #8B6FCB; }
.k-manifest { background: #3D6FB6; } .k-system { background: #9BB3CC; } .k-error { background: #B42318; }

/* run overview */
.stats { display: grid; grid-template-columns: minmax(0, 1.4fr) repeat(3, minmax(0, 1fr)); border: 1px solid var(--line); border-radius: 8px; overflow: hidden; }
.stat { display: flex; flex-direction: column; gap: 1px; padding: 8px 9px; min-width: 0; }
.stat + .stat { border-left: 1px solid var(--line); }
.stat .v { font-size: 17px; font-weight: 600; line-height: 1.2; color: var(--ink); white-space: nowrap; }
.stat .v small { font-size: 11px; font-weight: 400; color: var(--muted); }
.stat .k { font-family: 'JetBrains Mono', monospace; font-size: 9px; letter-spacing: .05em; text-transform: uppercase; color: var(--muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
@container (max-width: 440px) {
  .stats { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .stat + .stat { border-left: 0; }
  .stat:nth-child(2n) { border-left: 1px solid var(--line); }
  .stat:nth-child(n + 3) { border-top: 1px solid var(--line); }
}
.stat.bad .v { color: var(--bad); }
.chain-stat { background: var(--s-bg); box-shadow: inset 3px 0 0 var(--s); padding-left: 13px; }
.chain-stat .v { font-size: 20px; color: var(--s); }
.chain-stat.s-none .v { color: var(--ink); }
.meter { display: block; height: 3px; margin-top: 4px; background: rgba(22, 22, 22, .08); border-radius: 2px; overflow: hidden; }
.meter i { display: block; height: 100%; background: var(--s); }
/* the question wraps in full: a line clamp showed a sliver of the next line inside the padding */
.question { font-size: 14px; font-weight: 600; line-height: 1.4; margin: 0; padding: 10px 12px; background: #FAFAFA; border-radius: 8px; overflow-wrap: anywhere; }
.profile { font-size: 12.5px; line-height: 1.55; color: #333; margin: 0; display: -webkit-box; -webkit-line-clamp: 6; -webkit-box-orient: vertical; overflow: hidden; }
.type-dot { width: 8px; height: 8px; border-radius: 50%; display: inline-block; }
.agents { list-style: none; padding: 0; margin: 0; display: grid; grid-template-columns: repeat(auto-fill, minmax(180px, 1fr)); column-gap: 14px; }
.agents button { width: 100%; display: flex; align-items: center; justify-content: space-between; gap: 8px; border: none; border-bottom: 1px solid #F0F0F0; background: none; padding: 6px 0; font: inherit; font-size: 12px; color: var(--ink); cursor: pointer; text-align: left; }
.agents button:hover .name { text-decoration: underline; }
.name { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; min-width: 0; }
.dash-link { font-size: 12px; color: var(--muted); align-self: flex-start; display: inline-flex; align-items: center; gap: 4px; }
.dash-link:hover { color: var(--ink); }
.dep-group { display: flex; flex-direction: column; gap: 2px; }
.dep-group + .dep-group { margin-top: 6px; }
.dep-group .k { font-size: 11px; color: var(--muted); margin-bottom: 2px; }
.dep-row { display: grid; grid-template-columns: minmax(0, 1fr) 90px 40px; align-items: center; gap: 8px; border: none; border-bottom: 1px solid #F0F0F0;
  background: none; padding: 6px 0; font: inherit; font-size: 12px; color: var(--ink); text-align: left; cursor: pointer; }
.dep-row:hover .name { text-decoration: underline; }
.dep-bar { height: 5px; background: #F0F0F0; display: block; border-radius: 3px; overflow: hidden; }
/* strength as darkness, like the graph's influence lines */
.dep-bar i { display: block; height: 100%; background: var(--ink); }
.dep-n { font-size: 10.5px; color: var(--muted); text-align: right; }

.dock-enter-active, .dock-leave-active { transition: transform .2s cubic-bezier(.2, .8, .2, 1), opacity .2s ease; }
.dock-enter-from, .dock-leave-to { transform: translateX(30px); opacity: 0; }
@media (prefers-reduced-motion: reduce) { .dock-enter-active, .dock-leave-active { transition: none; } .resize::before, .resize .grip { transition: none; } }
@media (max-width: 900px) { .inspector { width: 100vw; } .resize { display: none; } }
</style>
