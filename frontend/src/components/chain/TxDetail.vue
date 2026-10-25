<template>
  <div class="tx">
    <!-- the signature; its colour is the transaction's state on chain -->
    <section class="tx-head" :class="`s-${state}`" :title="STATE_TEXT[state]">
      <span class="sr">{{ STATE_TEXT[state] }}</span>
      <div class="sig">
        <code>{{ signature }}</code>
        <button type="button" class="copy" :title="copied ? 'Copied' : 'Copy signature'" :aria-label="copied ? 'Copied' : 'Copy signature'" @click="copy">
          <PhCheck v-if="copied" :size="13" /><PhCopy v-else :size="13" />
        </button>
      </div>
      <div v-if="view?.found" class="sub mono">
        <span>slot {{ view.slot }}</span><span>{{ agoText }}</span><span v-if="view.confirmation !== 'finalized' && view.confirmations != null">{{ view.confirmations }} confirmations</span>
      </div>
    </section>

    <p v-if="loading && !view" class="muted">Reading the transaction from the validator…</p>
    <div v-else-if="failure" class="notice bad"><strong>Could not load this transaction</strong><span>{{ failure }}</span></div>

    <template v-else-if="view">
      <div v-if="view.error" class="notice bad">
        <strong>Validator unreachable at {{ view.rpc }}</strong>
        <span>Showing what this machine recorded.</span>
      </div>
      <div v-else-if="!view.found" class="notice warn">
        <strong>Not on the validator at {{ view.rpc }}</strong>
        <span>It may have been reset since this run; the block is still stored here.</span>
      </div>

      <!-- records, then Merkle root, then memo, then this transaction -->
      <section v-if="a" class="card">
        <h4 :title="a.mode === 'merkle' ? 'One Merkle root per block' : 'Full records on chain'">Anchors</h4>
        <button type="button" class="row-link" :class="`s-${anchorState}`" :title="`${STATE_TEXT[anchorState]} · open the block`" @click="openBlock">
          <b class="mono">#{{ pad(a.index) }}</b><span class="lbl">{{ a.label }}</span>
          <span class="muted mono">{{ a.record_count }} records</span><PhArrowRight class="go" :size="13" />
        </button>
        <BlockTree v-if="leaves.length" :leaves="leaves" :agent-name="trail.agentName" @select="openRecord" />
        <ol class="path">
          <li><span class="step">records</span><span>{{ kindsLine }}</span></li>
          <li v-if="a.root"><span class="step">Merkle root</span><code :title="a.root">{{ short(a.root, 10) }}</code></li>
          <li v-if="memo"><span class="step">memo</span><code :title="memoTitle">{{ memo.kind === 'merkle' ? 'GOT1' : memo.kind === 'records' ? `MFA1 · ${memo.part}/${memo.parts}` : 'text' }}</code></li>
          <li class="last" :class="`s-${state}`" :title="STATE_TEXT[state]"><span class="step">transaction</span><span class="mono">{{ view.slot != null ? `slot ${view.slot}` : '—' }}</span></li>
        </ol>
        <!-- only what does not check out; a sound anchor needs no list -->
        <div v-if="problems.length" class="notice bad">
          <span v-for="p in problems" :key="p" class="problem"><PhWarning :size="13" weight="bold" />{{ p }}</span>
        </div>
      </section>
      <section v-else class="card">
        <h4>Anchors</h4>
        <p class="muted">Not sent by this simulation's audit trail.</p>
      </section>

      <section v-if="view.memos?.length" class="card">
        <h4 title="Written with the SPL Memo program">Memo</h4>
        <div v-for="(m, i) in view.memos" :key="i" class="memo">
          <template v-if="m.kind === 'merkle'">
            <p class="memo-text mono"><span class="seg marker" title="School of Thought anchor, version 1">GOT1</span>:<span class="seg root" :title="`Merkle root ${m.root}`">{{ m.root }}</span>:<span
              class="seg" title="record count (hex)">{{ hex(m.count) }}</span>:<span class="seg" title="first sequence (hex)">{{ hex(m.first_sequence) }}</span>:<span
              class="seg" title="last sequence (hex)">{{ hex(m.last_sequence) }}</span></p>
            <dl class="facts">
              <dt>records</dt><dd class="mono">{{ m.count }}</dd>
              <dt>sequence</dt><dd class="mono">{{ m.first_sequence }}–{{ m.last_sequence }}</dd>
            </dl>
          </template>
          <template v-else-if="m.kind === 'records'">
            <dl class="facts">
              <dt>format</dt><dd>MFA1 · part {{ m.part }} of {{ m.parts }}</dd>
              <dt>block</dt><dd class="mono" :title="m.batch_id">{{ short(m.batch_id, 10) }}</dd>
              <dt>payload</dt><dd class="mono">{{ m.payload_chars }} chars</dd>
            </dl>
          </template>
          <p v-else class="memo-text mono">{{ m.text }}</p>
        </div>
      </section>

      <section v-if="view.found" class="card">
        <h4>Transaction</h4>
        <dl class="facts">
          <dt>time</dt><dd>{{ timeText }}</dd>
          <dt>fee</dt><dd class="mono" :title="`${view.fee} lamports`">{{ sol(view.fee) }} SOL</dd>
          <template v-if="view.compute_units != null"><dt>compute</dt><dd class="mono">{{ view.compute_units.toLocaleString('en-US') }} units</dd></template>
          <dt>signer</dt><dd class="mono" :title="view.signer_matches_run ? 'This run\'s key' : 'Not this run\'s key'">{{ view.signer }}</dd>
          <dt>programs</dt><dd>{{ programs }}</dd>
          <dt>blockhash</dt><dd class="mono">{{ view.recent_blockhash }}</dd>
          <dt>version</dt><dd class="mono">{{ view.version }}</dd>
          <dt>cluster</dt><dd class="mono" :title="view.local ? 'Local validator' : ''">{{ view.rpc }}</dd>
        </dl>
      </section>

      <details v-if="view.logs?.length" class="card logs">
        <summary>Logs · {{ view.logs.length }} lines</summary>
        <pre>{{ view.logs.join('\n') }}</pre>
      </details>

      <div class="foot">
        <button type="button" class="btn" :disabled="loading" @click="load"><PhArrowsClockwise :size="13" />{{ loading ? 'Reading…' : 'Read again' }}</button>
        <a v-if="view.explorer_url" class="btn" :href="view.explorer_url" target="_blank" rel="noopener">Solana Explorer <PhArrowUpRight :size="13" /></a>
        <span v-else-if="view.local" class="muted" title="Browsers block public sites from reaching a validator on this machine">Local validator: not on the public Explorer</span>
      </div>
    </template>
  </div>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { PhArrowRight, PhArrowsClockwise, PhArrowUpRight, PhCheck, PhCopy, PhWarning } from '@phosphor-icons/vue'
import { getTransaction } from '../../api/audit'
import { setFocus, useAuditTrail } from '../../composables/auditTrail'
import BlockTree from './BlockTree.vue'

// One anchoring transaction, as the validator returns it, joined to the block of this
// simulation it anchors. Inside the inspector (embedded) the block and records open
// there; on the standalone page they open the run page with it focused. State is shown by colour.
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

const STATE_TEXT = { finalized: 'Finalized on Solana', sent: 'Sent, not final yet', failed: 'Transaction failed', none: 'Not on chain' }
const state = computed(() => {
  const v = view.value
  if (!v || v.error || !v.found) return 'none'
  if (!v.success) return 'failed'
  return v.confirmation === 'finalized' ? 'finalized' : 'sent'
})
const anchorState = computed(() => (a.value?.state === 'finalized' ? 'finalized' : state.value))
const memoTitle = computed(() => (memo.value?.kind === 'merkle' ? 'GOT1 · root · record count · sequence range' : memo.value?.kind === 'records' ? 'MFA1 · full records' : 'Plain text memo'))

// Links of the chain from the stored records to this transaction that fail; passing ones are not listed
const problems = computed(() => {
  const v = view.value
  if (!v || !a.value) return []
  const out = []
  if (!a.value.root_matches_records) out.push("The records stored here no longer hash to this block's root")
  if (v.found && memo.value && !memo.value.matches_block) out.push('The memo does not match this block')
  if (v.found && !v.signer_matches_run) out.push("Signed by a different key than this run's")
  if (v.same_cluster === false) out.push('This validator is not the cluster the run anchored to')
  return out
})

const KINDS = { decision: 'decisions', outcome: 'outcomes', outcome_unknown: 'unknown outcomes', annotation: 'tags',
  round_manifest: 'seals', command_manifest: 'interview seals', capture_error: 'rejected', run_start: 'run start',
  question: 'question', assumption: 'assumptions', recovery_manifest: 'closing record' }
const kindsLine = computed(() => Object.entries(a.value?.kinds || {}).map(([k, n]) => `${n} ${KINDS[k] || k.replace('_', ' ')}`).join(' · '))
const programs = computed(() => [...new Set((view.value?.instructions || []).map(i => i.program))].join(', ') || '—')
const agoText = computed(() => {
  const t = view.value?.block_time
  if (!t) return ''
  const mins = Math.round((Date.now() - t * 1000) / 60000)
  return mins < 1 ? 'just now' : mins < 60 ? `${mins} min ago` : mins < 1440 ? `${Math.round(mins / 60)} h ago` : `${Math.round(mins / 1440)} d ago`
})
const timeText = computed(() => {
  const t = view.value?.block_time
  return t ? new Date(t * 1000).toLocaleString('en-GB') : '—'
})

function openBlock () {
  if (props.embedded && leaves.value.length) setFocus(props.simulationId, { batchId: a.value.batch_id, eventId: null })
  else router.push({ name: 'SimulationRun', params: { simulationId: props.simulationId } })
    .then(() => setFocus(props.simulationId, { batchId: a.value.batch_id, eventId: null }))
}
function openRecord (id) {
  if (props.embedded) setFocus(props.simulationId, { batchId: a.value.batch_id, eventId: id })
  else router.push({ name: 'SimulationRun', params: { simulationId: props.simulationId } })
    .then(() => setFocus(props.simulationId, { batchId: a.value.batch_id, eventId: id }))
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
.tx {
  --ok: #2F7D4F; --ok-bg: #EEF6F1; --wait: #B7791F; --wait-bg: #FBF3E4; --bad: #B42318; --bad-bg: #FBEAE8; --none: #A3A3A3; --none-bg: #F5F5F5;
  display: flex; flex-direction: column; gap: 12px; font-family: 'Space Grotesk', system-ui, sans-serif; color: #161616;
}
.s-finalized { --s: var(--ok); --s-bg: var(--ok-bg); }
.s-sent { --s: var(--wait); --s-bg: var(--wait-bg); }
.s-failed { --s: var(--bad); --s-bg: var(--bad-bg); }
.s-none { --s: var(--none); --s-bg: var(--none-bg); }
.tx > * { flex-shrink: 0; }
.mono, code { font-family: 'JetBrains Mono', monospace; }
.muted { color: #6B6B6B; font-size: 12px; margin: 0; }
.sr { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); white-space: nowrap; }
.tx-head { position: relative; display: flex; flex-direction: column; gap: 4px; padding: 9px 10px 9px 12px; background: var(--s-bg); border-left: 3px solid var(--s); border-radius: 6px; }
.sig { display: flex; align-items: flex-start; gap: 8px; }
.sig code { flex: 1; min-width: 0; font-size: 11.5px; font-weight: 600; line-height: 1.5; overflow-wrap: anywhere; user-select: all; }
.copy { flex: none; width: 26px; height: 26px; display: inline-grid; place-items: center; border: 1px solid #D7D7D7; border-radius: 6px; background: #FFF; color: #161616; cursor: pointer; padding: 0; }
.copy:hover { border-color: #161616; }
.sub { display: flex; flex-wrap: wrap; gap: 4px 12px; font-size: 10.5px; color: #6B6B6B; }
.notice { display: flex; flex-direction: column; gap: 3px; padding: 8px 10px; font-size: 12px; line-height: 1.4; border-left: 3px solid; border-radius: 6px; }
.notice.bad { background: var(--bad-bg); border-color: var(--bad); color: var(--bad); }
.notice.warn { background: var(--wait-bg); border-color: var(--wait); color: #7A4F10; }
.problem { display: flex; align-items: flex-start; gap: 6px; }
.problem svg { flex: none; margin-top: 2px; }
.card { border: 1px solid #E8E8E8; border-radius: 8px; padding: 11px 12px; display: flex; flex-direction: column; gap: 9px; }
h4 { font-family: 'JetBrains Mono', monospace; font-size: 9.5px; font-weight: 600; letter-spacing: .08em; text-transform: uppercase; color: #6B6B6B; margin: 0; }
.row-link { display: flex; align-items: center; gap: 8px; border: 1px solid #E8E8E8; border-left: 3px solid var(--s); border-radius: 6px; background: var(--s-bg);
  padding: 7px 9px; font: inherit; font-size: 12px; color: #161616; cursor: pointer; text-align: left; }
.row-link:hover { border-color: #D4531F; border-left-color: var(--s); }
.row-link .lbl { font-weight: 600; }
.row-link .go { margin-left: auto; color: #6B6B6B; flex: none; }
.row-link:hover .go { color: #D4531F; }
/* the anchoring path, drawn as a short chain; the last node is this transaction, in its state's colour */
.path { list-style: none; margin: 0; padding: 0 0 0 2px; display: flex; flex-direction: column; font-size: 12px; }
.path li { position: relative; display: grid; grid-template-columns: 92px minmax(0, 1fr); gap: 8px; padding: 4px 0 4px 16px; min-width: 0; line-height: 1.4; }
.path li::before { content: ''; position: absolute; left: 0; top: 9px; width: 7px; height: 7px; background: #161616; border-radius: 1px; }
.path li:not(:last-child)::after { content: ''; position: absolute; left: 3px; top: 16px; bottom: -9px; border-left: 1px solid #D7D7D7; }
.path li.last::before { background: var(--s); border-radius: 50%; }
.path .step { color: #6B6B6B; }
.path code { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.memo { display: flex; flex-direction: column; gap: 8px; }
.memo-text { margin: 0; font-size: 11px; line-height: 1.6; background: #FAFAFA; border: 1px solid #F0F0F0; border-radius: 6px; padding: 7px 8px; overflow-wrap: anywhere; }
.seg { padding: 0 1px; }
.seg.marker { background: #161616; color: #FFF; padding: 0 4px; border-radius: 2px; }
.seg.root { font-weight: 700; }
.facts { display: grid; grid-template-columns: 92px minmax(0, 1fr); gap: 5px 10px; font-size: 12px; line-height: 1.4; margin: 0; }
.facts dt { color: #6B6B6B; }
.facts dd { margin: 0; min-width: 0; overflow-wrap: anywhere; }
.facts dd.mono { font-size: 11px; }
.logs summary { cursor: pointer; font-family: 'JetBrains Mono', monospace; font-size: 9.5px; font-weight: 600; letter-spacing: .08em; text-transform: uppercase; color: #6B6B6B; }
.logs pre { margin: 8px 0 0; white-space: pre-wrap; overflow-wrap: anywhere; font-family: 'JetBrains Mono', monospace; font-size: 10.5px; line-height: 1.5; background: #FAFAFA; border: 1px solid #F0F0F0; border-radius: 6px; padding: 8px; max-height: 260px; overflow: auto; }
.foot { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
.btn { border: 1px solid #D7D7D7; border-radius: 6px; background: #FFF; color: #161616; padding: 6px 11px; font: inherit; font-size: 12px; font-weight: 600; cursor: pointer; text-decoration: none; display: inline-flex; align-items: center; gap: 6px; }
.btn:hover:not(:disabled) { border-color: #161616; }
.btn:disabled { opacity: .6; cursor: progress; }
</style>
