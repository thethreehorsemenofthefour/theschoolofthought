import { computed, onBeforeUnmount, reactive, ref, shallowRef, unref, watch } from 'vue'
import { peekChain, peekDecisions } from '../api/audit'

// Shared, polled view of one simulation's Solana audit trail. Every screen that
// shows chain data (feed cards, graph nodes, the block strip, the drawer) reads
// the same copy, so a page polls the backend once however many parts use it.

const POLL_MS = 4000
const trails = new Map()

function createTrail (simulationId) {
  const trail = {
    simulationId,
    decisions: ref(null),
    chain: ref(null),
    subscribers: 0,
    timer: null,
    async load () {
      const [decisions, chain] = await Promise.all([peekDecisions(simulationId), peekChain(simulationId)])
      trail.decisions.value = decisions
      trail.chain.value = chain
    }
  }
  return trail
}

function subscribe (simulationId) {
  if (!simulationId) return null
  let trail = trails.get(simulationId)
  if (!trail) {
    trail = createTrail(simulationId)
    trails.set(simulationId, trail)
  }
  trail.subscribers++
  if (!trail.timer) {
    trail.load()
    trail.timer = setInterval(() => { if (!document.hidden) trail.load() }, POLL_MS)
  }
  return trail
}

function unsubscribe (trail) {
  if (!trail) return
  trail.subscribers--
  if (trail.subscribers <= 0) {
    clearInterval(trail.timer)
    trail.timer = null
  }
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

// Find the audit decision behind one feed action (from run-status/detail).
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

export function useAuditTrail (simulationIdSource) {
  const simulationId = computed(() => unref(simulationIdSource) || null)
  const current = shallowRef(null)
  watch(simulationId, id => {
    unsubscribe(current.value)
    current.value = subscribe(id)
  }, { immediate: true })
  onBeforeUnmount(() => { unsubscribe(current.value); current.value = null })

  const data = computed(() => current.value?.decisions.value || null)
  const chain = computed(() => current.value?.chain.value || null)
  const index = computed(() => buildIndex(data.value))
  return {
    data,
    chain,
    index,
    hasTrail: computed(() => !!data.value),
    refresh: () => current.value?.load(),
    match: action => matchAction(index.value, action),
    agentDecisions: agentId => index.value.byAgent.get(String(agentId)) || [],
    entityDecisions: uuid => index.value.byEntity.get(uuid) || []
  }
}

// One slide-over panel for the whole app. Views push what to show: a record, a block
// or an agent; the panel keeps a back stack.
export const auditPanel = reactive({ open: false, simulationId: null, stack: [] })

export function openAudit (simulationId, view) {
  if (!simulationId || !view) return
  auditPanel.simulationId = simulationId
  auditPanel.stack = [view]
  auditPanel.open = true
}
export function pushAudit (view) { auditPanel.stack.push(view) }
export function backAudit () { if (auditPanel.stack.length > 1) auditPanel.stack.pop() }
export function closeAudit () { auditPanel.open = false }

export function stanceLabel (stance) {
  if (typeof stance !== 'number') return ''
  if (stance >= 0.34) return 'for'
  if (stance <= -0.34) return 'against'
  return 'neutral'
}
