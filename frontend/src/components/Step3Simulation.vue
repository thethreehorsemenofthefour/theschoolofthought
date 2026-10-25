<template>
  <div class="simulation-panel">
    <!-- Top Control Bar -->
    <div class="control-bar">
      <div class="status-group">
        <div class="run-status" :class="{ active: runStatus.twitter_running || runStatus.reddit_running, completed: runStatus.twitter_completed && runStatus.reddit_completed }">
          <span class="rs-item"><span class="rs-k">Round</span><span class="rs-v mono">{{ currentRound }}<span class="stat-total">/{{ runStatus.total_rounds || maxRounds || '-' }}</span></span></span>
          <span class="rs-item"><span class="rs-k">Simulated</span><span class="rs-v mono">{{ twitterElapsedTime }}</span></span>
          <span class="rs-item"><span class="rs-k">Actions</span><span class="rs-v mono">{{ (runStatus.twitter_actions_count || 0) + (runStatus.reddit_actions_count || 0) }}</span></span>
        </div>
      </div>

      <div v-if="viewingPast" class="action-controls"><span class="past-label">Earlier run · read-only</span></div>
      <div v-else class="action-controls">
        <button v-if="phase === 1" class="action-btn ghost" :disabled="isStopping" title="Stop the run; recorded decisions stay on chain" @click="handleStopSimulation">
          <template v-if="isStopping">Stopping...</template><template v-else><PhStop :size="14" weight="fill" /> Stop</template>
        </button>
        <button v-else class="action-btn ghost" :disabled="isStarting" title="Run the simulation again from round 0" @click="confirmRestart">
          <PhArrowsClockwise :size="14" /> Restart
        </button>
        <button
          class="action-btn primary"
          :disabled="phase !== 2 || isGeneratingReport"
          @click="handleNextStep"
        >
          <span v-if="isGeneratingReport" class="loading-spinner-small"></span>
          {{ isGeneratingReport ? $t('step3.generatingReportBtn') : $t('step3.startGenerateReportBtn') }}
          <PhArrowRight v-if="!isGeneratingReport" :size="14" />
        </button>
      </div>
    </div>

    <!-- Main Content: Dual Timeline -->
    <div class="main-content-area" ref="scrollContainer" @scroll="onFeedScroll">
      <!-- Timeline Header -->
      <div class="timeline-header" v-if="allActions.length > 0">
        <div class="timeline-stats">
          <span class="total-count">{{ allActions.length }} events</span>
        </div>
      </div>

      <!-- What the feed is filtered to (shared focus: graph, run bar, inspector) -->
      <div v-if="focus.agentId || focusRound != null" class="focus-filter">
        <span>Showing
          <b v-if="focus.agentId">{{ trail.agentName(focus.agentId) }}</b><template v-if="focus.agentId && focusRound != null"> in </template><b v-if="focusRound != null">round {{ focusRound }}</b>
          · {{ visibleActions.length }} of {{ allActions.length }} events</span>
        <button type="button" @click="clearFocus(simulationId)">Show everything</button>
      </div>
      <p v-if="pastNotice" class="past-notice">{{ pastNotice }}</p>

      <!-- Timeline Feed -->
      <div class="timeline-feed chat">

        <TransitionGroup name="timeline-item">
          <div 
            v-for="action in chatActions" 
            :key="action._uniqueId || action.id || `${action.timestamp}-${action.agent_id}`" 
            class="timeline-item"
            :class="[action._side, { cont: action._cont }]"
          >

            <div
              class="timeline-card"
              :class="{ traced: !!traces.get(action._uniqueId), selected: !!focus.eventId && traces.get(action._uniqueId)?.event_id === focus.eventId }"
              :data-event="traces.get(action._uniqueId)?.event_id"
              :role="traces.get(action._uniqueId) ? 'button' : undefined"
              :tabindex="traces.get(action._uniqueId) ? 0 : undefined"
              :title="traces.get(action._uniqueId) ? 'Open this decision\'s Solana record' : undefined"
              @click="openTrace(action)"
              @keydown.enter="openTrace(action)"
            >
              <div class="card-header">
                <button class="agent-info" type="button" title="This agent's decisions on chain" @click.stop="openAgentTrail(action)">
                  <div class="avatar-placeholder">{{ initials(action.agent_name) }}</div>
                  <span class="agent-name">{{ action.agent_name }}</span>
                </button>
                
                <div class="header-meta">
                  <div class="action-badge" :class="getActionTypeClass(action.action_type)">
                    {{ getActionTypeLabel(action.action_type) }}
                  </div>
                </div>
              </div>
              
              <div class="card-body">
                <!-- CREATE_POST: new post -->
                <div v-if="action.action_type === 'CREATE_POST' && action.action_args?.content" class="content-text main-text">
                  {{ action.action_args.content }}
                </div>

                <!-- QUOTE_POST: quote a post -->
                <template v-if="action.action_type === 'QUOTE_POST'">
                  <div v-if="action.action_args?.quote_content" class="content-text">
                    {{ action.action_args.quote_content }}
                  </div>
                  <div v-if="action.action_args?.original_content" class="quoted-block">
                    <div class="quote-header">
                      <svg class="icon-small" viewBox="0 0 24 24" width="12" height="12" fill="none" stroke="currentColor" stroke-width="2"><path d="M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71"></path><path d="M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71"></path></svg>
                      <span class="quote-label">@{{ action.action_args.original_author_name || 'User' }}</span>
                    </div>
                    <div class="quote-text">
                      {{ truncateContent(action.action_args.original_content, 150) }}
                    </div>
                  </div>
                </template>

                <!-- REPOST: repost a post -->
                <template v-if="action.action_type === 'REPOST'">
                  <div class="repost-info">
                    <svg class="icon-small" viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2"><polyline points="17 1 21 5 17 9"></polyline><path d="M3 11V9a4 4 0 0 1 4-4h14"></path><polyline points="7 23 3 19 7 15"></polyline><path d="M21 13v2a4 4 0 0 1-4 4H3"></path></svg>
                    <span class="repost-label">Reposted from @{{ action.action_args?.original_author_name || 'User' }}</span>
                  </div>
                  <div v-if="action.action_args?.original_content" class="repost-content">
                    {{ truncateContent(action.action_args.original_content, 200) }}
                  </div>
                </template>

                <!-- LIKE_POST: like a post -->
                <template v-if="action.action_type === 'LIKE_POST'">
                  <div class="like-info">
                    <svg class="icon-small filled" viewBox="0 0 24 24" width="14" height="14" fill="currentColor"><path d="M20.84 4.61a5.5 5.5 0 0 0-7.78 0L12 5.67l-1.06-1.06a5.5 5.5 0 0 0-7.78 7.78l1.06 1.06L12 21.23l7.78-7.78 1.06-1.06a5.5 5.5 0 0 0 0-7.78z"></path></svg>
                    <span class="like-label">Liked @{{ action.action_args?.post_author_name || 'User' }}'s post</span>
                  </div>
                  <div v-if="action.action_args?.post_content" class="liked-content">
                    "{{ truncateContent(action.action_args.post_content, 120) }}"
                  </div>
                </template>

                <!-- CREATE_COMMENT: post a comment -->
                <template v-if="action.action_type === 'CREATE_COMMENT'">
                  <div v-if="action.action_args?.content" class="content-text">
                    {{ action.action_args.content }}
                  </div>
                  <div v-if="action.action_args?.post_id" class="comment-context">
                    <svg class="icon-small" viewBox="0 0 24 24" width="12" height="12" fill="none" stroke="currentColor" stroke-width="2"><path d="M21 11.5a8.38 8.38 0 0 1-.9 3.8 8.5 8.5 0 0 1-7.6 4.7 8.38 8.38 0 0 1-3.8-.9L3 21l1.9-5.7a8.38 8.38 0 0 1-.9-3.8 8.5 8.5 0 0 1 4.7-7.6 8.38 8.38 0 0 1 3.8-.9h.5a8.48 8.48 0 0 1 8 8v.5z"></path></svg>
                    <span>Reply to post #{{ action.action_args.post_id }}</span>
                  </div>
                </template>

                <!-- SEARCH_POSTS: search posts -->
                <template v-if="action.action_type === 'SEARCH_POSTS'">
                  <div class="search-info">
                    <svg class="icon-small" viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2"><circle cx="11" cy="11" r="8"></circle><line x1="21" y1="21" x2="16.65" y2="16.65"></line></svg>
                    <span class="search-label">Search Query:</span>
                    <span class="search-query">"{{ action.action_args?.query || '' }}"</span>
                  </div>
                </template>

                <!-- FOLLOW: follow a user -->
                <template v-if="action.action_type === 'FOLLOW'">
                  <div class="follow-info">
                    <svg class="icon-small" viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2"><path d="M16 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"></path><circle cx="8.5" cy="7" r="4"></circle><line x1="20" y1="8" x2="20" y2="14"></line><line x1="23" y1="11" x2="17" y2="11"></line></svg>
                    <span class="follow-label">Followed @{{ action.action_args?.target_user || action.action_args?.user_id || 'User' }}</span>
                  </div>
                </template>

                <!-- UPVOTE / DOWNVOTE -->
                <template v-if="action.action_type === 'UPVOTE_POST' || action.action_type === 'DOWNVOTE_POST'">
                  <div class="vote-info">
                    <svg v-if="action.action_type === 'UPVOTE_POST'" class="icon-small" viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2"><polyline points="18 15 12 9 6 15"></polyline></svg>
                    <svg v-else class="icon-small" viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2"><polyline points="6 9 12 15 18 9"></polyline></svg>
                    <span class="vote-label">{{ action.action_type === 'UPVOTE_POST' ? 'Upvoted' : 'Downvoted' }} Post</span>
                  </div>
                  <div v-if="action.action_args?.post_content" class="voted-content">
                    "{{ truncateContent(action.action_args.post_content, 120) }}"
                  </div>
                </template>

                <!-- DO_NOTHING: no action (idle) -->
                <template v-if="action.action_type === 'DO_NOTHING'">
                  <div class="idle-info">
                    <svg class="icon-small" viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"></circle><line x1="12" y1="8" x2="12" y2="12"></line><line x1="12" y1="16" x2="12.01" y2="16"></line></svg>
                    <span class="idle-label">Action Skipped</span>
                  </div>
                </template>

                <!-- Generic fallback: unknown type, or content not handled above -->
                <div v-if="!['CREATE_POST', 'QUOTE_POST', 'REPOST', 'LIKE_POST', 'CREATE_COMMENT', 'SEARCH_POSTS', 'FOLLOW', 'UPVOTE_POST', 'DOWNVOTE_POST', 'DO_NOTHING'].includes(action.action_type) && action.action_args?.content" class="content-text">
                  {{ action.action_args.content }}
                </div>
              </div>

              <div v-if="traces.get(action._uniqueId)?.summary_source === 'model'" class="why-line">
                <span class="why-k">why</span>{{ traces.get(action._uniqueId).decision_summary }}
              </div>

              <div class="card-footer">
                <span class="time-tag"><span>R{{ action.round_num }}</span><span>{{ formatActionTime(action.timestamp) }}</span></span>
                <span v-if="traces.get(action._uniqueId)" class="chain-tags">
                  <StanceMeter v-if="traces.get(action._uniqueId).annotation" compact :value="traces.get(action._uniqueId).annotation.stance" />
                  <span class="chain-chip" :class="traces.get(action._uniqueId).block?.state || 'pending'">
                    <i class="chip-dot"></i>{{ traces.get(action._uniqueId).block ? `block #${pad(traces.get(action._uniqueId).block.index)}` : 'sealing…' }}
                  </span>
                </span>
                <span v-else-if="trail.hasTrail.value && action.action_type !== 'DO_NOTHING'" class="chain-chip none"
                      :title="action.round_num < latestTrailRound ? 'No audit record matched this action' : 'Waiting for the audit record'">
                  {{ action.round_num < latestTrailRound ? 'not on chain' : 'recording…' }}
                </span>
              </div>
            </div>
          </div>
        </TransitionGroup>

        <div v-if="allActions.length === 0" class="waiting-state">
          <div class="pulse-ring"></div>
          <span>Waiting for agent actions...</span>
        </div>
      </div>
    </div>

  </div>
</template>

<script setup>
import { ref, computed, watch, onMounted, onUnmounted, nextTick } from 'vue'
import { useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import {
  startSimulation,
  stopSimulation,
  getRunStatus,
  getRunStatusDetail
} from '../api/simulation'
import { generateReport } from '../api/report'
import { blockRound, clearFocus, focusOf, setFocus, useAuditTrail } from '../composables/auditTrail'
import { peekRunActions } from '../api/audit'
import StanceMeter from './chain/StanceMeter.vue'
import { PhArrowRight, PhArrowsClockwise, PhStop } from '@phosphor-icons/vue'

const { t } = useI18n()

const props = defineProps({
  simulationId: String,
  maxRounds: Number, // Max rounds passed in from Step 2
  minutesPerRound: {
    type: Number,
    default: 30 // Default: 30 minutes per round
  },
  projectData: Object,
  graphData: Object,
  systemLogs: Array
})

const emit = defineEmits(['go-back', 'next-step', 'add-log', 'update-status'])

const router = useRouter()

// State
const isGeneratingReport = ref(false)
const phase = ref(0) // 0: not started, 1: running, 2: completed
const isStarting = ref(false)
const isStopping = ref(false)
const startError = ref(null)
const runStatus = ref({})
const currentRound = computed(() => Math.max(runStatus.value.twitter_current_round || 0, runStatus.value.reddit_current_round || 0))
const allActions = ref([]) // All actions (accumulated incrementally)
const actionIds = ref(new Set()) // Action IDs seen, for de-duplication
const scrollContainer = ref(null)

// Solana audit trail for this simulation: each feed action maps to its decision record
const trail = useAuditTrail(computed(() => props.simulationId))
const traces = computed(() => {
  const map = new Map()
  if (!trail.hasTrail.value) return map
  for (const action of allActions.value) {
    const decision = action._eventId ? trail.index.value.byId.get(action._eventId) : trail.match(action)
    if (decision) map.set(action._uniqueId, decision)
  }
  return map
})
// Feed and audit polls are not in step; an unmatched action from the newest round is
// most likely just not loaded yet, so it reads "recording…" rather than "not on chain".
const latestTrailRound = computed(() => {
  const rounds = (trail.data.value?.decisions || []).map(d => d.round).filter(r => typeof r === 'number')
  return rounds.length ? Math.max(...rounds) : -1
})
const pad = n => String(n).padStart(3, '0')
// Shared focus: clicking a card focuses its record, an agent name focuses that agent;
// focusing an agent or a block anywhere filters this feed.
const focus = computed(() => focusOf(props.simulationId))
const focusRound = computed(() => {
  const block = (trail.chain.value?.blocks || []).find(b => b.batch_id === focus.value.batchId)
  return block ? blockRound(block) : null
})
const visibleActions = computed(() => allActions.value.filter(a =>
  (!focus.value.agentId || String(a.agent_id) === focus.value.agentId) &&
  (focusRound.value == null || a.round_num === focusRound.value)))
// Chat order: oldest first; the side flips whenever the speaker changes
const chatActions = computed(() => {
  const list = [...visibleActions.value].sort((a, b) => String(a.timestamp).localeCompare(String(b.timestamp)))
  let side = 'left'
  let prev = null
  return list.map(a => {
    const same = prev !== null && a.agent_id === prev
    if (prev !== null && !same) side = side === 'left' ? 'right' : 'left'
    prev = a.agent_id
    return { ...a, _side: side, _cont: same }
  })
})
const initials = name => {
  const words = String(name || 'A').split(/\s+/).filter(w => /^[A-Za-z0-9]/.test(w))
  return (words.length > 1 ? words[0][0] + words[1][0] : (words[0] || 'A').slice(0, 2)).toUpperCase()
}
// Follow new messages while the reader is at the bottom of the chat
const stickToBottom = ref(true)
const onFeedScroll = () => {
  const el = scrollContainer.value
  if (el) stickToBottom.value = el.scrollHeight - el.scrollTop - el.clientHeight < 140
}
const pinToBottom = () => {
  if (stickToBottom.value && !focus.value.eventId && scrollContainer.value) {
    scrollContainer.value.scrollTop = scrollContainer.value.scrollHeight
  }
}
watch(() => chatActions.value.length, async () => { await nextTick(); pinToBottom() })
// Messages grow after they appear (the "why" line and block tag load later): stay pinned while they do
let feedObserver = null
onMounted(() => {
  const feed = scrollContainer.value?.querySelector('.timeline-feed')
  if (feed && typeof ResizeObserver !== 'undefined') {
    feedObserver = new ResizeObserver(pinToBottom)
    feedObserver.observe(feed)
  }
})
onUnmounted(() => feedObserver?.disconnect())
const openTrace = action => {
  const decision = traces.value.get(action._uniqueId)
  if (decision) setFocus(props.simulationId, { eventId: decision.event_id })
}
const openAgentTrail = action => {
  if (action.agent_id != null) setFocus(props.simulationId, { agentId: String(action.agent_id), eventId: null })
}
watch(() => focus.value.eventId, async id => {
  if (!id) return
  await nextTick()
  scrollContainer.value?.querySelector(`[data-event="${id}"]`)?.scrollIntoView({ block: 'center', behavior: 'smooth' })
})

// ---- earlier runs: archived feed, or a feed rebuilt from the run's on-chain decisions ----
const viewingPast = computed(() => !trail.runs.isCurrent.value)
const pastNotice = ref('')
const feedFromDecisions = decisions => decisions.map(d => ({
  _uniqueId: `d-${d.event_id}`, _eventId: d.event_id, round_num: d.round, timestamp: d.timestamp, platform: d.platform,
  agent_id: d.agent_id, agent_name: trail.agentName(d.agent_id), action_type: d.action,
  action_args: { ...(d.action_args || {}), content: d.content ?? d.action_args?.content }
})).sort((a, b) => String(b.timestamp).localeCompare(String(a.timestamp)))
async function showRun (run) {
  if (!run) return
  if (run.kind === 'current') {
    pastNotice.value = ''
    resetAllState()
    try {
      const res = await getRunStatus(props.simulationId)
      if (res.success && res.data) attachToRun(res.data)
    } catch (err) { /* the live view resumes on the next poll */ }
    return
  }
  stopPolling()
  phase.value = 2
  allActions.value = []
  actionIds.value = new Set()
  if (run.has_feed) {
    const data = await peekRunActions(props.simulationId, run.id)
    allActions.value = (data?.all_actions || []).map(a => ({ ...a, _uniqueId: a.id || `${a.timestamp}-${a.platform}-${a.agent_id}-${a.action_type}` }))
    pastNotice.value = ''
  } else {
    pastNotice.value = 'This run happened before runs were archived, so its feed was not kept. What you see is rebuilt from its decisions on the Solana audit chain.'
  }
}
watch(() => trail.runs.selected.value?.id, (id, before) => {
  if (id && before !== undefined && id !== before) showRun(trail.runs.selected.value)
})
// Audit-only runs: rebuild the feed once that run's decisions have loaded
watch(() => [viewingPast.value, trail.data.value], ([past, data]) => {
  const run = trail.runs.selected.value
  if (past && run && !run.has_feed && data) allActions.value = feedFromDecisions(data.decisions || [])
})

// Computed
// Actions in chronological order (newest last, i.e. at the bottom)
const chronologicalActions = computed(() => {
  return allActions.value
})

// Per-platform action counts
const twitterActionsCount = computed(() => {
  return allActions.value.filter(a => a.platform === 'twitter').length
})

const redditActionsCount = computed(() => {
  return allActions.value.filter(a => a.platform === 'reddit').length
})

// Format simulated elapsed time (rounds x minutes per round)
const formatElapsedTime = (currentRound) => {
  if (!currentRound || currentRound <= 0) return '0h 0m'
  const totalMinutes = currentRound * props.minutesPerRound
  const hours = Math.floor(totalMinutes / 60)
  const minutes = totalMinutes % 60
  return `${hours}h ${minutes}m`
}

// Simulated elapsed time on Twitter
const twitterElapsedTime = computed(() => {
  return formatElapsedTime(runStatus.value.twitter_current_round || 0)
})

// Simulated elapsed time on Reddit
const redditElapsedTime = computed(() => {
  return formatElapsedTime(runStatus.value.reddit_current_round || 0)
})

// Methods
const addLog = (msg) => {
  emit('add-log', msg)
}

// Reset all state (used when restarting the simulation)
const resetAllState = () => {
  phase.value = 0
  runStatus.value = {}
  allActions.value = []
  actionIds.value = new Set()
  prevTwitterRound.value = 0
  prevRedditRound.value = 0
  startError.value = null
  isStarting.value = false
  isStopping.value = false
  stopPolling()  // Stop any existing polling
}

// Start simulation
const doStartSimulation = async () => {
  if (!props.simulationId) {
    addLog(t('log.errorMissingSimId'))
    return
  }

  // A restart keeps the previous run's round count when the URL doesn't set one
  const previousRounds = runStatus.value?.total_rounds || null

  // Reset all state first so the previous run doesn't interfere
  resetAllState()
  
  isStarting.value = true
  startError.value = null
  addLog(t('log.startingDualSim'))
  emit('update-status', 'processing')
  
  try {
    const params = {
      simulation_id: props.simulationId,
      platform: 'parallel',
      force: true,  // Force a fresh restart
      enable_graph_memory_update: true  // Enable dynamic graph memory updates
    }
    
    const rounds = props.maxRounds || previousRounds
    if (rounds) {
      params.max_rounds = rounds
      addLog(t('log.setMaxRounds', { rounds }))
    }
    
    addLog(t('log.graphMemoryUpdateEnabled'))
    
    const res = await startSimulation(params)
    
    if (res.success && res.data) {
      if (res.data.force_restarted) {
        addLog(t('log.oldSimCleared'))
      }
      addLog(t('log.engineStarted'))
      addLog(`  PID: ${res.data.process_pid || '-'}`)
      
      phase.value = 1
      runStatus.value = res.data
      
      startStatusPolling()
      startDetailPolling()
    } else {
      startError.value = res.error || 'Failed to start'
      addLog(t('log.startFailed', { error: res.error || t('common.unknownError') }))
      emit('update-status', 'error')
    }
  } catch (err) {
    startError.value = err.message
    addLog(t('log.startException', { error: err.message }))
    emit('update-status', 'error')
  } finally {
    isStarting.value = false
  }
}

// Stop simulation
const handleStopSimulation = async () => {
  if (!props.simulationId) return
  
  isStopping.value = true
  addLog(t('log.stoppingSim'))
  
  try {
    const res = await stopSimulation({ simulation_id: props.simulationId })
    
    if (res.success) {
      addLog(t('log.simStoppedSuccess'))
      phase.value = 2
      stopPolling()
      emit('update-status', 'completed')
    } else {
      addLog(t('log.stopFailed', { error: res.error || t('common.unknownError') }))
    }
  } catch (err) {
    addLog(t('log.stopException', { error: err.message }))
  } finally {
    isStopping.value = false
  }
}

// Status polling
let statusTimer = null
let detailTimer = null

const startStatusPolling = () => {
  statusTimer = setInterval(fetchRunStatus, 2000)
}

const startDetailPolling = () => {
  detailTimer = setInterval(fetchRunStatusDetail, 3000)
}

const stopPolling = () => {
  if (statusTimer) {
    clearInterval(statusTimer)
    statusTimer = null
  }
  if (detailTimer) {
    clearInterval(detailTimer)
    detailTimer = null
  }
}

// Track each platform's previous round to detect changes and log them
const prevTwitterRound = ref(0)
const prevRedditRound = ref(0)

const fetchRunStatus = async () => {
  if (!props.simulationId) return
  
  try {
    const res = await getRunStatus(props.simulationId)
    
    if (res.success && res.data) {
      const data = res.data
      
      runStatus.value = data
      
      // Log round changes for each platform
      if (data.twitter_current_round > prevTwitterRound.value) {
        addLog(`[Plaza] R${data.twitter_current_round}/${data.total_rounds} | T:${data.twitter_simulated_hours || 0}h | A:${data.twitter_actions_count}`)
        prevTwitterRound.value = data.twitter_current_round
      }
      
      if (data.reddit_current_round > prevRedditRound.value) {
        addLog(`[Community] R${data.reddit_current_round}/${data.total_rounds} | T:${data.reddit_simulated_hours || 0}h | A:${data.reddit_actions_count}`)
        prevRedditRound.value = data.reddit_current_round
      }
      
      // Finished: the runner says so, or every world has run its last round
      const isCompleted = data.runner_status === 'completed' || data.runner_status === 'stopped'
      const isFailed = data.runner_status === 'failed'
      const roundsDone = checkPlatformsCompleted(data)

      if (isFailed) {
        addLog(t('log.simFailed') + (data.error ? `: ${data.error}` : ''))
        phase.value = 2
        stopPolling()
        emit('update-status', 'error')
      } else if (isCompleted) {
        if (phase.value !== 2) addLog(t('log.simCompleted'))
        phase.value = 2
        stopPolling()
        emit('update-status', 'completed')
      } else if (roundsDone && phase.value !== 2) {
        // The report can start now; the process stays up for memory writes and interviews
        addLog(t('log.simCompleted'))
        phase.value = 2
        emit('update-status', 'completed')
      }
    }
  } catch (err) {
    console.warn('Failed to fetch run status:', err)
  }
}

// Check whether all enabled platforms have completed
const checkPlatformsCompleted = (data) => {
  // No platform data: return false
  if (!data) return false
  
  // Each platform's completion state
  const twitterCompleted = data.twitter_completed === true
  const redditCompleted = data.reddit_completed === true
  
  // Check whether every enabled platform has completed
  // A platform counts as enabled if actions_count > 0, or it is running / has completed
  const twitterEnabled = (data.twitter_actions_count > 0) || data.twitter_running || twitterCompleted
  const redditEnabled = (data.reddit_actions_count > 0) || data.reddit_running || redditCompleted
  
  // No platform enabled: return false
  if (!twitterEnabled && !redditEnabled) return false
  
  // All enabled platforms must be completed
  if (twitterEnabled && !twitterCompleted) return false
  if (redditEnabled && !redditCompleted) return false
  
  return true
}

const fetchRunStatusDetail = async () => {
  if (!props.simulationId) return
  
  try {
    const res = await getRunStatusDetail(props.simulationId)
    
    if (res.success && res.data) {
      // Use all_actions for the full action list
      const serverActions = res.data.all_actions || []
      
      // Incrementally add new actions (de-duplicated)
      let newActionsAdded = 0
      serverActions.forEach(action => {
        // Build a unique ID
        const actionId = action.id || `${action.timestamp}-${action.platform}-${action.agent_id}-${action.action_type}`
        
        if (!actionIds.value.has(actionId)) {
          actionIds.value.add(actionId)
          allActions.value.push({
            ...action,
            _uniqueId: actionId
          })
          newActionsAdded++
        }
      })
      
      // No auto-scroll, so users can browse the timeline freely;
      // new actions are appended at the bottom
    }
  } catch (err) {
    console.warn('Failed to fetch detailed status:', err)
  }
}

// Helpers
const getActionTypeLabel = (type) => {
  const labels = {
    'CREATE_POST': 'POST',
    'REPOST': 'REPOST',
    'LIKE_POST': 'LIKE',
    'CREATE_COMMENT': 'COMMENT',
    'LIKE_COMMENT': 'LIKE',
    'DO_NOTHING': 'IDLE',
    'FOLLOW': 'FOLLOW',
    'SEARCH_POSTS': 'SEARCH',
    'QUOTE_POST': 'QUOTE',
    'UPVOTE_POST': 'UPVOTE',
    'DOWNVOTE_POST': 'DOWNVOTE'
  }
  return labels[type] || type || 'UNKNOWN'
}

const getActionTypeClass = (type) => {
  const classes = {
    'CREATE_POST': 'badge-post',
    'REPOST': 'badge-action',
    'LIKE_POST': 'badge-action',
    'CREATE_COMMENT': 'badge-comment',
    'LIKE_COMMENT': 'badge-action',
    'QUOTE_POST': 'badge-post',
    'FOLLOW': 'badge-meta',
    'SEARCH_POSTS': 'badge-meta',
    'UPVOTE_POST': 'badge-action',
    'DOWNVOTE_POST': 'badge-action',
    'DO_NOTHING': 'badge-idle'
  }
  return classes[type] || 'badge-default'
}

const truncateContent = (content, maxLength = 100) => {
  if (!content) return ''
  if (content.length > maxLength) return content.substring(0, maxLength) + '...'
  return content
}

const formatActionTime = (timestamp) => {
  if (!timestamp) return ''
  try {
    return new Date(timestamp).toLocaleTimeString('en-US', { hour12: false, hour: '2-digit', minute: '2-digit', second: '2-digit' })
  } catch {
    return ''
  }
}

const handleNextStep = async () => {
  if (!props.simulationId) {
    addLog(t('log.errorMissingSimId'))
    return
  }

  if (isGeneratingReport.value) {
    addLog(t('log.reportRequestSent'))
    return
  }
  
  isGeneratingReport.value = true
  addLog(t('log.startingReportGen'))
  
  try {
    const res = await generateReport({
      simulation_id: props.simulationId,
      force_regenerate: true
    })
    
    if (res.success && res.data) {
      const reportId = res.data.report_id
      addLog(t('log.reportGenTaskStarted', { reportId }))
      
      // Navigate to the report page
      router.push({ name: 'Report', params: { reportId } })
    } else {
      addLog(t('log.reportGenFailed', { error: res.error || t('common.unknownError') }))
      isGeneratingReport.value = false
    }
  } catch (err) {
    addLog(t('log.reportGenException', { error: err.message }))
    isGeneratingReport.value = false
  }
}


// Show an existing run instead of wiping it: opening or refreshing this page used to
// force-restart the simulation. Step 2 asks for a fresh run with ?restart=1.
const attachToRun = (status) => {
  runStatus.value = status
  const state = status.runner_status
  addLog(`Showing the existing run (${state}). Use Restart to run it again.`)
  fetchRunStatusDetail()
  if (['running', 'paused', 'stopping', 'starting'].includes(state)) {
    phase.value = 1
    emit('update-status', 'processing')
    startStatusPolling()
    startDetailPolling()
  } else {
    phase.value = 2
    emit('update-status', state === 'failed' ? 'error' : 'completed')
  }
}

const confirmRestart = () => {
  const ok = window.confirm('Run this simulation again from round 0? The current feed is cleared. Its audit records stay on Solana and remain viewable.')
  if (ok) doStartSimulation()
}

onMounted(async () => {
  addLog(t('log.step3Init'))
  if (!props.simulationId) return
  const query = { ...router.currentRoute.value.query }
  if (query.restart === '1') {
    delete query.restart
    router.replace({ query })
    doStartSimulation()
    return
  }
  let status = null
  try {
    const res = await getRunStatus(props.simulationId)
    status = res.success ? res.data : null
  } catch (err) {
    status = null
  }
  if (!status || !status.runner_status || status.runner_status === 'idle') {
    doStartSimulation()
  } else {
    attachToRun(status)
  }
})

onUnmounted(() => {
  stopPolling()
})
</script>

<style scoped>
.simulation-panel {
  height: 100%;
  display: flex;
  flex-direction: column;
  background: #FFFFFF;
  font-family: 'Space Grotesk', 'Noto Sans SC', system-ui, sans-serif;
  overflow: hidden;
}

/* --- Control Bar --- */
.control-bar {
  background: #FFF;
  padding: 12px 24px;
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  justify-content: space-between;
  align-items: center;
  border-bottom: 1px solid #EAEAEA;
  z-index: 10;
  min-height: 64px;
}

.status-group {
  display: flex;
  gap: 12px;
}

/* Platform Status Cards */
.platform-status {
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding: 6px 12px;
  border-radius: 4px;
  background: #FAFAFA;
  border: 1px solid #EAEAEA;
  opacity: 0.7;
  transition: all 0.3s;
  min-width: 140px;
  position: relative;
  cursor: pointer;
}

.platform-status.active {
  opacity: 1;
  border-color: #333;
  background: #FFF;
}

.platform-status.completed {
  opacity: 1;
  border-color: #1A936F;
  background: #F2FAF6;
}

/* Actions Tooltip */
.actions-tooltip {
  position: absolute;
  top: 100%;
  left: 50%;
  transform: translateX(-50%);
  margin-top: 8px;
  padding: 10px 14px;
  background: #000;
  color: #FFF;
  border-radius: 4px;
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.15);
  opacity: 0;
  visibility: hidden;
  transition: all 0.2s ease;
  z-index: 100;
  min-width: 180px;
  pointer-events: none;
}

.actions-tooltip::before {
  content: '';
  position: absolute;
  top: -6px;
  left: 50%;
  transform: translateX(-50%);
  border-left: 6px solid transparent;
  border-right: 6px solid transparent;
  border-bottom: 6px solid #000;
}

.platform-status:hover .actions-tooltip {
  opacity: 1;
  visibility: visible;
}

.tooltip-title {
  font-size: 10px;
  font-weight: 600;
  color: #999;
  text-transform: uppercase;
  letter-spacing: 0.08em;
  margin-bottom: 8px;
}

.tooltip-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.tooltip-action {
  font-size: 10px;
  font-weight: 600;
  padding: 3px 8px;
  background: rgba(255, 255, 255, 0.15);
  border-radius: 2px;
  color: #FFF;
  letter-spacing: 0.03em;
}

.platform-header {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 2px;
}

.platform-name {
  font-size: 11px;
  font-weight: 700;
  color: #000;
  text-transform: uppercase;
  letter-spacing: 0.05em;
}

.platform-status.twitter .platform-icon { color: #000; }
.platform-status.reddit .platform-icon { color: #000; }

.platform-stats {
  display: flex;
  gap: 10px;
}

.stat {
  display: flex;
  align-items: baseline;
  gap: 3px;
}

.stat-label {
  font-size: 8px;
  color: #999;
  font-weight: 600;
  text-transform: uppercase;
  letter-spacing: 0.05em;
}

.stat-value {
  font-size: 11px;
  font-weight: 600;
  color: #333;
}

.stat-total, .stat-unit {
  font-size: 9px;
  color: #999;
  font-weight: 400;
}

.status-badge {
  margin-left: auto;
  color: #1A936F;
  display: flex;
  align-items: center;
}

/* Action Button */
.action-btn {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding: 10px 20px;
  font-size: 13px;
  font-weight: 600;
  border: none;
  border-radius: 4px;
  cursor: pointer;
  transition: all 0.2s ease;
  text-transform: uppercase;
  letter-spacing: 0.05em;
}

.action-btn.primary {
  background: #000;
  color: #FFF;
}

.action-btn.primary:hover:not(:disabled) {
  background: #333;
}

.action-btn:disabled {
  opacity: 0.3;
  cursor: not-allowed;
}

/* --- Main Content Area --- */
.main-content-area {
  flex: 1;
  overflow-y: auto;
  position: relative;
  background: #FFF;
}

/* Timeline Header */
.timeline-header {
  position: sticky;
  top: 0;
  background: rgba(255, 255, 255, 0.9);
  backdrop-filter: blur(8px);
  padding: 12px 24px;
  border-bottom: 1px solid #EAEAEA;
  z-index: 5;
  display: flex;
  justify-content: center;
}

.timeline-stats {
  display: flex;
  align-items: center;
  gap: 16px;
  font-size: 11px;
  color: #666;
  background: #F5F5F5;
  padding: 4px 12px;
  border-radius: 20px;
}

.total-count {
  font-weight: 600;
  color: #333;
}

.platform-breakdown {
  display: flex;
  align-items: center;
  gap: 8px;
}

.breakdown-item {
  display: flex;
  align-items: center;
  gap: 4px;
}

.breakdown-divider { color: #DDD; }
.breakdown-item.twitter { color: #000; }
.breakdown-item.reddit { color: #000; }

/* --- Timeline Feed --- */
.timeline-feed {
  padding: 24px 0;
  position: relative;
  min-height: 100%;
  max-width: 900px;
  margin: 0 auto;
}

.timeline-axis {
  position: absolute;
  left: 50%;
  top: 0;
  bottom: 0;
  width: 1px;
  background: #EAEAEA; /* Cleaner line */
  transform: translateX(-50%);
}

.timeline-item {
  display: flex;
  justify-content: center;
  margin-bottom: 32px;
  position: relative;
  width: 100%;
}

.timeline-marker {
  position: absolute;
  left: 50%;
  top: 24px;
  width: 10px;
  height: 10px;
  background: #FFF;
  border: 1px solid #CCC;
  border-radius: 50%;
  transform: translateX(-50%);
  z-index: 2;
  display: flex;
  align-items: center;
  justify-content: center;
}

.marker-dot {
  width: 4px;
  height: 4px;
  background: #CCC;
  border-radius: 50%;
}

.timeline-item.twitter .marker-dot { background: #000; }
.timeline-item.reddit .marker-dot { background: #000; }
.timeline-item.twitter .timeline-marker { border-color: #000; }
.timeline-item.reddit .timeline-marker { border-color: #000; }

/* Card Layout */
.timeline-card {
  width: calc(100% - 48px);
  background: #FFF;
  border-radius: 2px;
  padding: 16px 20px;
  border: 1px solid #EAEAEA;
  box-shadow: 0 2px 10px rgba(0,0,0,0.02);
  position: relative;
  transition: all 0.2s;
}

.timeline-card:hover {
  box-shadow: 0 4px 12px rgba(0,0,0,0.05);
  border-color: #DDD;
}

/* Left side (Twitter) */
.timeline-item.twitter {
  justify-content: flex-start;
  padding-right: 50%;
}
.timeline-item.twitter .timeline-card {
  margin-left: auto;
  margin-right: 32px; /* Gap from axis */
}

/* Right side (Reddit) */
.timeline-item.reddit {
  justify-content: flex-end;
  padding-left: 50%;
}
.timeline-item.reddit .timeline-card {
  margin-right: auto;
  margin-left: 32px; /* Gap from axis */
}

/* Card Content Styles */
.card-header {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  margin-bottom: 12px;
  padding-bottom: 12px;
  border-bottom: 1px solid #F5F5F5;
}

.agent-info {
  display: flex;
  align-items: center;
  gap: 10px;
}

.avatar-placeholder {
  width: 24px;
  height: 24px;
  background: #000;
  color: #FFF;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 12px;
  font-weight: 700;
  text-transform: uppercase;
}

.agent-name {
  font-size: 13px;
  font-weight: 600;
  color: #000;
}

.header-meta {
  display: flex;
  align-items: center;
  gap: 8px;
}

.platform-indicator {
  color: #999;
  display: flex;
  align-items: center;
}

.action-badge {
  font-size: 9px;
  padding: 2px 6px;
  border-radius: 2px;
  font-weight: 600;
  text-transform: uppercase;
  letter-spacing: 0.05em;
  border: 1px solid transparent;
}

/* Monochromatic Badges */
.badge-post { background: #F0F0F0; color: #333; border-color: #E0E0E0; }
.badge-comment { background: #F0F0F0; color: #666; border-color: #E0E0E0; }
.badge-action { background: #FFF; color: #666; border: 1px solid #E0E0E0; }
.badge-meta { background: #FAFAFA; color: #999; border: 1px dashed #DDD; }
.badge-idle { opacity: 0.5; }

.content-text {
  font-size: 13px;
  line-height: 1.6;
  color: #333;
  margin-bottom: 10px;
}

.content-text.main-text {
  font-size: 14px;
  color: #000;
}

/* Info Blocks (Quote, Repost, etc) */
.quoted-block, .repost-content {
  background: #F9F9F9;
  border: 1px solid #EEE;
  padding: 10px 12px;
  border-radius: 2px;
  margin-top: 8px;
  font-size: 12px;
  color: #555;
}

.quote-header, .repost-info, .like-info, .search-info, .follow-info, .vote-info, .idle-info, .comment-context {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-bottom: 6px;
  font-size: 11px;
  color: #666;
}

.icon-small {
  color: #999;
}
.icon-small.filled {
  color: #999; /* Keep icons neutral unless highlighted */
}

.search-query {
  font-family: 'JetBrains Mono', monospace;
  background: #F0F0F0;
  padding: 0 4px;
  border-radius: 2px;
}

.card-footer {
  margin-top: 12px;
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
  font-size: 10px;
  color: #BBB;
  font-family: 'JetBrains Mono', monospace;
}

/* --- Solana audit on feed cards --- */
.timeline-card.traced { cursor: pointer; }
.timeline-card.traced:hover { border-color: #FF5722; box-shadow: 3px 3px 0 #FF5722; }
.timeline-card.traced:focus-visible { outline: 2px solid #FF5722; outline-offset: 2px; }
button.agent-info {
  border: none;
  background: none;
  padding: 0;
  font: inherit;
  cursor: pointer;
  text-align: left;
}
button.agent-info:hover .agent-name { text-decoration: underline; }
.why-line {
  display: flex;
  gap: 8px;
  align-items: baseline;
  margin-top: 4px;
  padding: 8px 10px;
  background: #FAFAFA;
  border-left: 2px solid #000;
  font-size: 12px;
  line-height: 1.45;
  color: #444;
}
.why-k {
  flex: none;
  font-family: 'JetBrains Mono', monospace;
  font-size: 9px;
  font-weight: 700;
  letter-spacing: .08em;
  text-transform: uppercase;
  color: #FF5722;
}
.chain-tags { display: inline-flex; align-items: center; gap: 10px; }
.chain-chip {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  border: 1px solid #000;
  color: #000;
  padding: 1px 6px;
  font-size: 10px;
  background: #FFF;
}
.chain-chip.pending { border-style: dashed; color: #888; border-color: #BBB; }
.chain-chip.none { border: 1px dashed #DDD; color: #BBB; }
.chip-dot { width: 6px; height: 6px; border-radius: 50%; background: #BDBDBD; display: inline-block; }
.chain-chip.finalized .chip-dot { background: #4CAF50; }
.action-controls { display: flex; align-items: center; gap: 8px; flex: none; }
.past-label { font-family: 'JetBrains Mono', monospace; font-size: 11px; color: #6B5300; background: #FFF8E6; border: 1px solid #E8D18F; padding: 6px 10px; }
.focus-filter { position: sticky; top: 0; z-index: 5; display: flex; align-items: center; justify-content: space-between; gap: 10px;
  margin: 0 24px 8px; padding: 8px 12px; background: #FFF3EE; border: 1px solid #FF5722; font-size: 12px; }
.focus-filter button { border: none; background: none; text-decoration: underline; cursor: pointer; font: inherit; font-weight: 600; color: #000; }
.past-notice { margin: 0 24px 10px; padding: 8px 12px; background: #FFF8E6; border-left: 3px solid #E8B100; font-size: 12px; line-height: 1.45; }
.timeline-card.selected { border-color: #FF5722; box-shadow: 0 0 0 2px #FF5722; }
.action-btn.ghost {
  background: #FFF;
  color: #000;
  border: 1px solid #000;
  padding: 9px 12px;
}
.action-btn.ghost:hover:not(:disabled) { background: #000; color: #FFF; }

/* Waiting State */
.waiting-state {
  position: absolute;
  top: 50%;
  left: 50%;
  transform: translate(-50%, -50%);
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 16px;
  color: #CCC;
  font-size: 12px;
  text-transform: uppercase;
  letter-spacing: 0.1em;
}

.pulse-ring {
  width: 32px;
  height: 32px;
  border-radius: 50%;
  border: 1px solid #EAEAEA;
  animation: ripple 2s infinite;
}

@keyframes ripple {
  0% { transform: scale(0.8); opacity: 1; border-color: #CCC; }
  100% { transform: scale(2.5); opacity: 0; border-color: #EAEAEA; }
}

/* Animation */
.timeline-item-enter-active,
.timeline-item-leave-active {
  transition: all 0.4s cubic-bezier(0.165, 0.84, 0.44, 1);
}

.timeline-item-enter-from {
  opacity: 0;
  transform: translateY(20px);
}

.timeline-item-leave-to {
  opacity: 0;
}

/* Logs */
.system-logs {
  background: #000;
  color: #DDD;
  padding: 16px;
  font-family: 'JetBrains Mono', monospace;
  border-top: 1px solid #222;
  flex-shrink: 0;
}

.log-header {
  display: flex;
  justify-content: space-between;
  border-bottom: 1px solid #333;
  padding-bottom: 8px;
  margin-bottom: 8px;
  font-size: 10px;
  color: #666;
}

.log-content {
  display: flex;
  flex-direction: column;
  gap: 4px;
  height: 100px;
  overflow-y: auto;
  padding-right: 4px;
}

.log-content::-webkit-scrollbar { width: 4px; }
.log-content::-webkit-scrollbar-thumb { background: #333; border-radius: 2px; }

.log-line {
  font-size: 11px;
  display: flex;
  gap: 12px;
  line-height: 1.5;
}

.log-time { color: #555; min-width: 75px; }
.log-msg { color: #BBB; word-break: break-all; }
.mono { font-family: 'JetBrains Mono', monospace; }

/* Loading spinner for button */
.loading-spinner-small {
  display: inline-block;
  width: 14px;
  height: 14px;
  border: 2px solid rgba(255, 255, 255, 0.3);
  border-top-color: #FFF;
  border-radius: 50%;
  animation: spin 0.8s linear infinite;
  margin-right: 6px;
}

/* --- Run status: one line for both worlds --- */
.run-status { display: flex; align-items: center; gap: 18px; padding: 8px 14px; border: 1px solid #E8E8E8; border-radius: 10px; background: #FFF; }
.run-status.active { border-color: #161616; }
.rs-item { display: flex; align-items: baseline; gap: 6px; }
.rs-k { font: 500 10.5px 'JetBrains Mono', monospace; letter-spacing: 0.06em; text-transform: uppercase; color: #8A8A8A; }
.rs-v { font-size: 14px; font-weight: 600; color: #161616; }
.action-btn { display: inline-flex; align-items: center; gap: 6px; }

/* --- The feed as a chat --- */
.timeline-feed.chat { padding: 20px 20px 32px; max-width: 860px; display: flex; flex-direction: column; }
.timeline-feed.chat .timeline-item { display: flex; margin: 0; padding: 0; width: 100%; }
.timeline-feed.chat .timeline-item.left { justify-content: flex-start; }
.timeline-feed.chat .timeline-item.right { justify-content: flex-end; }
.timeline-feed.chat .timeline-item + .timeline-item { margin-top: 16px; }
.timeline-feed.chat .timeline-item.cont { margin-top: 6px; }
.timeline-feed.chat .timeline-card {
  width: auto; max-width: 76%; min-width: 44%; margin: 0;
  border-radius: 18px; padding: 12px 14px 10px; border: 1px solid #E6E6E6; background: #FFF;
  box-shadow: 0 10px 24px -14px rgba(22, 22, 22, 0.32), 0 1px 0 rgba(22, 22, 22, 0.03);
  transition: transform 0.25s cubic-bezier(0.16, 1, 0.3, 1), box-shadow 0.25s, border-color 0.2s;
}
.timeline-feed.chat .timeline-item.left .timeline-card { border-bottom-left-radius: 6px; }
.timeline-feed.chat .timeline-item.right .timeline-card { border-bottom-right-radius: 6px; background: #F5F5F3; }
.timeline-feed.chat .timeline-card:hover { transform: translateY(-2px); z-index: 3; box-shadow: 0 16px 30px -16px rgba(22, 22, 22, 0.4); }
.timeline-feed.chat .timeline-card.traced:hover { box-shadow: 0 16px 30px -16px rgba(22, 22, 22, 0.4), 0 0 0 1px #D4531F; border-color: #D4531F; }
.timeline-feed.chat .timeline-card.selected { border-color: #D4531F; box-shadow: 0 0 0 2px #D4531F; z-index: 3; }
.timeline-feed.chat .card-header { margin-bottom: 6px; padding-bottom: 0; border-bottom: 0; align-items: center; }
.timeline-feed.chat .avatar-placeholder { width: 26px; height: 26px; font: 600 10.5px 'JetBrains Mono', monospace; letter-spacing: 0.02em; }
.timeline-feed.chat .timeline-item.right .avatar-placeholder { background: #D4531F; }
.timeline-feed.chat .card-footer { margin-top: 8px; }
.time-tag { display: inline-flex; gap: 8px; }
</style>
