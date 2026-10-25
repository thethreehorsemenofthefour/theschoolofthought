import { computed, onBeforeUnmount, reactive, ref, shallowRef, unref, watch } from 'vue'
import { peekChainFull, peekDecisions, peekRuns } from '../api/audit'

// One shared model of a simulation's runs and audit chain, used by every part of the
// MiroFish screens:
//   runs      which run is being looked at (current, archived, or audit-only)
//   trail     that run's decisions and chain (polled once per page, however many parts read it)
//   focus     what is selected: an agent, a block (round) and/or a record
//   inspector the docked panel on the right, which follows the focus
// Selecting something anywhere (feed card, graph node, block, inspector) updates the focus,
// and the feed, graph, run bar and inspector all react to it.

const POLL_MS = 4000
const RUNS_POLL_MS = 8000

// ---------------------------------------------------------------- runs

const runLists = reactive({}) // simulationId -> run list from /api/simulation/<id>/runs
const selectedRunIds = reactive({}) // simulationId -> run id ('current', archive id, 'audit-xxxx')
const runPollers = new Map()

function subscribeRuns (simulationId) {
  if (!simulationId) return null
  let poller = runPollers.get(simulationId)
  if (!poller) {
    poller = {
      subscribers: 0,
      timer: null,
      async load () { const runs = await peekRuns(simulationId); if (runs) runLists[simulationId] = runs }
    }
    runPollers.set(simulationId, poller)
  }
  poller.subscribers++
  if (!poller.timer) {
    poller.load()
    poller.timer = setInterval(() => { if (!document.hidden) poller.load() }, RUNS_POLL_MS)
  }
  return poller
}
function unsubscribeRuns (poller) {
  if (!poller) return
  poller.subscribers--
  if (poller.subscribers <= 0) { clearInterval(poller.timer); poller.timer = null }
}

export function selectedRunOf (simulationId) {
  const runs = runLists[simulationId] || []
  const id = selectedRunIds[simulationId]
  return runs.find(r => r.id === id) || runs[0] || null
}
export function isViewingCurrent (simulationId) {
  const run = selectedRunOf(simulationId)
  return !run || run.kind === 'current'
}
export function selectRun (simulationId, runId) {
  if (!simulationId) return
  if (selectedRunIds[simulationId] === runId) return
  selectedRunIds[simulationId] = runId
  clearFocus(simulationId)
}
// The audit run behind the selected run; null means "newest" (a run that has not
// created its audit trail yet, or before the run list has loaded).
function auditRunIdOf (simulationId) {
  return selectedRunOf(simulationId)?.audit_run_id || null
}

export function useRuns (simulationIdSource) {
  const simulationId = computed(() => unref(simulationIdSource) || null)
  const poller = shallowRef(null)
  watch(simulationId, id => { unsubscribeRuns(poller.value); poller.value = subscribeRuns(id) }, { immediate: true })
  onBeforeUnmount(() => { unsubscribeRuns(poller.value); poller.value = null })
  return {
    runs: computed(() => runLists[simulationId.value] || []),
    selected: computed(() => selectedRunOf(simulationId.value)),
    isCurrent: computed(() => isViewingCurrent(simulationId.value)),
    select: id => selectRun(simulationId.value, id),
    refresh: () => poller.value?.load()
  }
}

// ---------------------------------------------------------------- trail

const trails = new Map()

function createTrail (simulationId, auditRunId) {
  const trail = {
    decisions: ref(null),
    chain: ref(null),
    subscribers: 0,
    timer: null,
    async load () {
      const [decisions, chain] = await Promise.all([
        peekDecisions(simulationId, auditRunId), peekChainFull(simulationId, auditRunId)
      ])
      trail.decisions.value = decisions
      trail.chain.value = chain
    }
  }
  return trail
}
function subscribeTrail (simulationId, auditRunId) {
  if (!simulationId) return null
  const key = `${simulationId}|${auditRunId || ''}`
  let trail = trails.get(key)
  if (!trail) { trail = createTrail(simulationId, auditRunId); trails.set(key, trail) }
  trail.subscribers++
  if (!trail.timer) {
    trail.load()
    trail.timer = setInterval(() => { if (!document.hidden) trail.load() }, POLL_MS)
  }
  return trail
}
function unsubscribeTrail (trail) {
  if (!trail) return
  trail.subscribers--
  if (trail.subscribers <= 0) { clearInterval(trail.timer); trail.timer = null }
}

// What an action created, keyed the same way on both sides: the feed's action_args
// and the audit outcome's result carry the same post, comment or quote ids.
function createdId (action, args) {
  if (action === 'CREATE_POST') return args.post_id
  if (action === 'CREATE_COMMENT') return args.comment_id
  if (action === 'QUOTE_POST' || action === 'REPOST') return args.new_post_id ?? args.post_id
  return null
}
const TARGETS = ['post_id', 'comment_id', 'quoted_id', 'followee_id', 'user_id', 'query']

export function buildIndex (data) {
  const byId = new Map()
  const byCreated = new Map()
  const byTurn = new Map()
  const byAgent = new Map()
  const byEntity = new Map()
  for (const d of data?.decisions || []) {
    byId.set(d.event_id, d)
    const created = createdId(d.action, d.outcome?.result || {})
    if (created != null) byCreated.set(`${d.platform}|${d.action}|${created}`, d)
    const turn = `${d.platform}|${d.round}|${d.agent_id}|${d.action}`
    if (!byTurn.has(turn)) byTurn.set(turn, [])
    byTurn.get(turn).push(d)
    if (d.agent_id != null) {
      if (!byAgent.has(String(d.agent_id))) byAgent.set(String(d.agent_id), [])
      byAgent.get(String(d.agent_id)).push(d)
    }
    if (d.entity_uuid) {
      if (!byEntity.has(d.entity_uuid)) byEntity.set(d.entity_uuid, [])
      byEntity.get(d.entity_uuid).push(d)
    }
  }
  const errorsByAgent = new Map()
  for (const e of data?.capture_errors || []) {
    if (e.reason?.startsWith('Model turn returned')) {
      errorsByAgent.set(String(e.agent_id), (errorsByAgent.get(String(e.agent_id)) || 0) + 1)
    }
  }
  return { byId, byCreated, byTurn, byAgent, byEntity, errorsByAgent }
}

// Find the audit decision behind one feed action.
export function matchAction (index, action) {
  if (!index || !action) return null
  const args = action.action_args || {}
  const created = createdId(action.action_type, args)
  if (created != null) {
    const hit = index.byCreated.get(`${action.platform}|${action.action_type}|${created}`)
    if (hit) return hit
  }
  const turn = index.byTurn.get(`${action.platform}|${action.round_num}|${action.agent_id}|${action.action_type}`) || []
  if (turn.length <= 1) return turn[0] || null
  const same = turn.find(d => TARGETS.some(k => args[k] != null && String(d.action_args?.[k]) === String(args[k])))
  return same || turn[0]
}

// What a block is: setup, a round, an interview after the run, or the run's closing record.
export function blockKind (block) {
  const kinds = new Set((block?.leaves || []).map(l => l.kind))
  if (kinds.has('command_manifest')) return 'interview'
  if (kinds.has('recovery_manifest')) return 'closed'
  return blockRound(block) != null ? 'round' : 'setup'
}

// The round a block closes (blocks carry records of one round, plus setup in block 0).
// Interview and closing blocks are not rounds.
export function blockRound (block) {
  const kinds = new Set((block?.leaves || []).map(l => l.kind))
  if (kinds.has('command_manifest') || kinds.has('recovery_manifest')) return null
  const rounds = (block?.leaves || []).map(l => l.round).filter(r => typeof r === 'number' && r >= 0)
  if (!rounds.length) return null
  return Math.max(...rounds)
}

export function useAuditTrail (simulationIdSource) {
  const simulationId = computed(() => unref(simulationIdSource) || null)
  const runs = useRuns(simulationId)
  const auditRunId = computed(() => (simulationId.value ? auditRunIdOf(simulationId.value) : null))
  const current = shallowRef(null)
  watch([simulationId, auditRunId], ([id, runId]) => {
    unsubscribeTrail(current.value)
    current.value = subscribeTrail(id, runId)
  }, { immediate: true })
  onBeforeUnmount(() => { unsubscribeTrail(current.value); current.value = null })

  const data = computed(() => current.value?.decisions.value || null)
  const chain = computed(() => current.value?.chain.value || null)
  const index = computed(() => buildIndex(data.value))
  return {
    data,
    chain,
    index,
    runs,
    auditRunId,
    hasTrail: computed(() => !!data.value),
    refresh: () => current.value?.load(),
    match: action => matchAction(index.value, action),
    agentDecisions: agentId => index.value.byAgent.get(String(agentId)) || [],
    entityDecisions: uuid => index.value.byEntity.get(uuid) || [],
    agentName: agentId => data.value?.agents?.[String(agentId)] || chain.value?.agents?.[String(agentId)] || (agentId != null ? `Agent ${agentId}` : 'System'),
    blockOfRound: round => (chain.value?.blocks || []).find(b => blockRound(b) === round) || null
  }
}

// ---------------------------------------------------------------- focus

// entity: the focused agent's knowledge-graph node ({ agentId, name, summary, type }), when
// the agent was picked in the graph, so the inspector can show its profile.
// tx: a Solana transaction signature the inspector shows on top of the rest; any other
// focus change closes it.
const blank = () => ({ agentId: null, batchId: null, eventId: null, entity: null, tx: null })
const focusState = reactive({}) // simulationId -> { agentId, batchId, eventId, entity, tx }

export function focusOf (simulationId) {
  if (!simulationId) return blank()
  if (!focusState[simulationId]) focusState[simulationId] = blank()
  return focusState[simulationId]
}
export function setFocus (simulationId, patch, { open = true } = {}) {
  if (!simulationId) return
  const focus = focusOf(simulationId)
  Object.assign(focus, { tx: null }, patch)
  if (open) openInspector(simulationId)
}
export function clearFocus (simulationId, keys = ['agentId', 'batchId', 'eventId']) {
  if (!simulationId || !focusState[simulationId]) return
  for (const k of keys) focusState[simulationId][k] = null
  focusState[simulationId].tx = null
  if (keys.includes('agentId')) focusState[simulationId].entity = null
}

// ---------------------------------------------------------------- inspector

export const inspector = reactive({ open: false, simulationId: null, wide: false, tab: 'overview' })

export function openInspector (simulationId, tab = null) {
  if (!simulationId) return
  inspector.simulationId = simulationId
  if (tab) inspector.tab = tab
  inspector.open = true
}
export function closeInspector () { inspector.open = false }

// Compatibility with the earlier "open a view" calls: each maps onto the focus.
export function openAudit (simulationId, view) {
  if (!simulationId || !view) return
  if (view.type === 'record') setFocus(simulationId, { eventId: view.id })
  else if (view.type === 'agent') setFocus(simulationId, { agentId: String(view.id), eventId: null })
  else if (view.type === 'block') setFocus(simulationId, { batchId: view.id, eventId: null })
  else if (view.type === 'chain') {
    const patch = { eventId: null, batchId: view.focus || null }
    if (view.agent != null) patch.agentId = String(view.agent)
    setFocus(simulationId, patch)
  }
  openInspector(simulationId, view.type === 'chain' ? 'chain' : null)
}
export function pushAudit (view) { openAudit(inspector.simulationId, view) }
// Back widens the focus one level: record, then block, then agent.
export function backAudit () {
  const focus = focusOf(inspector.simulationId)
  if (focus.tx) focus.tx = null
  else if (focus.eventId) focus.eventId = null
  else if (focus.batchId) focus.batchId = null
  else if (focus.agentId) focus.agentId = null
}
export const closeAudit = closeInspector

export function stanceLabel (stance) {
  if (typeof stance !== 'number') return ''
  if (stance >= 0.34) return 'for'
  if (stance <= -0.34) return 'against'
  return 'neutral'
}

export const WORLD_NAMES = { twitter: 'Info Plaza', reddit: 'Topic Community' }
export const worldName = p => WORLD_NAMES[p] || p || 'system'
