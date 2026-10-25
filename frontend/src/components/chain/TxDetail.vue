<template>
  <div class="tx">
    <section class="tx-head">
      <div class="title-row">
        <span class="k">Solana transaction</span>
        <span v-if="view" class="pill" :class="pill.cls">{{ pill.text }}</span>
      </div>
      <div class="sig">
        <code>{{ signature }}</code>
        <button type="button" class="copy" @click="copy">{{ copied ? 'Copied' : 'Copy' }}</button>
      </div>
    </section>

    <p v-if="loading && !view" class="muted">Reading the transaction from the validator…</p>
    <div v-else-if="failure" class="notice bad"><strong>Could not load this transaction</strong><span>{{ failure }}</span></div>

    <template v-else-if="view">
      <div v-if="view.error" class="notice bad">
        <strong>Could not reach the validator at {{ view.rpc }}</strong>
        <span>Is it running? What this machine recorded about the transaction is below.</span>
      </div>
      <div v-else-if="!view.found" class="notice warn">
        <strong>The validator at {{ view.rpc }} has no record of it</strong>
        <span>It may have been reset since this run. The block it anchored is still stored here.</span>
      </div>

      <!-- records → Merkle root → memo → this transaction -->
      <section v-if="a" class="card chain-card">
        <h4>What it anchors <small>{{ a.mode === 'merkle' ? 'one Merkle root per block' : 'full records on chain' }}</small></h4>
        <button type="button" class="row-link" @click="openBlock">
          <b class="mono">#{{ pad(a.index) }}</b><span class="lbl">{{ a.label }}</span>
          <span class="muted">{{ a.record_count }} records</span><span class="go">open block →</span>
        </button>
        <BlockTree v-if="leaves.length" :leaves="leaves" :agent-name="trail.agentName" @select="openRecord" />
        <ol class="path">
          <li><span class="step">records</span><span>{{ kindsLine }}</span></li>
          <li v-if="a.root"><span class="step">Merkle root</span><code :title="a.root">{{ short(a.root, 10) }}</code></li>
          <li v-if="memo"><span class="step">memo</span><code>{{ memo.kind === 'merkle' ? 'GOT1 · root · count · range' : memo.kind === 'records' ? `MFA1 · part ${memo.part} of ${memo.parts}` : 'text' }}</code></li>
          <li><span class="step">transaction</span><span>{{ view.slot != null ? `slot ${view.slot} · ` : '' }}{{ confirmationText }}</span></li>
        </ol>
        <ul class="checks">
          <li v-for="c in checks" :key="c.text" :class="c.state"><i>{{ c.state === 'ok' ? '✓' : c.state === 'bad' ? '✕' : '?' }}</i>{{ c.text }}</li>
        </ul>
      </section>
      <section v-else class="card">
        <h4>What it anchors</h4>
        <p class="muted">This simulation's audit trail did not send this transaction.</p>
      </section>

      <section v-if="view.memos?.length" class="card">
        <h4>Memo <small>written with the SPL Memo program</small></h4>
        <div v-for="(m, i) in view.memos" :key="i" class="memo">
          <template v-if="m.kind === 'merkle'">
            <p class="memo-text mono"><span class="seg marker" title="GitOfThought anchor, version 1">GOT1</span>:<span class="seg root" :title="m.root">{{ m.root }}</span>:<span
              class="seg" title="record count (hex)">{{ hex(m.count) }}</span>:<span class="seg" title="first sequence (hex)">{{ hex(m.first_sequence) }}</span>:<span
              class="seg" title="last sequence (hex)">{{ hex(m.last_sequence) }}</span></p>
            <dl class="facts">
              <dt>format</dt><dd>GOT1 · GitOfThought Merkle anchor</dd>
              <dt>Merkle root</dt><dd class="mono">{{ m.root }}</dd>
              <dt>records</dt><dd>{{ m.count }}</dd>
              <dt>sequence</dt><dd class="mono">{{ m.first_sequence }} – {{ m.last_sequence }}</dd>
            </dl>
          </template>
          <template v-else-if="m.kind === 'records'">
            <dl class="facts">
              <dt>format</dt><dd>MFA1 · full records, part {{ m.part }} of {{ m.parts }}</dd>
              <dt>block</dt><dd class="mono">{{ short(m.batch_id, 10) }}</dd>
              <dt>payload</dt><dd>{{ m.payload_chars }} characters</dd>
            </dl>
          </template>
          <p v-else class="memo-text mono">{{ m.text }}</p>
        </div>
      </section>

      <section v-if="view.found" class="card">
        <h4>Transaction</h4>
        <dl class="facts">
          <dt>result</dt><dd><i class="dot" :class="view.success ? 'finalized' : 'failed'"></i>{{ view.success ? 'Succeeded' : 'Failed' }} · {{ confirmationText }}</dd>
          <dt>slot</dt><dd class="mono">{{ view.slot }}</dd>
          <dt>time</dt><dd>{{ timeText }}</dd>
          <dt>fee</dt><dd>{{ sol(view.fee) }} SOL <span class="muted">· {{ view.fee }} lamports</span></dd>
          <template v-if="view.compute_units != null"><dt>compute</dt><dd>{{ view.compute_units.toLocaleString('en-US') }} units</dd></template>
          <dt>signer</dt><dd><span class="mono">{{ view.signer }}</span><span v-if="view.signer_matches_run" class="tag ok">this run's key</span></dd>
          <dt>programs</dt><dd>{{ programs }}</dd>
          <dt>blockhash</dt><dd class="mono">{{ view.recent_blockhash }}</dd>
          <dt>version</dt><dd>{{ view.version }}</dd>
          <dt>cluster</dt><dd><span class="mono">{{ view.rpc }}</span><span v-if="view.local" class="muted"> · local validator</span></dd>
        </dl>
      </section>

      <details v-if="view.logs?.length" class="card logs">
        <summary>Program logs · {{ view.logs.length }} lines</summary>
        <pre>{{ view.logs.join('\n') }}</pre>
      </details>

      <div class="foot">
        <button type="button" class="btn" :disabled="loading" @click="load">{{ loading ? 'Reading…' : 'Read again' }}</button>
        <a v-if="view.explorer_url" class="btn" :href="view.explorer_url" target="_blank" rel="noopener">Solana Explorer ↗</a>
      </div>
      <p v-if="view.local" class="muted note">
        Read straight from the validator at {{ view.rpc }}. The public Solana Explorer can't show local transactions:
        browsers block public sites from reaching a validator on your machine.
      </p>
    </template>
  </div>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { getTransaction } from '../../api/audit'
import { setFocus, useAuditTrail } from '../../composables/auditTrail'
import BlockTree from './BlockTree.vue'

// One anchoring transaction, as the validator returns it, joined to the block of this
// simulation it anchors. Inside the inspector (embedded) the block and records open
// there; on the standalone page they open the chain dashboard.
const props = defineProps({
  simulationId: { type: String, required: true },
  signature: { type: String, required: true },
  embedded: { type: Boolean, default: true }
})
const router = useRouter()
const trail = useAuditTrail(computed(() => props.simulationId))
const view = ref(null)
const loading = ref(false)
const failure = ref(null)
const copied = ref(false)

async function load () {
  loading.value = true
  failure.value = null
  try {
    view.value = (await getTransaction(props.simulationId, props.signature)).data
  } catch (e) {
    view.value = null
    failure.value = e?.response?.data?.error || e.message
  } finally {
    loading.value = false
  }
}
watch(() => [props.simulationId, props.signature], () => { view.value = null; load() }, { immediate: true })

const a = computed(() => view.value?.anchors || null)
const memo = computed(() => view.value?.memos?.[0] || null)
const leaves = computed(() => (trail.chain.value?.blocks || []).find(b => b.batch_id === a.value?.batch_id)?.leaves || [])

const confirmationText = computed(() => {
  const v = view.value
  if (!v) return ''
  if (v.confirmation === 'finalized') return 'finalized'
  if (v.confirmation) return `${v.confirmation}${v.confirmations != null ? ` · ${v.confirmations} confirmations` : ''}`
  return a.value?.state || 'unknown'
})
const pill = computed(() => {
  const v = view.value
  if (!v) return { cls: '', text: '' }
  if (v.error) return { cls: 'unknown', text: 'Validator offline' }
  if (!v.found) return { cls: 'unknown', text: 'Not on this validator' }
  if (!v.success) return { cls: 'bad', text: 'Failed' }
  if (v.confirmation === 'finalized') return { cls: 'ok', text: 'Finalized' }
  return { cls: 'pending', text: v.confirmation || 'Pending' }
})

// Each link of the chain from the stored records to this transaction
const checks = computed(() => {
  const v = view.value
  if (!v || !a.value) return []
  const known = v.found
  const state = ok => (!known ? 'unknown' : ok ? 'ok' : 'bad')
  const list = [{
    state: a.value.root_matches_records ? 'ok' : 'bad',
    text: a.value.root_matches_records
      ? `The ${a.value.record_count} records stored here hash to this block's Merkle root`
      : "The records stored here no longer hash to this block's root"
  }]
  if (memo.value || !known) {
    list.push({
      state: state(!!memo.value?.matches_block),
      text: known
        ? memo.value?.matches_block ? `The memo carries block #${pad(a.value.index)}'s root, record count and sequence range` : 'The memo does not match this block'
        : 'Memo not checked: the validator did not return the transaction'
    })
  }
  if (known) list.push({ state: state(v.signer_matches_run), text: v.signer_matches_run ? `Signed by this run's key ${short(v.signer, 4)}` : 'Signed by a different key than this run' })
  if (v.same_cluster != null) list.push({ state: v.same_cluster ? 'ok' : 'bad', text: v.same_cluster ? 'On the cluster the run anchored to (genesis hash matches)' : 'This validator is not the cluster the run used' })
  if (known) list.push({ state: v.confirmation === 'finalized' && v.success ? 'ok' : 'unknown', text: v.confirmation === 'finalized' ? 'Finalized: it can no longer be rolled back' : 'Not finalized yet' })
  return list
})

const KINDS = { decision: 'decisions', outcome: 'outcomes', outcome_unknown: 'unknown outcomes', annotation: 'observer tags',
  round_manifest: 'round seals', command_manifest: 'interview seals', capture_error: 'rejected turns', run_start: 'run start',
  question: 'question', assumption: 'assumptions', recovery_manifest: 'closing record' }
const kindsLine = computed(() => Object.entries(a.value?.kinds || {}).map(([k, n]) => `${n} ${KINDS[k] || k.replace('_', ' ')}`).join(' · '))
const programs = computed(() => [...new Set((view.value?.instructions || []).map(i => i.program))].join(', ') || '—')
const timeText = computed(() => {
  const t = view.value?.block_time
  if (!t) return '—'
  const date = new Date(t * 1000)
  const mins = Math.round((Date.now() - date.getTime()) / 60000)
  const ago = mins < 1 ? 'just now' : mins < 60 ? `${mins} min ago` : mins < 1440 ? `${Math.round(mins / 60)} h ago` : `${Math.round(mins / 1440)} d ago`
  return `${date.toLocaleString('en-GB')} · ${ago}`
})

function openBlock () {
  if (props.embedded && leaves.value.length) setFocus(props.simulationId, { batchId: a.value.batch_id, eventId: null })
  else router.push({ name: 'Chain', params: { simulationId: props.simulationId }, query: { block: a.value.batch_id } })
}
function openRecord (id) {
  if (props.embedded) setFocus(props.simulationId, { batchId: a.value.batch_id, eventId: id })
  else router.push({ name: 'Chain', params: { simulationId: props.simulationId }, query: { event: id } })
}
async function copy () {
  try {
    await navigator.clipboard.writeText(props.signature)
    copied.value = true
    setTimeout(() => { copied.value = false }, 1500)
  } catch (e) { /* clipboard blocked: the signature is selectable */ }
}

const pad = n => (typeof n === 'number' ? String(n).padStart(3, '0') : n)
const short = (s, n = 6) => (!s ? '—' : s.length <= n * 2 + 1 ? s : `${s.slice(0, n)}…${s.slice(-4)}`)
const hex = n => Number(n).toString(16).padStart(8, '0')
const sol = lamports => (lamports == null ? '—' : (lamports / 1e9).toFixed(6).replace(/0+$/, '').replace(/\.$/, ''))
</script>

<style scoped>
.tx { display: flex; flex-direction: column; gap: 12px; font-family: 'Space Grotesk', system-ui, sans-serif; color: #000; }
.tx > * { flex-shrink: 0; }
.mono, code { font-family: 'JetBrains Mono', monospace; }
.muted { color: #888; font-size: 12px; }
.tx-head { display: flex; flex-direction: column; gap: 6px; }
.title-row { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.k { font-family: 'JetBrains Mono', monospace; font-size: 10px; letter-spacing: .08em; text-transform: uppercase; color: #777; }
.pill { font-family: 'JetBrains Mono', monospace; font-size: 10px; text-transform: uppercase; padding: 3px 8px; border: 1px solid; }
.pill.ok { background: #EAF7EC; border-color: #2E7D32; color: #1B5E20; }
.pill.pending { background: #FFF6E5; border-color: #FF9800; color: #8A5300; }
.pill.bad { background: #FDECEA; border-color: #C62828; color: #B71C1C; }
.pill.unknown { background: #F5F5F5; border-color: #BDBDBD; color: #555; }
.sig { display: flex; align-items: flex-start; gap: 8px; }
.sig code { flex: 1; min-width: 0; font-size: 12px; font-weight: 700; line-height: 1.45; overflow-wrap: anywhere; user-select: all; }
.copy { flex: none; border: 1px solid #000; background: #FFF; font: inherit; font-size: 11px; padding: 3px 8px; cursor: pointer; }
.copy:hover { background: #000; color: #FFF; }
.notice { display: flex; flex-direction: column; gap: 2px; padding: 8px 10px; font-size: 12px; border: 1px solid; }
.notice.bad { background: #FDECEA; border-color: #C62828; color: #B71C1C; }
.notice.warn { background: #FFF6E5; border-color: #FF9800; color: #8A5300; }
.card { border: 1px solid #E0E0E0; padding: 11px; display: flex; flex-direction: column; gap: 8px; }
.chain-card { border: 2px solid #000; box-shadow: 4px 4px 0 #000; }
h4 { font-family: 'JetBrains Mono', monospace; font-size: 10px; letter-spacing: .08em; text-transform: uppercase; display: flex; justify-content: space-between; gap: 8px; margin: 0; }
h4 small { text-transform: none; letter-spacing: 0; color: #999; font-weight: 400; }
.row-link { display: flex; align-items: center; gap: 8px; border: 1px solid #000; background: #FFF; padding: 7px 9px; font: inherit; font-size: 12px; cursor: pointer; text-align: left; }
.row-link:hover { background: #FFF3EE; border-color: #FF5722; }
.row-link .lbl { font-weight: 700; }
.row-link .go { margin-left: auto; color: #FF5722; font-weight: 700; white-space: nowrap; }
/* the anchoring path, drawn as a short chain */
.path { list-style: none; margin: 0; padding: 0 0 0 4px; display: flex; flex-direction: column; font-size: 12px; }
.path li { position: relative; display: grid; grid-template-columns: 96px minmax(0, 1fr); gap: 8px; padding: 4px 0 4px 16px; min-width: 0; }
.path li::before { content: ''; position: absolute; left: 0; top: 9px; width: 8px; height: 8px; background: #000; }
.path li:not(:last-child)::after { content: ''; position: absolute; left: 3.5px; top: 17px; bottom: -9px; border-left: 1px solid #000; }
.path li:last-child::before { background: #FF5722; }
.path .step { color: #777; }
.path code { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.checks { list-style: none; margin: 0; padding: 8px 0 0; border-top: 1px solid #EEE; display: flex; flex-direction: column; gap: 4px; font-size: 12px; line-height: 1.4; }
.checks li { display: flex; gap: 8px; }
.checks i { flex: none; width: 16px; height: 16px; display: inline-grid; place-items: center; font-style: normal; font-size: 10px; font-weight: 700; color: #FFF; }
.checks .ok i { background: #2E7D32; }
.checks .bad i { background: #C62828; }
.checks .unknown i { background: #BDBDBD; }
.checks .bad { color: #B71C1C; }
.memo { display: flex; flex-direction: column; gap: 8px; }
.memo-text { margin: 0; font-size: 11px; line-height: 1.6; background: #FAFAFA; border: 1px solid #EEE; padding: 7px 8px; overflow-wrap: anywhere; }
.seg { padding: 0 1px; }
.seg.marker { background: #000; color: #FFF; padding: 0 4px; }
.seg.root { color: #FF5722; font-weight: 700; }
.facts { display: grid; grid-template-columns: 96px minmax(0, 1fr); gap: 4px 10px; font-size: 12px; margin: 0; }
.facts dt { color: #777; }
.facts dd { margin: 0; min-width: 0; overflow-wrap: anywhere; }
.tag { font-family: 'JetBrains Mono', monospace; font-size: 9px; text-transform: uppercase; padding: 1px 5px; margin-left: 6px; border: 1px solid; white-space: nowrap; }
.tag.ok { border-color: #2E7D32; color: #1B5E20; }
.dot { width: 8px; height: 8px; border-radius: 50%; background: #BDBDBD; display: inline-block; margin-right: 5px; }
.dot.finalized { background: #4CAF50; }
.dot.failed { background: #C62828; }
.logs summary { cursor: pointer; font-family: 'JetBrains Mono', monospace; font-size: 10px; letter-spacing: .08em; text-transform: uppercase; }
.logs pre { margin: 0; white-space: pre-wrap; overflow-wrap: anywhere; font-family: 'JetBrains Mono', monospace; font-size: 10.5px; line-height: 1.5; background: #FAFAFA; border: 1px solid #EEE; padding: 8px; max-height: 260px; overflow: auto; }
.foot { display: flex; gap: 8px; flex-wrap: wrap; }
.btn { border: 2px solid #000; background: #FFF; color: #000; padding: 7px 12px; font: inherit; font-size: 13px; font-weight: 700; cursor: pointer; text-decoration: none; }
.btn:hover:not(:disabled) { background: #000; color: #FFF; }
.btn:disabled { opacity: .6; cursor: progress; }
.note { margin: 0; line-height: 1.45; }
</style>
