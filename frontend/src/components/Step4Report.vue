<template>
  <div class="report-panel">
    <article class="report-doc">
      <!-- Header: title, summary, and either the progress line or the way on to Step 5 -->
      <header class="report-head" :class="{ bare: !reportOutline }">
        <template v-if="reportOutline">
          <p v-if="titleKicker" class="kicker">{{ titleKicker }}</p>
          <h1 class="title">{{ titleText }}</h1>
          <p v-if="reportOutline.summary" class="summary">{{ reportOutline.summary }}</p>
        </template>

        <div v-if="!isComplete" class="progress" :class="{ failed: !!failure }" role="status" aria-live="polite">
          <span class="progress-text">{{ progressText }}</span>
          <div class="progress-track">
            <span
              class="progress-fill"
              :class="{ indeterminate: !totalSections && !failure }"
              :style="totalSections ? { transform: `scaleX(${progressRatio})` } : null"
            ></span>
          </div>
          <p v-if="failure" class="progress-error">{{ failure }}</p>
        </div>
      </header>

      <!-- Sections -->
      <div v-if="reportOutline" class="sections">
        <section
          v-for="(section, idx) in reportOutline.sections"
          :key="idx"
          class="section"
          :class="{
            'is-completed': isSectionCompleted(idx + 1),
            'is-active': !isSectionCompleted(idx + 1) && writingIndex === idx + 1,
            'is-pending': !isSectionCompleted(idx + 1) && writingIndex !== idx + 1
          }"
        >
          <h2 class="section-head">
            <button
              v-if="isSectionCompleted(idx + 1)"
              type="button"
              class="section-toggle"
              :aria-expanded="!collapsedSections.has(idx)"
              @click="toggleSectionCollapse(idx)"
            >
              <span class="section-num">{{ String(idx + 1).padStart(2, '0') }}</span>
              <span class="section-title">{{ section.title }}</span>
              <PhCaretDown class="section-caret" :class="{ collapsed: collapsedSections.has(idx) }" :size="16" />
            </button>
            <span v-else class="section-toggle">
              <span class="section-num">{{ String(idx + 1).padStart(2, '0') }}</span>
              <span class="section-title">{{ section.title }}</span>
            </span>
          </h2>

          <div
            v-if="generatedSections[idx + 1]"
            v-show="!collapsedSections.has(idx)"
            class="generated-content"
            v-html="renderMarkdown(generatedSections[idx + 1])"
          ></div>
          <div v-else-if="writingIndex === idx + 1 && !failure" class="section-skeleton" aria-hidden="true">
            <span></span><span></span><span></span>
          </div>
        </section>
      </div>
      <ChainAnalysis v-if="isComplete && simulationId" :simulation-id="simulationId" />
    </article>
  </div>
</template>

<script setup>
import ChainAnalysis from './ChainAnalysis.vue'
import { ref, computed, watch, onMounted, onUnmounted } from 'vue'
import { useRouter } from 'vue-router'
import { PhArrowRight, PhCaretDown } from '@phosphor-icons/vue'
import { getAgentLog } from '../api/report'

const router = useRouter()

const props = defineProps({
  reportId: String,
  simulationId: String,
  systemLogs: Array
})

const emit = defineEmits(['add-log'])

// Navigation to Step 5
const goToInteraction = () => {
  if (props.reportId) {
    router.push({ name: 'Interaction', params: { reportId: props.reportId } })
  }
}

// State, derived from the report agent's log. The log is polled for progress but never shown.
const agentLogLine = ref(0)
const hasStarted = ref(false)
const reportOutline = ref(null)
const currentSectionIndex = ref(null)
const generatedSections = ref({})
const collapsedSections = ref(new Set())
const isComplete = ref(false)
const failure = ref('')

// Decision reports are titled "Decision analysis: <question>": show the question as the title
const DECISION_PREFIX = /^Decision analysis:\s*/i
const titleKicker = computed(() => (DECISION_PREFIX.test(reportOutline.value?.title || '') ? 'Decision analysis' : ''))
const titleText = computed(() => (reportOutline.value?.title || '').replace(DECISION_PREFIX, ''))

// Progress
const totalSections = computed(() => reportOutline.value?.sections?.length || 0)
const completedSections = computed(() => Object.keys(generatedSections.value).length)

const writingIndex = computed(() => {
  if (isComplete.value) return null
  if (currentSectionIndex.value) return currentSectionIndex.value
  if (totalSections.value > 0 && completedSections.value < totalSections.value) return completedSections.value + 1
  return null
})

const progressRatio = computed(() => {
  if (!totalSections.value) return 0
  return Math.min(1, completedSections.value / totalSections.value)
})

const progressText = computed(() => {
  if (failure.value) return 'Report failed'
  if (!reportOutline.value) return hasStarted.value ? 'Planning the report' : 'Starting the report'
  if (writingIndex.value) return `Writing section ${writingIndex.value} of ${totalSections.value}`
  return 'Finishing the report'
})

// Methods
const addLog = (msg) => {
  emit('add-log', msg)
}

const isSectionCompleted = (sectionIndex) => {
  return !!generatedSections.value[sectionIndex]
}

const toggleSectionCollapse = (idx) => {
  // Only completed sections can be collapsed
  if (!generatedSections.value[idx + 1]) return
  const newSet = new Set(collapsedSections.value)
  if (newSet.has(idx)) {
    newSet.delete(idx)
  } else {
    newSet.add(idx)
  }
  collapsedSections.value = newSet
}

const renderMarkdown = (content) => {
  if (!content) return ''
  
  // Strip the leading H2 (## xxx); the section title is already shown outside
  let processedContent = content.replace(/^##\s+.+\n+/, '')
  
  // Escape HTML: section text includes agents' posts. A '>' that starts a line stays,
  // because it marks a quote.
  processedContent = processedContent
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, (m, offset, str) => (offset === 0 || str[offset - 1] === '\n' ? '>' : '&gt;'))

  // Tables: a header row, a |---| separator, then rows (kept on one line so <br> does not split them)
  processedContent = processedContent.replace(/^(\|.*\|)\n\|[\s:|-]+\|\n((?:\|.*\|(?:\n|$))+)/gm, (m, head, body) => {
    const cells = row => row.trim().replace(/^\||\|$/g, '').split('|').map(c => c.trim())
    const th = cells(head).map(c => `<th>${c}</th>`).join('')
    const trs = body.trim().split('\n').map(r => `<tr>${cells(r).map(c => `<td>${c}</td>`).join('')}</tr>`).join('')
    return `<div class="md-table-wrap"><table class="md-table"><thead><tr>${th}</tr></thead><tbody>${trs}</tbody></table></div>\n`
  })

  // Code blocks
  let html = processedContent.replace(/```(\w*)\n([\s\S]*?)```/g, '<pre class="code-block"><code>$2</code></pre>')
  
  // Inline code
  html = html.replace(/`([^`]+)`/g, '<code class="inline-code">$1</code>')
  
  // Headings
  html = html.replace(/^#### (.+)$/gm, '<h5 class="md-h5">$1</h5>')
  html = html.replace(/^### (.+)$/gm, '<h4 class="md-h4">$1</h4>')
  html = html.replace(/^## (.+)$/gm, '<h3 class="md-h3">$1</h3>')
  html = html.replace(/^# (.+)$/gm, '<h2 class="md-h2">$1</h2>')
  
  // Blockquotes
  html = html.replace(/^> (.+)$/gm, '<blockquote class="md-quote">$1</blockquote>')
  
  // Lists (with nesting)
  html = html.replace(/^(\s*)- (.+)$/gm, (match, indent, text) => {
    const level = Math.floor(indent.length / 2)
    return `<li class="md-li" data-level="${level}">${text}</li>`
  })
  html = html.replace(/^(\s*)(\d+)\. (.+)$/gm, (match, indent, num, text) => {
    const level = Math.floor(indent.length / 2)
    return `<li class="md-oli" data-level="${level}">${text}</li>`
  })

  // Wrap unordered lists
  html = html.replace(/(<li class="md-li"[^>]*>.*?<\/li>\s*)+/g, '<ul class="md-ul">$&</ul>')
  // Wrap ordered lists
  html = html.replace(/(<li class="md-oli"[^>]*>.*?<\/li>\s*)+/g, '<ol class="md-ol">$&</ol>')

  // Remove whitespace between list items
  html = html.replace(/<\/li>\s+<li/g, '</li><li')
  // Remove whitespace after opening list tags
  html = html.replace(/<ul class="md-ul">\s+/g, '<ul class="md-ul">')
  html = html.replace(/<ol class="md-ol">\s+/g, '<ol class="md-ol">')
  // Remove whitespace before closing list tags
  html = html.replace(/\s+<\/ul>/g, '</ul>')
  html = html.replace(/\s+<\/ol>/g, '</ol>')
  
  // Bold and italic
  html = html.replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
  html = html.replace(/\*(.+?)\*/g, '<em>$1</em>')
  html = html.replace(/_(.+?)_/g, '<em>$1</em>')
  
  // Horizontal rules
  html = html.replace(/^---$/gm, '<hr class="md-hr">')
  
  // Line breaks - blank line = paragraph break, single newline = <br>
  html = html.replace(/\n\n/g, '</p><p class="md-p">')
  html = html.replace(/\n/g, '<br>')
  
  // Wrap in paragraphs
  html = '<p class="md-p">' + html + '</p>'
  
  // Remove empty paragraphs
  html = html.replace(/<p class="md-p"><\/p>/g, '')
  html = html.replace(/<p class="md-p">(<h[2-5])/g, '$1')
  html = html.replace(/(<\/h[2-5]>)<\/p>/g, '$1')
  html = html.replace(/<p class="md-p">(<ul|<ol|<blockquote|<pre|<hr|<div class="md-table-wrap")/g, '$1')
  html = html.replace(/(<\/ul>|<\/ol>|<\/blockquote>|<\/pre>|<\/table><\/div>)(<br>)?<\/p>/g, '$1')
  // Remove <br> around block elements
  html = html.replace(/<br>\s*(<ul|<ol|<blockquote)/g, '$1')
  html = html.replace(/(<\/ul>|<\/ol>|<\/blockquote>)\s*<br>/g, '$1')
  // Remove <p><br> directly before block elements (caused by extra blank lines)
  html = html.replace(/<p class="md-p">(<br>\s*)+(<ul|<ol|<blockquote|<pre|<hr)/g, '$2')
  // Collapse consecutive <br> tags
  html = html.replace(/(<br>\s*){2,}/g, '<br>')
  // Remove <br> between a block element and a following paragraph tag
  html = html.replace(/(<\/ol>|<\/ul>|<\/blockquote>)<br>(<p|<div)/g, '$1$2')

  // Fix numbering of non-contiguous ordered lists: keep counting when single-item <ol>s are separated by paragraphs
  const tokens = html.split(/(<ol class="md-ol">(?:<li class="md-oli"[^>]*>[\s\S]*?<\/li>)+<\/ol>)/g)
  let olCounter = 0
  let inSequence = false
  for (let i = 0; i < tokens.length; i++) {
    if (tokens[i].startsWith('<ol class="md-ol">')) {
      const liCount = (tokens[i].match(/<li class="md-oli"/g) || []).length
      if (liCount === 1) {
        olCounter++
        if (olCounter > 1) {
          tokens[i] = tokens[i].replace('<ol class="md-ol">', `<ol class="md-ol" start="${olCounter}">`)
        }
        inSequence = true
      } else {
        olCounter = 0
        inSequence = false
      }
    } else if (inSequence) {
      if (/<h[2-5]/.test(tokens[i])) {
        olCounter = 0
        inSequence = false
      }
    }
  }
  html = tokens.join('')

  return html
}

// Polling
let agentLogTimer = null
let fetching = false

const applyLog = (log) => {
  hasStarted.value = true

  if (log.action === 'planning_complete' && log.details?.outline) {
    reportOutline.value = log.details.outline
  }

  if (log.action === 'section_start') {
    currentSectionIndex.value = log.section_index
  }

  // section_complete - section finished generating
  if (log.action === 'section_complete' && log.details?.content) {
    generatedSections.value[log.section_index] = log.details.content
    currentSectionIndex.value = null
  }

  if (log.action === 'report_complete') {
    isComplete.value = true
    currentSectionIndex.value = null
    stopPolling()
  }

  if (log.action === 'error') {
    failure.value = log.details?.error || log.details?.message || 'Unknown error'
    currentSectionIndex.value = null
    stopPolling()
  }
}

const fetchAgentLog = async () => {
  if (!props.reportId || fetching) return
  const reportId = props.reportId
  fetching = true

  try {
    const res = await getAgentLog(reportId, agentLogLine.value)
    // Ignore a response that arrives after switching to another report
    if (reportId !== props.reportId) return

    if (res.success && res.data) {
      const newLogs = res.data.logs || []
      if (newLogs.length > 0) {
        newLogs.forEach(applyLog)
        agentLogLine.value = res.data.from_line + newLogs.length
      }
    }
  } catch (err) {
    console.warn('Failed to fetch agent log:', err)
  } finally {
    fetching = false
  }
}

const startPolling = () => {
  if (agentLogTimer) return
  fetchAgentLog()
  agentLogTimer = setInterval(fetchAgentLog, 2000)
}

const stopPolling = () => {
  if (agentLogTimer) {
    clearInterval(agentLogTimer)
    agentLogTimer = null
  }
}

// Lifecycle
onMounted(() => {
  if (props.reportId) {
    addLog(`Report Agent initialized: ${props.reportId}`)
  }
})

onUnmounted(() => {
  stopPolling()
})

watch(() => props.reportId, (newId) => {
  if (newId) {
    stopPolling()
    agentLogLine.value = 0
    hasStarted.value = false
    reportOutline.value = null
    currentSectionIndex.value = null
    generatedSections.value = {}
    collapsedSections.value = new Set()
    isComplete.value = false
    failure.value = ''

    startPolling()
  }
}, { immediate: true })
</script>

<style scoped>
.report-panel {
  height: 100%;
  overflow-y: auto;
  overflow-anchor: none;
  background: #FFFFFF;
  color: #161616;
  font-family: 'Space Grotesk', system-ui, sans-serif;
  padding: 40px 48px 96px;
}

.report-panel::-webkit-scrollbar { width: 6px; }
.report-panel::-webkit-scrollbar-track { background: transparent; }
.report-panel::-webkit-scrollbar-thumb { background: transparent; border-radius: 3px; }
.report-panel:hover::-webkit-scrollbar-thumb { background: rgba(22, 22, 22, 0.15); }
.report-panel::-webkit-scrollbar-thumb:hover { background: rgba(22, 22, 22, 0.25); }

.report-doc {
  max-width: 760px;
  margin: 0 auto;
}

/* Header */
.report-head {
  padding-bottom: 28px;
  margin-bottom: 36px;
  border-bottom: 1px solid #E8E8E8;
}

.kicker {
  font-family: 'JetBrains Mono', monospace;
  font-size: 12px;
  color: #6B6B6B;
  margin: 0 0 10px;
}

.title {
  font-size: 28px;
  font-weight: 600;
  line-height: 1.25;
  letter-spacing: -0.015em;
  color: #161616;
  margin: 0 0 14px;
  text-wrap: balance;
}

.summary {
  font-size: 16px;
  line-height: 1.6;
  color: #161616;
  margin: 0;
}

.chat-btn {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  height: 40px;
  margin-top: 24px;
  padding: 0 18px;
  border: none;
  border-radius: 6px;
  background: #161616;
  color: #FFFFFF;
  font-family: 'Space Grotesk', system-ui, sans-serif;
  font-size: 14px;
  font-weight: 600;
  cursor: pointer;
  transition: background-color 0.15s ease, transform 0.15s ease;
}

.chat-btn:hover { background: #000000; }
.chat-btn:active { transform: scale(0.98); }
.chat-btn:focus-visible { outline: 2px solid #D4531F; outline-offset: 2px; }
.chat-btn-icon { transition: transform 0.15s ease; }
.chat-btn:hover .chat-btn-icon { transform: translateX(2px); }

/* Progress line while the report is being written */
.progress {
  margin-top: 24px;
  max-width: 360px;
}

.report-head > .progress:first-child { margin-top: 0; }
.report-head.bare { border-bottom: none; padding-bottom: 0; }

.progress-text {
  display: block;
  font-size: 13px;
  color: #6B6B6B;
  margin-bottom: 8px;
}

.progress-track {
  position: relative;
  height: 2px;
  background: #E8E8E8;
  border-radius: 1px;
  overflow: hidden;
}

.progress-fill {
  position: absolute;
  inset: 0;
  background: #D4531F;
  transform-origin: left center;
  transform: scaleX(0);
  transition: transform 0.4s ease;
}

.progress-fill.indeterminate {
  width: 30%;
  right: auto;
  transform: translateX(-100%);
  animation: progress-slide 1.4s ease-in-out infinite;
}

@keyframes progress-slide {
  from { transform: translateX(-100%); }
  to { transform: translateX(340%); }
}

.progress.failed .progress-text { color: #161616; }
.progress.failed .progress-fill { background: #D7D7D7; }

.progress-error {
  margin: 8px 0 0;
  font-family: 'JetBrains Mono', monospace;
  font-size: 12px;
  line-height: 1.5;
  color: #6B6B6B;
  word-break: break-word;
}

/* Sections */
.sections {
  display: flex;
  flex-direction: column;
  gap: 36px;
}

.section {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.section-head {
  margin: 0;
  font-size: inherit;
  font-weight: inherit;
}

.section-toggle {
  display: flex;
  align-items: baseline;
  gap: 12px;
  width: 100%;
  margin: -6px -10px;
  padding: 6px 10px;
  border: none;
  border-radius: 6px;
  background: none;
  color: inherit;
  font: inherit;
  text-align: left;
  box-sizing: content-box;
}

button.section-toggle { cursor: pointer; transition: background-color 0.15s ease; }
button.section-toggle:hover { background: #F5F5F5; }
button.section-toggle:focus-visible { outline: 2px solid #D4531F; outline-offset: 0; }

.section-num {
  font-family: 'JetBrains Mono', monospace;
  font-size: 13px;
  color: #6B6B6B;
  flex-shrink: 0;
}

.section-title {
  font-size: 20px;
  font-weight: 600;
  line-height: 1.3;
  letter-spacing: -0.01em;
  color: #161616;
}

.section-caret {
  margin-left: auto;
  align-self: center;
  flex-shrink: 0;
  color: #6B6B6B;
  transition: transform 0.2s ease;
}

.section-caret.collapsed { transform: rotate(-90deg); }

.section.is-pending .section-title,
.section.is-pending .section-num { color: #D7D7D7; }

/* Placeholder lines for the section being written */
.section-skeleton {
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding-left: 32px;
}

.section-skeleton span {
  height: 10px;
  border-radius: 3px;
  background: #F2F2F2;
  animation: skeleton-pulse 1.6s ease-in-out infinite;
}

.section-skeleton span:nth-child(2) { width: 92%; animation-delay: 0.15s; }
.section-skeleton span:nth-child(3) { width: 58%; animation-delay: 0.3s; }

@keyframes skeleton-pulse {
  0%, 100% { opacity: 1; }
  50% { opacity: 0.45; }
}

/* Generated section content (rendered markdown) */
.generated-content {
  padding-left: 32px;
  font-size: 15px;
  line-height: 1.7;
  color: #161616;
  overflow-wrap: break-word;
}

.generated-content :deep(.md-p) {
  margin: 0 0 1em;
}

.generated-content :deep(.md-h2),
.generated-content :deep(.md-h3),
.generated-content :deep(.md-h4),
.generated-content :deep(.md-h5) {
  font-family: 'Space Grotesk', system-ui, sans-serif;
  font-weight: 600;
  line-height: 1.35;
  color: #161616;
  margin: 1.6em 0 0.6em;
}

.generated-content :deep(.md-h2) { font-size: 18px; }
.generated-content :deep(.md-h3) { font-size: 17px; }
.generated-content :deep(.md-h4) { font-size: 15px; }
.generated-content :deep(.md-h5) { font-size: 14px; color: #6B6B6B; }

.generated-content > :deep(:first-child) { margin-top: 0; }

.generated-content :deep(.md-ul),
.generated-content :deep(.md-ol) {
  padding-left: 22px;
  margin: 0.6em 0 1em;
}

.generated-content :deep(.md-li),
.generated-content :deep(.md-oli) {
  margin: 6px 0;
  padding-left: 2px;
}

.generated-content :deep(.md-li::marker),
.generated-content :deep(.md-oli::marker) {
  color: #6B6B6B;
}

.generated-content :deep(.md-quote) {
  margin: 1.2em 0 0.5em;
  padding: 2px 0 2px 16px;
  border-left: 2px solid #D7D7D7;
  color: #161616;
}

.generated-content :deep(.md-table-wrap) {
  overflow-x: auto;
  margin: 1.2em 0;
}

.generated-content :deep(.md-table) {
  border-collapse: collapse;
  width: 100%;
  font-size: 13px;
  line-height: 1.5;
  font-variant-numeric: tabular-nums;
}

.generated-content :deep(.md-table th),
.generated-content :deep(.md-table td) {
  padding: 7px 12px 7px 0;
  border-bottom: 1px solid #E8E8E8;
  text-align: left;
  vertical-align: top;
}

.generated-content :deep(.md-table th) {
  font-weight: 600;
  color: #161616;
  border-bottom-color: #161616;
}

.generated-content :deep(.inline-code) {
  font-family: 'JetBrains Mono', monospace;
  font-size: 0.85em;
  padding: 1px 5px;
  border-radius: 4px;
  background: #F5F5F5;
}

.generated-content :deep(.code-block) {
  margin: 1em 0;
  padding: 12px 14px;
  border: 1px solid #E8E8E8;
  border-radius: 6px;
  background: #FAFAFA;
  font-family: 'JetBrains Mono', monospace;
  font-size: 12px;
  line-height: 1.6;
  overflow-x: auto;
}

.generated-content :deep(.code-block code) {
  font-family: inherit;
}

.generated-content :deep(.md-hr) {
  border: none;
  border-top: 1px solid #E8E8E8;
  margin: 1.6em 0;
}

.generated-content :deep(strong) {
  font-weight: 600;
  color: #161616;
}

@media (max-width: 640px) {
  .report-panel { padding: 24px 16px 64px; }
  .title { font-size: 24px; }
  .generated-content,
  .section-skeleton { padding-left: 0; }
}

@media (prefers-reduced-motion: reduce) {
  .progress-fill,
  .chat-btn,
  .chat-btn-icon,
  .section-caret { transition: none; }
  .progress-fill.indeterminate { animation: none; transform: none; width: 100%; opacity: 0.35; }
  .section-skeleton span { animation: none; }
}
</style>
