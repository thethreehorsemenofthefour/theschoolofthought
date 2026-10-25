<template>
  <div class="landing">
    <header class="topbar">
      <button type="button" class="wordmark" aria-label="School of Thought home, start over" @click="startOver">
        <svg class="mark" viewBox="0 0 20 20" aria-hidden="true">
          <path d="M6 5.5v9M6 11.5c0-2.2 1.6-3 3.6-3H12" />
          <circle cx="6" cy="4" r="2" /><circle cx="6" cy="16" r="2" /><circle class="mark-branch" cx="14" cy="8.5" r="2" />
        </svg>
        <span>School of Thought</span>
      </button>
      <nav class="top-actions" aria-label="Site">
        <router-link class="top-link demo-link" to="/demo">DEMO</router-link>
        <a class="top-link" href="#history" @click.prevent="scrollToHistory">History</a>
        <ChainLink />
      </nav>
    </header>

    <main class="workspace">
      <section class="stage-col">
        <Transition name="stage" mode="out-in" @after-enter="placeInk">
          <!-- 0. The prompt -->
          <div v-if="stage === 'compose'" key="compose" class="stage">
            <p class="eyebrow reveal" style="--i: 0"><span class="eyebrow-dot" aria-hidden="true"></span>Decision rehearsal, on the record</p>
            <h1 ref="heading" tabindex="-1" class="display reveal" style="--i: 1">Rehearse a decision<br>before you make it.</h1>
            <p class="lede reveal" style="--i: 2">
              Describe the call you're facing. School of Thought asks what it needs to know, researches the market with
              cited sources, casts the people who would react, and simulates them. Every agent decision is hashed and
              anchored on Solana, so you can check later who said what, and when.
            </p>

            <form class="composer reveal" style="--i: 3" novalidate @submit.prevent="toGrill()">
              <label class="field-label" for="prompt">What are you deciding?</label>
              <p id="prompt-help" class="field-help">One or two sentences. Say who decides and the options, if you know them.</p>
              <div class="prompt-box" :class="{ invalid: !!error }">
                <textarea
                  id="prompt"
                  ref="promptEl"
                  v-model="prompt"
                  rows="3"
                  :maxlength="MAX_PROMPT"
                  placeholder="Should our desk launch its own SOL-USDC pool this quarter, or keep quoting on Coinbase?"
                  aria-describedby="prompt-help"
                  :aria-invalid="!!error"
                  @input="onPromptInput"
                  @keydown="onPromptKey"
                ></textarea>
                <div class="prompt-foot">
                  <div v-if="models" ref="segEl" class="segmented" role="radiogroup" aria-label="Models">
                    <span class="seg-ink" :style="segInk" aria-hidden="true"></span>
                    <button
                      v-for="p in models.profiles"
                      :key="p.id"
                      :ref="el => { if (el) segButtons[p.id] = el }"
                      type="button"
                      role="radio"
                      class="seg"
                      :class="{ on: models.active === p.id }"
                      :aria-checked="models.active === p.id"
                      :disabled="!p.available || switching"
                      :title="p.available ? p.description : `${p.label} are not configured on this server`"
                      @click="chooseProfile(p.id)"
                    >{{ p.label }}</button>
                  </div>
                  <span v-else-if="!modelsError" class="seg-skeleton skeleton" aria-hidden="true"></span>
                  <span class="foot-spacer"></span>
                  <span v-if="prompt.length > MAX_PROMPT - 400" class="count">{{ prompt.length }} / {{ MAX_PROMPT }}</span>
                  <span class="hint" aria-hidden="true"><kbd>Ctrl</kbd><kbd>Enter</kbd></span>
                  <button type="submit" class="btn btn-primary" :disabled="!canGrill">
                    Continue
                    <PhArrowRight class="icon arrow" :size="16" />
                  </button>
                </div>
              </div>
              <p v-if="error" class="field-error" role="alert">{{ error }}</p>
            </form>

            <div class="examples reveal" style="--i: 4">
              <span class="examples-label">Examples</span>
              <button v-for="ex in examples" :key="ex.label" type="button" class="chip" @click="useExample(ex)">{{ ex.label }}</button>
            </div>

            <details class="upload-alt reveal" style="--i: 5">
              <summary>
                <PhCaretRight class="icon chevron" :size="16" />
                Already have a brief? Upload it instead
              </summary>
              <div class="upload-body">
                <div
                  class="dropzone"
                  :class="{ over: dragOver }"
                  role="button"
                  tabindex="0"
                  @click="fileInput?.click()"
                  @keydown.enter.prevent="fileInput?.click()"
                  @dragover.prevent="dragOver = true"
                  @dragleave.prevent="dragOver = false"
                  @drop.prevent="onDrop"
                >
                  <input ref="fileInput" type="file" multiple accept=".pdf,.md,.txt" hidden @change="e => addFiles(e.target.files)" />
                  <PhUploadSimple class="icon upload" :size="16" />
                  <span>Drop PDF, Markdown or text files, or <u>browse</u></span>
                </div>
                <ul v-if="files.length" class="file-list">
                  <li v-for="(f, i) in files" :key="f.name + i">
                    <span class="file-name">{{ f.name }}</span>
                    <span class="file-size">{{ Math.max(1, Math.round(f.size / 1024)) }} KB</span>
                    <button type="button" class="link-btn" :aria-label="`Remove ${f.name}`" @click="files.splice(i, 1)">Remove</button>
                  </li>
                </ul>
                <label class="field-label" for="upload-req">What should the simulation answer?</label>
                <textarea id="upload-req" v-model="uploadRequirement" class="plain-input" rows="2"
                          placeholder="Simulate how the market reacts after we announce ... Predict whether we should ..."></textarea>
                <button type="button" class="btn btn-secondary" :disabled="!files.length || !uploadRequirement.trim()" @click="uploadStart">
                  Build from these files
                </button>
              </div>
            </details>
          </div>

          <!-- 1. Questions -->
          <div v-else-if="stage === 'grill'" key="grill" class="stage">
            <div class="stage-head">
              <p class="kicker">Step 1 of 3 · Questions</p>
              <h2 ref="heading" tabindex="-1" class="title">A few questions before the research</h2>
            </div>

            <div class="understood">
              <span class="mono-label">As I understand it</span>
              <p v-if="grill" class="understood-text">{{ grill.restated }}</p>
              <p v-else class="understood-text muted">{{ prompt }}</p>
              <button type="button" class="link-btn" @click="editPrompt">Edit prompt</button>
            </div>

            <div v-if="grilling" class="q-list" aria-busy="true">
              <div v-for="i in 4" :key="i" class="q-item">
                <span class="skeleton sk-line" style="width: 72%"></span>
                <span class="skeleton sk-line thin" style="width: 48%"></span>
                <div class="sk-chips"><span class="skeleton sk-chip"></span><span class="skeleton sk-chip"></span><span class="skeleton sk-chip"></span></div>
                <span class="skeleton sk-input"></span>
              </div>
              <p class="status-line"><span class="pulse-dot" aria-hidden="true"></span>Reading your prompt and preparing questions</p>
            </div>

            <div v-else-if="grillError" class="error-panel" role="alert">
              <p class="error-title">Could not prepare questions</p>
              <p class="error-text">{{ grillError }}</p>
              <div class="stage-actions">
                <button type="button" class="btn btn-primary" @click="toGrill(true)">Try again</button>
                <button type="button" class="btn btn-ghost" @click="toResearch(true)">Research without questions</button>
              </div>
            </div>

            <template v-else-if="grill">
              <ol class="q-list">
                <li v-for="(q, i) in grill.questions" :key="q.id" class="q-item reveal" :style="{ '--i': i }">
                  <div class="q-head">
                    <span class="q-num">Q{{ i + 1 }}</span>
                    <label :for="`answer-${q.id}`" class="q-text">{{ q.question }}</label>
                  </div>
                  <p v-if="q.why" class="q-why">{{ q.why }}</p>
                  <div v-if="q.options.length" class="q-options" role="group" :aria-label="`Suggested answers to question ${i + 1}`">
                    <button
                      v-for="o in q.options"
                      :key="o"
                      type="button"
                      class="chip"
                      :class="{ on: answers[q.id] === o }"
                      :aria-pressed="answers[q.id] === o"
                      @click="pick(q, o)"
                    >{{ o }}</button>
                  </div>
                  <input
                    :id="`answer-${q.id}`"
                    v-model="answers[q.id]"
                    class="plain-input"
                    type="text"
                    maxlength="1500"
                    :placeholder="q.placeholder || 'Your answer'"
                    @keydown.enter.prevent="focusAnswer(i + 1)"
                  />
                </li>
              </ol>
              <div class="stage-actions sticky-actions">
                <button type="button" class="btn btn-primary" @click="toResearch(false)">
                  Start research
                  <PhArrowRight class="icon arrow" :size="16" />
                </button>
                <button type="button" class="btn btn-ghost" @click="toResearch(true)">Skip questions</button>
                <span class="actions-meta">{{ answeredCount }} of {{ grill.questions.length }} answered</span>
              </div>
            </template>
          </div>

          <!-- 2. Research, live -->
          <div v-else-if="stage === 'research'" key="research" class="stage">
            <div class="stage-head with-aside">
              <div>
                <p class="kicker">Step 2 of 3 · Research</p>
                <h2 ref="heading" tabindex="-1" class="title">{{ researchError ? 'Research stopped' : 'Researching your decision' }}</h2>
              </div>
              <span class="timer" :title="'Elapsed'">{{ elapsed }}</span>
            </div>

            <div class="progress" role="progressbar" aria-label="Research progress" :aria-valuenow="progress" aria-valuemin="0" aria-valuemax="100">
              <span class="progress-fill" :class="{ failed: !!researchError }" :style="{ transform: `scaleX(${progress / 100})` }"></span>
            </div>
            <ol class="phases">
              <li v-for="p in phases" :key="p.id" :class="phaseState(p.id)">
                <span class="phase-dot" aria-hidden="true"></span>{{ p.label }}
              </li>
            </ol>

            <div v-if="researchError" class="error-panel" role="alert">
              <p class="error-title">The research did not finish</p>
              <p class="error-text">{{ researchError }}</p>
              <div class="stage-actions">
                <button type="button" class="btn btn-primary" @click="toResearch(lastSkipped)">Try again</button>
                <button type="button" class="btn btn-ghost" @click="backToQuestions">Back to questions</button>
              </div>
            </div>
            <p v-else class="status-line" aria-live="polite"><span class="pulse-dot" aria-hidden="true"></span>{{ task?.message || 'Starting' }}</p>

            <section class="block">
              <h3 class="block-title">Plan</h3>
              <dl v-if="detail.plan" class="plan-grid reveal">
                <div class="span"><dt>Decision</dt><dd>{{ detail.plan.decision }}</dd></div>
                <div><dt>Decision-maker</dt><dd>{{ detail.plan.actor || 'Not stated' }}</dd></div>
                <div><dt>Horizon</dt><dd>{{ detail.plan.horizon || 'Not stated' }}</dd></div>
                <div v-if="(detail.plan.options || []).length" class="span">
                  <dt>Options</dt>
                  <dd><ol class="option-list"><li v-for="(o, i) in detail.plan.options" :key="i"><span class="opt-key">{{ letter(i) }}</span>{{ o }}</li></ol></dd>
                </div>
              </dl>
              <div v-else-if="!researchError" class="plan-skeleton" aria-hidden="true">
                <span class="skeleton sk-line" style="width: 86%"></span>
                <span class="skeleton sk-line" style="width: 64%"></span>
                <span class="skeleton sk-line thin" style="width: 40%"></span>
              </div>
            </section>

            <section v-if="(detail.queries || []).length" class="block">
              <h3 class="block-title">
                Searches
                <span class="block-meta">{{ queriesDone }}/{{ detail.queries.length }}<template v-if="detail.search_engine"> · {{ detail.search_engine }}</template></span>
              </h3>
              <ul class="rows">
                <li v-for="(q, i) in detail.queries" :key="q.q" class="row reveal" :class="q.status" :style="{ '--i': i }">
                  <span class="row-dot" aria-hidden="true"></span>
                  <span class="row-text">{{ q.q }}</span>
                  <span class="row-meta">{{ q.status === 'done' ? `${q.results} found` : q.status === 'searching' ? 'searching' : 'queued' }}</span>
                </li>
              </ul>
            </section>

            <section v-if="(detail.sources || []).length" class="block">
              <h3 class="block-title">
                Sources
                <span class="block-meta">{{ sourcesRead }} read · {{ detail.facts || 0 }} verified facts</span>
              </h3>
              <p class="block-help">A fact is kept only if its quote appears word for word on the page.</p>
              <ul class="rows">
                <li v-for="(s, i) in detail.sources" :key="s.id" class="row source reveal" :class="s.status" :style="{ '--i': i }">
                  <span class="src-id">S{{ s.id }}</span>
                  <span class="src-main">
                    <span class="src-title">{{ s.title }}</span>
                    <span class="src-domain">{{ s.domain }}</span>
                  </span>
                  <span class="pill" :class="s.status">{{ sourceLabel(s) }}</span>
                </li>
              </ul>
            </section>
          </div>

          <!-- 3. The brief -->
          <div v-else-if="stage === 'brief' && brief" key="brief" class="stage">
            <div class="stage-head">
              <p class="kicker">Step 3 of 3 · Brief</p>
              <h2 ref="heading" tabindex="-1" class="title">{{ brief.title }}</h2>
              <ul class="stat-row">
                <li><b>{{ brief.roles.length }}</b> roles</li>
                <li><b>{{ brief.key_numbers.length }}</b> sourced numbers</li>
                <li><b>{{ sources.length }}</b> sources</li>
                <li><b>{{ result.stats?.facts ?? 0 }}</b> verified facts</li>
                <li v-if="brief.dropped_numbers" class="dropped" title="Numbers the writer gave without a matching quote were removed">
                  <b>{{ brief.dropped_numbers }}</b> unbacked numbers removed
                </li>
              </ul>
            </div>

            <div class="tabs" role="tablist" aria-label="Brief sections">
              <button
                v-for="t in tabs"
                :key="t.id"
                type="button"
                role="tab"
                class="tab"
                :class="{ on: tab === t.id }"
                :aria-selected="tab === t.id"
                @click="tab = t.id"
              >{{ t.label }}<span v-if="t.count" class="tab-count">{{ t.count }}</span></button>
            </div>

            <div v-if="tab === 'overview'" class="tab-panel" role="tabpanel">
              <section class="block">
                <h3 class="block-title">The decision</h3>
                <p class="prose">{{ brief.decision }}</p>
                <ol v-if="brief.options.length" class="option-list roomy">
                  <li v-for="(o, i) in brief.options" :key="i"><span class="opt-key">{{ letter(i) }}</span>{{ o }}</li>
                </ol>
              </section>
              <section v-if="brief.event" class="block">
                <h3 class="block-title">What starts the simulation</h3>
                <p class="prose event">{{ brief.event }}</p>
              </section>
              <section v-if="brief.assumptions.length" class="block">
                <h3 class="block-title">Assumptions the simulation tests</h3>
                <ol class="assumptions">
                  <li v-for="(a, i) in brief.assumptions" :key="i"><span class="a-id">A{{ i + 1 }}</span><span>{{ a }}</span></li>
                </ol>
              </section>
            </div>

            <div v-else-if="tab === 'roles'" class="tab-panel" role="tabpanel">
              <p class="block-help">Each role becomes an agent with its own persona. Edit the Markdown tab to add or change roles.</p>
              <ul class="roles">
                <li v-for="(r, i) in brief.roles" :key="r.name" class="role reveal" :style="{ '--i': i }">
                  <div class="role-head">
                    <span class="role-initials" :class="r.kind" aria-hidden="true">{{ initials(r.name) }}</span>
                    <div>
                      <p class="role-name">{{ r.name }}</p>
                      <p class="role-kind">{{ r.type || kindLabel(r.kind) }}<template v-if="r.type"> · {{ kindLabel(r.kind) }}</template></p>
                    </div>
                  </div>
                  <p v-if="r.description" class="role-desc">{{ r.description }}</p>
                  <dl class="role-dl">
                    <div v-if="r.wants"><dt>Wants</dt><dd>{{ r.wants }}</dd></div>
                    <div v-if="r.reaction"><dt>Likely reaction</dt><dd>{{ r.reaction }}</dd></div>
                  </dl>
                </li>
              </ul>
            </div>

            <div v-else-if="tab === 'evidence'" class="tab-panel" role="tabpanel">
              <section v-if="brief.key_numbers.length" class="block">
                <h3 class="block-title">Key numbers</h3>
                <table class="numbers">
                  <thead><tr><th scope="col">Metric</th><th scope="col">Value</th><th scope="col">Source</th></tr></thead>
                  <tbody>
                    <tr v-for="(n, i) in brief.key_numbers" :key="i">
                      <td>{{ n.metric }}</td>
                      <td class="num">{{ n.value }}</td>
                      <td><a class="cite" :href="`#src-${n.source}`" :title="sourceById[n.source]?.title" @click.prevent="openSource(n.source)">S{{ n.source }}</a></td>
                    </tr>
                  </tbody>
                </table>
              </section>
              <section v-if="(brief.removed_numbers || []).length" class="block">
                <h3 class="block-title">Removed numbers <span class="block-meta">not found in any verified quote</span></h3>
                <ul class="removed">
                  <li v-for="(n, i) in brief.removed_numbers" :key="i"><span>{{ n.metric }}</span><s class="num">{{ n.value }}</s></li>
                </ul>
              </section>
              <section v-if="brief.background.length" class="block">
                <h3 class="block-title">Background</h3>
                <ul class="background">
                  <li v-for="(b, i) in brief.background" :key="i">
                    {{ b.text }}
                    <a v-for="sid in b.sources" :key="sid" class="cite" :href="`#src-${sid}`" @click.prevent="openSource(sid)">S{{ sid }}</a>
                  </li>
                </ul>
              </section>
              <section class="block">
                <h3 class="block-title">Sources</h3>
                <ul class="source-list">
                  <li v-for="s in sources" :id="`src-${s.id}`" :key="s.id">
                    <details :open="openSources.has(s.id)" @toggle="e => toggleSource(s.id, e.target.open)">
                      <summary>
                        <span class="src-id">S{{ s.id }}</span>
                        <span class="src-main">
                          <span class="src-title">{{ s.title }}</span>
                          <span class="src-domain">{{ s.domain }}</span>
                        </span>
                        <span class="pill read">{{ s.fact_count }} {{ s.fact_count === 1 ? 'fact' : 'facts' }}</span>
                      </summary>
                      <ul class="facts">
                        <li v-for="(f, j) in s.facts" :key="j">
                          <p class="fact-claim">{{ f.claim }}<span class="fact-kind">{{ f.kind }}</span></p>
                          <blockquote class="fact-quote">{{ f.quote }}</blockquote>
                        </li>
                      </ul>
                      <a class="src-link" :href="s.url" target="_blank" rel="noopener noreferrer">
                        Open source
                        <PhArrowUpRight class="icon" :size="14" />
                      </a>
                    </details>
                  </li>
                </ul>
              </section>
            </div>

            <div v-else class="tab-panel" role="tabpanel">
              <div class="md-head">
                <label for="markdown" class="field-label">brief.md</label>
                <span v-if="markdownEdited" class="edited">Edited</span>
                <span class="foot-spacer"></span>
                <button v-if="markdownEdited" type="button" class="link-btn" @click="markdown = result.markdown">Reset to generated</button>
              </div>
              <p class="field-help">This file is what the simulation is built from. Your edits are used as they are.</p>
              <textarea id="markdown" v-model="markdown" class="md-editor" spellcheck="false"></textarea>
            </div>

            <div class="launch">
              <label for="requirement" class="field-label">What the simulation should answer</label>
              <p class="field-help">Sent with the brief. Edit it if the question is not quite right.</p>
              <textarea id="requirement" v-model="requirement" class="plain-input" rows="3"></textarea>
              <div class="stage-actions">
                <button type="button" class="btn btn-primary" :disabled="!requirement.trim() || !markdown.trim()" @click="launch">
                  Build the simulation
                  <PhArrowRight class="icon arrow" :size="16" />
                </button>
                <button type="button" class="btn btn-ghost" @click="download">Download .md</button>
                <button type="button" class="btn btn-ghost" @click="startOver">Start over</button>
              </div>
            </div>
          </div>
        </Transition>
      </section>

      <aside class="rail" aria-label="Pipeline">
        <p class="rail-label">{{ stage === 'compose' ? 'How it works' : 'Progress' }}</p>
        <ol class="trail">
          <li v-for="s in railSteps" :key="s.n" class="trail-step" :class="s.state" :aria-current="s.state === 'active' ? 'step' : undefined">
            <span class="node" aria-hidden="true"></span>
            <div class="trail-body">
              <p class="trail-title"><span class="trail-n">{{ s.n }}</span>{{ s.title }}</p>
              <p class="trail-text">{{ s.text }}</p>
              <p v-if="s.detail" class="trail-detail">{{ s.detail }}</p>
            </div>
          </li>
        </ol>

      </aside>
    </main>

    <section id="history" class="history-wrap">
      <HistoryDatabase />
    </section>
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { PhArrowRight, PhArrowUpRight, PhCaretRight, PhUploadSimple } from '@phosphor-icons/vue'
import { markBriefLaunched } from '../api/history'
import HistoryDatabase from '../components/HistoryDatabase.vue'
import ChainLink from '../components/chain/ChainLink.vue'
import { getModelSettings, getResearch, grillPrompt, setModelProfile, startResearch } from '../api/research'
import { setPendingUpload } from '../store/pendingUpload'

const router = useRouter()
const route = useRoute()
const MAX_PROMPT = 4000
const STORE_KEY = 'got.landing.v1'

const examples = [
  { label: 'Prop AMM on Solana', text: 'Should our prop trading desk launch its own SOL-USDC AMM on Solana this quarter, or keep quoting through Coinbase and Jupiter?' },
  { label: 'GBP stablecoin', text: "Should a UK challenger bank issue a regulated GBP stablecoin in 2027, given the Bank of England's proposed holding limits?" },
  { label: 'Card fees for small merchants', text: 'Should a European payments company raise card fees for small merchants by 0.2 percentage points next year, or hold prices to win share?' }
]
const phases = [{ id: 'plan', label: 'Plan' }, { id: 'search', label: 'Search' }, { id: 'read', label: 'Read' }, { id: 'write', label: 'Write' }]

// state
const stage = ref('compose') // compose | grill | research | brief
const prompt = ref('')
const error = ref('')
const heading = ref(null)
const promptEl = ref(null)

const grilling = ref(false)
const grill = ref(null)
const grillFor = ref('')
const grillError = ref('')
const answers = reactive({})

const taskId = ref('')
const task = ref(null)
const researchError = ref('')
const lastSkipped = ref(false)
const startedAt = ref(0)
const now = ref(Date.now())
let pollTimer = null
let clockTimer = null

const result = ref(null)
const markdown = ref('')
const requirement = ref('')
const tab = ref('overview')
const openSources = ref(new Set())

const models = ref(null)
const modelsError = ref('')
const switching = ref(false)
const segEl = ref(null)
const segButtons = {}
const segInk = ref({ opacity: 0 })

const files = ref([])
const uploadRequirement = ref('')
const dragOver = ref(false)
const fileInput = ref(null)

// prompt
const canGrill = computed(() => prompt.value.trim().length >= 12)

function onPromptInput () {
  error.value = ''
  autosize()
}
function autosize () {
  const el = promptEl.value
  if (!el) return
  el.style.height = 'auto'
  el.style.height = `${Math.min(el.scrollHeight, 280)}px`
}
function onPromptKey (e) {
  if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) {
    e.preventDefault()
    toGrill()
  }
}
function useExample (ex) {
  prompt.value = ex.text
  error.value = ''
  nextTick(() => { autosize(); promptEl.value?.focus() })
}
function editPrompt () {
  stage.value = 'compose'
  nextTick(() => { autosize(); promptEl.value?.focus() })
}

// questions
async function toGrill (force = false) {
  const text = prompt.value.trim()
  if (text.length < 12) {
    error.value = 'Describe the decision in a sentence or two.'
    return
  }
  error.value = ''
  stage.value = 'grill'
  if (!force && grill.value && grillFor.value === text) return // same prompt: keep the questions and answers
  grilling.value = true
  grillError.value = ''
  grill.value = null
  Object.keys(answers).forEach(k => delete answers[k])
  try {
    const res = await grillPrompt(text)
    grill.value = res.data
    grillFor.value = text
    res.data.questions.forEach(q => { answers[q.id] = '' })
  } catch (e) {
    grillError.value = e.message || 'The model did not answer. Try again in a moment.'
  } finally {
    grilling.value = false
  }
}
function pick (q, option) {
  answers[q.id] = answers[q.id] === option ? '' : option
}
function focusAnswer (index) {
  const q = grill.value?.questions[index]
  if (q) document.getElementById(`answer-${q.id}`)?.focus()
}
const answeredCount = computed(() => (grill.value?.questions || []).filter(q => (answers[q.id] || '').trim()).length)

// research
async function toResearch (skip = false) {
  lastSkipped.value = skip
  const list = skip || !grill.value
    ? []
    : grill.value.questions.map(q => ({ question: q.question, answer: (answers[q.id] || '').trim() })).filter(a => a.answer)
  researchError.value = ''
  task.value = null
  taskId.value = ''
  startedAt.value = Date.now()
  stage.value = 'research'
  try {
    const res = await startResearch(prompt.value.trim(), list)
    taskId.value = res.data.task_id
    poll()
  } catch (e) {
    researchError.value = e.message || 'Could not start the research.'
  }
}
function backToQuestions () {
  stopPolling()
  if (grill.value) stage.value = 'grill'
  else editPrompt()
}
function poll () {
  stopPolling()
  const tick = async () => {
    try {
      const res = await getResearch(taskId.value)
      task.value = res.data
      if (res.data.status === 'completed') {
        stopPolling()
        finish(res.data.result)
      } else if (res.data.status === 'failed') {
        stopPolling()
        researchError.value = res.data.error || 'The research failed.'
      }
    } catch (e) {
      if (e.response?.status === 404) {
        stopPolling()
        researchError.value = 'The server restarted and lost this research job. Start it again.'
      }
    }
  }
  tick()
  pollTimer = setInterval(tick, 1500)
}
function stopPolling () {
  clearInterval(pollTimer)
  pollTimer = null
}
function finish (r) {
  result.value = r
  markdown.value = r.markdown
  requirement.value = r.requirement
  tab.value = 'overview'
  openSources.value = new Set()
  stage.value = 'brief'
}

const detail = computed(() => task.value?.progress_detail || {})
const progress = computed(() => Math.max(2, Math.min(100, task.value?.progress || 0)))
const queriesDone = computed(() => (detail.value.queries || []).filter(q => q.status === 'done').length)
const sourcesRead = computed(() => (detail.value.sources || []).filter(s => s.status === 'read').length)
function phaseState (id) {
  const order = phases.map(p => p.id)
  const current = detail.value.phase === 'done' ? order.length : Math.max(0, order.indexOf(detail.value.phase || 'plan'))
  const i = order.indexOf(id)
  if (i < current) return 'done'
  return i === current ? (researchError.value ? 'failed' : 'active') : 'todo'
}
function sourceLabel (s) {
  if (s.status === 'read') return `${s.fact_count} ${s.fact_count === 1 ? 'fact' : 'facts'}`
  return { queued: 'queued', reading: 'reading', unreadable: 'unreadable', failed: 'failed' }[s.status] || s.status
}
const elapsed = computed(() => {
  const start = task.value?.created_at ? Date.parse(task.value.created_at) : startedAt.value
  const finished = ['completed', 'failed'].includes(task.value?.status)
  const end = finished ? Date.parse(task.value.updated_at) : now.value
  const s = Math.max(0, Math.round((end - (start || end)) / 1000))
  return `${String(Math.floor(s / 60)).padStart(2, '0')}:${String(s % 60).padStart(2, '0')}`
})

// brief
const brief = computed(() => result.value?.brief || null)
const sources = computed(() => result.value?.sources || [])
const sourceById = computed(() => Object.fromEntries(sources.value.map(s => [s.id, s])))
const markdownEdited = computed(() => !!result.value && markdown.value !== result.value.markdown)
const tabs = computed(() => [
  { id: 'overview', label: 'Overview' },
  { id: 'roles', label: 'Roles', count: brief.value?.roles.length },
  { id: 'evidence', label: 'Evidence', count: sources.value.length },
  { id: 'markdown', label: 'Markdown' }
])
const letter = i => String.fromCharCode(65 + i)
function initials (name) {
  const words = String(name || '').replace(/[()]/g, '').split(/\s+/).filter(w => /^[A-Za-z0-9]/.test(w))
  return (words.length > 1 ? words[0][0] + words[1][0] : (words[0] || '?').slice(0, 2)).toUpperCase()
}
function kindLabel (kind) {
  return { person: 'Person', organisation: 'Organisation', organization: 'Organisation', group: 'Group' }[kind] || 'Group'
}
function toggleSource (id, open) {
  const next = new Set(openSources.value)
  if (open) next.add(id)
  else next.delete(id)
  openSources.value = next
}
function openSource (id) {
  toggleSource(id, true)
  nextTick(() => document.getElementById(`src-${id}`)?.scrollIntoView({ behavior: 'smooth', block: 'center' }))
}
function slug (text) {
  return String(text || 'decision').toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 48) || 'decision'
}
function launch () {
  if (taskId.value) markBriefLaunched(taskId.value).catch(() => {}) // the project card takes over in history
  const file = new File([markdown.value], `${slug(brief.value?.title)}-brief.md`, { type: 'text/markdown' })
  setPendingUpload([file], requirement.value.trim())
  clearSaved()
  router.push({ name: 'Process', params: { projectId: 'new' } })
}
function download () {
  const url = URL.createObjectURL(new Blob([markdown.value], { type: 'text/markdown' }))
  const a = document.createElement('a')
  a.href = url
  a.download = `${slug(brief.value?.title)}-brief.md`
  a.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}
function startOver () {
  stopPolling()
  stage.value = 'compose'
  grill.value = null
  grillFor.value = ''
  grillError.value = ''
  Object.keys(answers).forEach(k => delete answers[k])
  taskId.value = ''
  task.value = null
  researchError.value = ''
  result.value = null
  markdown.value = ''
  requirement.value = ''
  clearSaved()
  window.scrollTo({ top: 0, behavior: 'smooth' })
}

// upload instead
function addFiles (list) {
  files.value.push(...Array.from(list || []).filter(f => /\.(pdf|md|txt)$/i.test(f.name)))
}
function onDrop (e) {
  dragOver.value = false
  addFiles(e.dataTransfer.files)
}
function uploadStart () {
  if (!files.value.length || !uploadRequirement.value.trim()) return
  setPendingUpload(files.value, uploadRequirement.value.trim())
  clearSaved()
  router.push({ name: 'Process', params: { projectId: 'new' } })
}

// models
async function loadModels () {
  try {
    models.value = (await getModelSettings()).data
  } catch (e) {
    modelsError.value = 'Model settings are unavailable; the server default is used.'
  }
}
async function chooseProfile (id) {
  if (switching.value || models.value?.active === id) return
  switching.value = true
  try {
    models.value = (await setModelProfile(id)).data
  } catch (e) {
    error.value = e.message || 'Could not switch models.'
  } finally {
    switching.value = false
  }
}
function placeInk () {
  const btn = models.value && segButtons[models.value.active]
  if (!btn || !segEl.value) return
  segInk.value = { opacity: 1, width: `${btn.offsetWidth}px`, transform: `translateX(${btn.offsetLeft - 3}px)` }
}
watch(() => [models.value?.active, stage.value], () => nextTick(placeInk))

// rail
const railSteps = computed(() => {
  const index = { compose: 0, grill: 1, research: 2, brief: 3 }[stage.value]
  const steps = [
    { n: '01', title: 'Questions', text: 'A few sharp questions about your decision, so the research answers the right one.',
      detail: grill.value ? `${answeredCount.value} of ${grill.value.questions.length} answered` : '' },
    { n: '02', title: 'Research', text: 'Plans searches, reads the best sources and keeps only facts whose quote is on the page.',
      detail: result.value ? `${result.value.stats?.sources_read ?? sources.value.length} sources read · ${result.value.stats?.facts ?? 0} verified facts`
        : (detail.value.sources || []).length ? `${sourcesRead.value} of ${detail.value.sources.length} sources read · ${detail.value.facts || 0} facts` : '' },
    { n: '03', title: 'Brief and cast', text: 'Writes the brief and casts 8 to 12 stakeholders: competitors, customers, regulators, critics.',
      detail: brief.value ? `${brief.value.roles.length} roles · ${brief.value.key_numbers.length} sourced numbers` : '' },
    { n: '04', title: 'Simulation', text: 'The cast reacts over simulated days in Info Plaza and Topic Community.' },
    { n: '05', title: 'On the record', text: "Each round's decisions close into a Merkle block whose root is written to Solana." }
  ]
  return steps.map((s, i) => ({ ...s, state: i + 1 < index ? 'done' : i + 1 === index ? 'active' : 'todo' }))
})

function scrollToHistory () {
  document.getElementById('history')?.scrollIntoView({ behavior: 'smooth' })
}

// stage changes: focus the new heading, return to the top
watch(stage, () => {
  nextTick(() => {
    heading.value?.focus?.({ preventScroll: true })
    if (window.scrollY > 120) window.scrollTo({ top: 0, behavior: 'smooth' })
  })
})

// keep the session across reloads (this tab only)
function save () {
  try {
    sessionStorage.setItem(STORE_KEY, JSON.stringify({
      stage: stage.value, prompt: prompt.value, grill: grill.value, grillFor: grillFor.value, answers: { ...answers },
      taskId: taskId.value, lastSkipped: lastSkipped.value, result: result.value, markdown: markdown.value, requirement: requirement.value
    }))
  } catch (e) { /* storage unavailable: nothing to keep */ }
}
function clearSaved () {
  try { sessionStorage.removeItem(STORE_KEY) } catch (e) { /* ignore */ }
}
function restore () {
  let saved = null
  try { saved = JSON.parse(sessionStorage.getItem(STORE_KEY) || 'null') } catch (e) { saved = null }
  if (!saved) return
  prompt.value = saved.prompt || ''
  grill.value = saved.grill || null
  grillFor.value = saved.grillFor || ''
  Object.assign(answers, saved.answers || {})
  lastSkipped.value = !!saved.lastSkipped
  if (saved.stage === 'brief' && saved.result) {
    result.value = saved.result
    markdown.value = saved.markdown || saved.result.markdown
    requirement.value = saved.requirement || saved.result.requirement
    stage.value = 'brief'
  } else if (saved.stage === 'research' && saved.taskId) {
    taskId.value = saved.taskId
    stage.value = 'research'
    poll()
  } else if (saved.stage === 'grill' && grill.value) {
    stage.value = 'grill'
  }
}
watch([stage, prompt, grill, taskId, result, markdown, requirement, () => ({ ...answers })], save, { deep: true })

// Opened from history: /?brief=<research id>
async function openBrief (id) {
  stopPolling()
  router.replace({ path: '/' })
  try {
    const t = (await getResearch(id)).data
    prompt.value = t.metadata?.prompt || prompt.value
    taskId.value = id
    task.value = t
    researchError.value = ''
    if (t.status === 'completed' && t.result) finish(t.result)
    else if (t.status === 'failed') { stage.value = 'research'; researchError.value = t.error || 'The research failed.' }
    else { stage.value = 'research'; poll() }
  } catch (e) {
    error.value = e.message || 'Could not open that brief.'
  }
}
watch(() => route.query.brief, id => { if (id) openBrief(String(id)) })

onMounted(() => {
  if (route.query.brief) openBrief(String(route.query.brief))
  else restore()
  loadModels()
  clockTimer = setInterval(() => { now.value = Date.now() }, 1000)
  window.addEventListener('resize', placeInk)
  nextTick(autosize)
})
onBeforeUnmount(() => {
  stopPolling()
  clearInterval(clockTimer)
  window.removeEventListener('resize', placeInk)
})
</script>

<style scoped>
.landing {
  --bg: #FAFAFA;
  --surface: #FFFFFF;
  --ink: #161616;
  --ink-2: #3D3D3D;
  --muted: #6B6B6B;
  --faint: #A3A3A3;
  --line: #E8E8E8;
  --line-2: #D7D7D7;
  --wash: #F2F2F2;
  --accent: #D4531F;
  --accent-ink: #A9400F;
  --accent-soft: #FBEEE7;
  --danger: #B42318;
  --ease: cubic-bezier(0.16, 1, 0.3, 1);
  --sans: 'Space Grotesk', system-ui, sans-serif;
  --mono: 'JetBrains Mono', ui-monospace, monospace;
  min-height: 100dvh;
  background: var(--bg);
  color: var(--ink);
  font-family: var(--sans);
  font-size: 15px;
  line-height: 1.5;
}

/* top bar */
.topbar {
  position: sticky; top: 0; z-index: 20;
  height: 64px; padding: 0 40px;
  display: flex; align-items: center; justify-content: space-between;
  background: rgba(250, 250, 250, 0.86);
  backdrop-filter: saturate(1.4) blur(10px);
  border-bottom: 1px solid var(--line);
}
.wordmark {
  display: inline-flex; align-items: center; gap: 10px;
  border: 0; background: none; padding: 6px 4px; cursor: pointer;
  font: 600 17px/1 var(--sans); letter-spacing: -0.02em; color: var(--ink);
}
.mark { width: 20px; height: 20px; fill: var(--surface); stroke: var(--ink); stroke-width: 1.6; }
.mark .mark-branch { fill: var(--accent); stroke: var(--accent); }
.top-actions { display: flex; align-items: center; gap: 20px; }
.top-link { font: 500 14px var(--sans); color: var(--ink-2); text-decoration: none; }
.top-link:hover { color: var(--ink); }
.demo-link { font: 600 12px var(--mono); letter-spacing: 0.06em; color: var(--ink); border: 1px solid var(--ink); padding: 5px 8px; border-radius: 7px; transition: background 0.2s, color 0.2s; }
.demo-link:hover { background: var(--ink); color: #FAFAFA; }
.top-actions :deep(.chain-link) { height: 32px; padding: 0 10px; border-radius: 8px; border-color: var(--line-2); background: var(--surface); }
.top-actions :deep(.chain-link:hover) { border-color: var(--ink); background: var(--ink); }

/* workspace: wide stage, narrow rail */
.workspace {
  max-width: 1320px; margin: 0 auto;
  padding: 9vh 40px 72px;
  min-height: calc(100dvh - 64px);
  display: grid; grid-template-columns: minmax(0, 1fr) 320px; gap: 112px;
  align-items: start;
}
.stage-col { min-width: 0; }
.stage { max-width: 740px; }

/* type */
.eyebrow {
  display: inline-flex; align-items: center; gap: 10px;
  font: 500 12px/1 var(--mono); letter-spacing: 0.04em; color: var(--muted);
  margin-bottom: 28px;
}
.eyebrow-dot { width: 7px; height: 7px; border-radius: 50%; background: var(--accent); box-shadow: 0 0 0 4px var(--accent-soft); }
.display {
  font: 500 clamp(40px, 4.6vw, 60px)/1.02 var(--sans);
  letter-spacing: -0.04em; color: var(--ink);
  margin-bottom: 24px;
}
.display:focus, .title:focus { outline: none; }
.lede { font-size: 17px; line-height: 1.62; color: var(--ink-2); max-width: 60ch; margin-bottom: 40px; }
.kicker { font: 500 12px/1 var(--mono); letter-spacing: 0.04em; color: var(--muted); margin-bottom: 12px; }
.title { font: 500 32px/1.12 var(--sans); letter-spacing: -0.025em; }
.mono-label, .rail-label, .examples-label {
  font: 500 11.5px/1 var(--mono); letter-spacing: 0.06em; text-transform: uppercase; color: var(--muted);
}
.muted { color: var(--muted); }

/* form pieces */
.field-label { display: block; font: 500 15px/1.3 var(--sans); color: var(--ink); margin-bottom: 4px; }
.field-help { font-size: 13.5px; color: var(--muted); margin-bottom: 12px; }
.field-error { font-size: 13.5px; color: var(--danger); margin-top: 10px; }

.prompt-box {
  background: var(--surface);
  border: 1px solid var(--line-2);
  border-radius: 16px;
  box-shadow: 0 1px 0 rgba(22, 22, 22, 0.03), 0 18px 40px -26px rgba(22, 22, 22, 0.28);
  transition: border-color 0.25s var(--ease), box-shadow 0.25s var(--ease);
}
.prompt-box:focus-within { border-color: var(--ink); box-shadow: 0 0 0 4px rgba(212, 83, 31, 0.1), 0 18px 40px -26px rgba(22, 22, 22, 0.3); }
.prompt-box.invalid { border-color: var(--danger); }
.prompt-box textarea {
  display: block; width: 100%; min-height: 92px; resize: none;
  border: 0; outline: none; background: transparent;
  padding: 18px 20px 6px;
  font: 400 18px/1.5 var(--sans); color: var(--ink);
}
.prompt-box textarea::placeholder { color: var(--faint); }
.prompt-foot { display: flex; align-items: center; gap: 12px; padding: 10px 12px 12px 12px; }
.foot-spacer { flex: 1; }
.count { font: 12px var(--mono); color: var(--muted); }
.hint { display: inline-flex; gap: 4px; }
kbd {
  font: 500 11px/1 var(--mono); color: var(--muted);
  padding: 4px 6px; border: 1px solid var(--line-2); border-bottom-width: 2px; border-radius: 5px; background: var(--bg);
}

/* model switch */
.segmented {
  position: relative; display: inline-flex; padding: 3px; gap: 2px;
  background: var(--wash); border-radius: 10px;
}
.seg-ink {
  position: absolute; top: 3px; bottom: 3px; left: 3px; border-radius: 7px;
  background: var(--surface); box-shadow: 0 1px 2px rgba(22, 22, 22, 0.12), 0 0 0 1px rgba(22, 22, 22, 0.04);
  transition: transform 0.45s var(--ease), width 0.45s var(--ease), opacity 0.2s;
}
.seg {
  position: relative; z-index: 1;
  border: 0; background: none; cursor: pointer;
  padding: 7px 12px; border-radius: 7px;
  font: 500 13px/1 var(--sans); color: var(--muted);
  transition: color 0.2s;
}
.seg.on { color: var(--ink); }
.seg:hover:not(:disabled):not(.on) { color: var(--ink-2); }
.seg:disabled:not(.on) { cursor: not-allowed; opacity: 0.45; }
.seg-skeleton { width: 176px; height: 32px; border-radius: 10px; }

/* buttons */
.btn {
  display: inline-flex; align-items: center; justify-content: center; gap: 8px;
  height: 40px; padding: 0 16px; border-radius: 10px; cursor: pointer;
  font: 500 14px/1 var(--sans); white-space: nowrap;
  transition: background 0.2s, color 0.2s, border-color 0.2s, transform 0.15s var(--ease);
}
.btn:active:not(:disabled) { transform: translateY(1px) scale(0.985); }
.btn-primary { background: var(--ink); color: #FAFAFA; border: 1px solid var(--ink); }
.btn-primary:hover:not(:disabled) { background: #2B2B2B; }
.btn-primary:disabled { background: var(--line); border-color: var(--line); color: var(--faint); cursor: not-allowed; }
.btn-secondary { background: var(--surface); color: var(--ink); border: 1px solid var(--line-2); }
.btn-secondary:hover:not(:disabled) { border-color: var(--ink); }
.btn-secondary:disabled { color: var(--faint); cursor: not-allowed; }
.btn-ghost { background: transparent; color: var(--ink-2); border: 1px solid transparent; }
.btn-ghost:hover { background: var(--wash); color: var(--ink); }
.icon { flex: none; }
.btn .arrow { transition: transform 0.3s var(--ease); }
.btn:hover:not(:disabled) .arrow { transform: translateX(3px); }
.link-btn {
  border: 0; background: none; padding: 0; cursor: pointer;
  font: 500 13.5px var(--sans); color: var(--ink); text-decoration: underline; text-underline-offset: 3px; text-decoration-color: var(--line-2);
}
.link-btn:hover { text-decoration-color: var(--ink); }
button:focus-visible, a:focus-visible, summary:focus-visible, [tabindex="0"]:focus-visible {
  outline: 2px solid var(--accent); outline-offset: 2px;
}

.chip {
  border: 1px solid var(--line-2); background: var(--surface); color: var(--ink-2);
  padding: 7px 13px; border-radius: 999px; cursor: pointer;
  font: 400 13.5px/1.2 var(--sans); text-align: left;
  transition: border-color 0.2s, background 0.2s, color 0.2s, transform 0.15s var(--ease);
}
.chip:hover { border-color: var(--ink); color: var(--ink); }
.chip:active { transform: scale(0.98); }
.chip.on { background: var(--ink); border-color: var(--ink); color: #FAFAFA; }

.plain-input {
  display: block; width: 100%;
  border: 1px solid var(--line-2); border-radius: 10px; background: var(--surface);
  padding: 11px 14px; font: 400 15px/1.45 var(--sans); color: var(--ink);
  transition: border-color 0.2s, box-shadow 0.2s;
}
textarea.plain-input { resize: vertical; }
.plain-input::placeholder { color: var(--faint); }
.plain-input:focus { outline: none; border-color: var(--ink); box-shadow: 0 0 0 4px rgba(212, 83, 31, 0.1); }

/* examples */
.examples { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin-top: 22px; }
.examples-label { margin-right: 6px; }

/* upload instead */
.upload-alt { margin-top: 36px; border-top: 1px solid var(--line); padding-top: 18px; }
.upload-alt summary {
  display: inline-flex; align-items: center; gap: 6px; cursor: pointer; list-style: none;
  font: 500 14px var(--sans); color: var(--ink-2);
}
.upload-alt summary::-webkit-details-marker { display: none; }
.upload-alt summary:hover { color: var(--ink); }
.chevron { transition: transform 0.3s var(--ease); }
.upload-alt[open] .chevron { transform: rotate(90deg); }
.upload-body { display: grid; gap: 12px; margin-top: 16px; max-width: 560px; }
.dropzone {
  display: flex; align-items: center; gap: 10px; cursor: pointer;
  border: 1px dashed var(--line-2); border-radius: 12px; padding: 18px 16px;
  font-size: 14px; color: var(--muted); background: var(--surface);
  transition: border-color 0.2s, background 0.2s;
}
.dropzone:hover, .dropzone.over { border-color: var(--ink); color: var(--ink-2); }
.dropzone.over { background: var(--accent-soft); }
.file-list { list-style: none; display: grid; gap: 6px; }
.file-list li { display: flex; align-items: center; gap: 10px; font-size: 14px; }
.file-name { font-family: var(--mono); font-size: 13px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.file-size { font: 12px var(--mono); color: var(--muted); margin-right: auto; }
.upload-body .btn { justify-self: start; }

/* stage heads and blocks */
.stage-head { margin-bottom: 28px; }
.stage-head.with-aside { display: flex; align-items: flex-end; justify-content: space-between; gap: 24px; }
.timer { font: 500 14px var(--mono); color: var(--ink-2); font-variant-numeric: tabular-nums; padding-bottom: 4px; }
.block { margin-top: 36px; }
.block-title {
  display: flex; align-items: baseline; gap: 12px;
  font: 500 11.5px/1 var(--mono); letter-spacing: 0.06em; text-transform: uppercase; color: var(--muted);
  padding-bottom: 12px; border-bottom: 1px solid var(--line);
}
.block-meta { text-transform: none; letter-spacing: 0; color: var(--faint); margin-left: auto; font-variant-numeric: tabular-nums; }
.block-help { font-size: 13.5px; color: var(--muted); margin: 10px 0 0; }
.prose { font-size: 16px; line-height: 1.65; color: var(--ink-2); margin-top: 14px; max-width: 64ch; }
.prose.event { border-left: 2px solid var(--accent); padding-left: 16px; color: var(--ink); }

.stage-actions { display: flex; align-items: center; flex-wrap: wrap; gap: 10px; margin-top: 28px; }
.actions-meta { font: 12.5px var(--mono); color: var(--muted); margin-left: auto; }
.sticky-actions {
  position: sticky; bottom: 0; z-index: 5;
  margin: 8px 0 0; padding: 16px 0;
  background: linear-gradient(to bottom, rgba(250, 250, 250, 0), var(--bg) 30%);
}

.status-line { display: flex; align-items: center; gap: 10px; font-size: 14px; color: var(--ink-2); margin-top: 18px; min-height: 21px; }
.pulse-dot { width: 7px; height: 7px; border-radius: 50%; background: var(--accent); flex: none; animation: pulse 1.6s var(--ease) infinite; }

.error-panel {
  margin-top: 24px; padding: 18px 20px; border-radius: 12px;
  background: #FDF3F2; border: 1px solid #F3D3CF;
}
.error-title { font-weight: 600; color: var(--danger); margin-bottom: 4px; }
.error-text { font-size: 14px; color: var(--ink-2); }
.error-panel .stage-actions { margin-top: 14px; }

/* questions */
.understood {
  display: grid; grid-template-columns: 1fr auto; align-items: start; gap: 6px 24px;
  padding: 18px 20px; border-radius: 12px; background: var(--surface); border: 1px solid var(--line);
}
.understood .mono-label { grid-column: 1 / -1; }
.understood-text { font-size: 16px; line-height: 1.55; color: var(--ink); }
.q-list { list-style: none; margin-top: 12px; }
.q-item { display: grid; gap: 10px; padding: 24px 0; border-bottom: 1px solid var(--line); }
.q-head { display: flex; gap: 14px; align-items: baseline; }
.q-num { font: 500 12px var(--mono); color: var(--accent); flex: none; width: 24px; }
.q-text { font: 500 17px/1.4 var(--sans); color: var(--ink); }
.q-why { font-size: 14px; color: var(--muted); margin-left: 38px; }
.q-options { display: flex; flex-wrap: wrap; gap: 8px; margin-left: 38px; }
.q-item .plain-input { margin-left: 38px; width: calc(100% - 38px); }

/* research */
.progress { height: 2px; background: var(--line); border-radius: 2px; overflow: hidden; }
.progress-fill {
  display: block; height: 100%; background: var(--accent); transform-origin: left center;
  transition: transform 0.8s var(--ease);
}
.progress-fill.failed { background: var(--danger); }
.phases { list-style: none; display: flex; gap: 22px; margin-top: 14px; }
.phases li { display: inline-flex; align-items: center; gap: 8px; font: 500 12.5px var(--mono); color: var(--faint); }
.phase-dot { width: 8px; height: 8px; border-radius: 50%; border: 1.5px solid var(--line-2); }
.phases li.done { color: var(--ink-2); }
.phases li.done .phase-dot { background: var(--ink); border-color: var(--ink); }
.phases li.active { color: var(--ink); }
.phases li.active .phase-dot { background: var(--accent); border-color: var(--accent); animation: pulse 1.6s var(--ease) infinite; }
.phases li.failed { color: var(--danger); }
.phases li.failed .phase-dot { background: var(--danger); border-color: var(--danger); }

.plan-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 18px 32px; margin-top: 16px; }
.plan-grid .span { grid-column: 1 / -1; }
.plan-grid dt { font: 500 11.5px var(--mono); letter-spacing: 0.04em; color: var(--muted); margin-bottom: 4px; }
.plan-grid dd { font-size: 15px; color: var(--ink); }
.plan-skeleton { display: grid; gap: 10px; margin-top: 16px; }
.option-list { list-style: none; display: grid; gap: 6px; }
.option-list.roomy { gap: 8px; margin-top: 16px; }
.option-list li { display: flex; gap: 10px; align-items: baseline; }
.opt-key {
  font: 500 11px/1 var(--mono); color: var(--ink-2); flex: none;
  width: 20px; height: 20px; display: inline-grid; place-items: center;
  border: 1px solid var(--line-2); border-radius: 6px; background: var(--surface);
}

.rows { list-style: none; }
.row {
  display: grid; grid-template-columns: 16px minmax(0, 1fr) auto; align-items: center; gap: 12px;
  padding: 11px 0; border-bottom: 1px solid var(--line); font-size: 14px;
}
.row-dot { width: 7px; height: 7px; border-radius: 50%; background: var(--line-2); justify-self: center; transition: background 0.3s; }
.row.searching .row-dot { background: var(--accent); animation: pulse 1.6s var(--ease) infinite; }
.row.done .row-dot { background: var(--ink); }
.row-text { color: var(--ink-2); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.row.done .row-text { color: var(--ink); }
.row-meta { font: 12px var(--mono); color: var(--muted); font-variant-numeric: tabular-nums; }
.row.source { grid-template-columns: 34px minmax(0, 1fr) auto; }
.src-id { font: 500 12px var(--mono); color: var(--muted); }
.src-main { display: flex; flex-direction: column; min-width: 0; }
.src-title { color: var(--ink); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.src-domain { font: 12px var(--mono); color: var(--muted); }
.row.unreadable .src-title, .row.failed .src-title { color: var(--faint); }
.pill {
  font: 500 11.5px/1 var(--mono); padding: 5px 8px; border-radius: 6px; white-space: nowrap;
  border: 1px solid var(--line-2); color: var(--muted); background: var(--surface);
}
.pill.reading { border-color: transparent; color: var(--accent-ink); background: var(--accent-soft); position: relative; overflow: hidden; }
.pill.reading::after {
  content: ''; position: absolute; inset: 0;
  background: linear-gradient(90deg, transparent, rgba(255, 255, 255, 0.7), transparent);
  transform: translateX(-100%); animation: sweep 1.4s linear infinite;
}
.pill.read { background: var(--ink); border-color: var(--ink); color: #FAFAFA; }
.pill.unreadable, .pill.failed { border-style: dashed; color: var(--faint); }

/* brief */
.stat-row { list-style: none; display: flex; flex-wrap: wrap; gap: 8px 18px; margin-top: 16px; font-size: 14px; color: var(--muted); }
.stat-row b { font: 600 14px var(--mono); color: var(--ink); margin-right: 4px; font-variant-numeric: tabular-nums; }
.stat-row .dropped b { color: var(--accent-ink); }
.tabs { display: flex; gap: 4px; border-bottom: 1px solid var(--line); margin-top: 8px; overflow-x: auto; scrollbar-width: none; }
.tab {
  position: relative; border: 0; background: none; cursor: pointer;
  padding: 12px 12px 13px; font: 500 14px/1 var(--sans); color: var(--muted); white-space: nowrap;
  transition: color 0.2s;
}
.tab::after {
  content: ''; position: absolute; left: 10px; right: 10px; bottom: -1px; height: 2px; border-radius: 2px;
  background: var(--ink); transform: scaleX(0); transition: transform 0.35s var(--ease);
}
.tab:hover { color: var(--ink-2); }
.tab.on { color: var(--ink); }
.tab.on::after { transform: scaleX(1); }
.tab-count { font: 500 11px var(--mono); color: var(--faint); margin-left: 6px; }
.tab-panel { animation: rise 0.5s var(--ease) both; }
.tab-panel > .block:first-child { margin-top: 28px; }
.tab-panel > .block-help:first-child { margin-top: 20px; }

.assumptions { list-style: none; margin-top: 8px; }
.assumptions li { display: grid; grid-template-columns: 34px 1fr; gap: 10px; padding: 11px 0; border-bottom: 1px solid var(--line); font-size: 15px; color: var(--ink-2); }
.a-id { font: 500 12px/1.9 var(--mono); color: var(--accent); }

.roles { list-style: none; display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; margin-top: 18px; }
.role {
  padding: 18px; border-radius: 14px; background: var(--surface); border: 1px solid var(--line);
  transition: border-color 0.25s, transform 0.35s var(--ease);
}
.role:hover { border-color: var(--line-2); transform: translateY(-2px); }
.role-head { display: flex; gap: 12px; align-items: center; margin-bottom: 12px; }
.role-initials {
  width: 38px; height: 38px; border-radius: 10px; flex: none; display: grid; place-items: center;
  font: 600 13px var(--mono); color: var(--ink); background: var(--wash); border: 1px solid var(--line);
}
.role-initials.person { border-radius: 50%; }
.role-initials.organisation, .role-initials.organization { background: var(--ink); color: #FAFAFA; border-color: var(--ink); }
.role-name { font: 600 15px/1.25 var(--sans); color: var(--ink); }
.role-kind { font: 11.5px var(--mono); color: var(--muted); margin-top: 2px; }
.role-desc { font-size: 14px; line-height: 1.55; color: var(--ink-2); }
.role-dl { display: grid; gap: 8px; margin-top: 12px; padding-top: 12px; border-top: 1px dashed var(--line); }
.role-dl dt { font: 500 11px var(--mono); letter-spacing: 0.04em; color: var(--muted); }
.role-dl dd { font-size: 13.5px; line-height: 1.5; color: var(--ink-2); }

.numbers { width: 100%; border-collapse: collapse; margin-top: 4px; font-size: 14.5px; }
.numbers th { text-align: left; font: 500 11px var(--mono); letter-spacing: 0.05em; text-transform: uppercase; color: var(--faint); padding: 12px 12px 8px 0; }
.numbers td { padding: 11px 12px 11px 0; border-bottom: 1px solid var(--line); color: var(--ink-2); vertical-align: top; }
.numbers td.num { font: 500 14px var(--mono); color: var(--ink); white-space: nowrap; font-variant-numeric: tabular-nums; }
.cite {
  font: 500 11px var(--mono); color: var(--accent-ink); text-decoration: none;
  padding: 2px 5px; border-radius: 5px; background: var(--accent-soft); margin-left: 4px; white-space: nowrap;
}
.cite:hover { background: var(--accent); color: #FFF; }
.removed { list-style: none; margin-top: 4px; }
.removed li { display: flex; justify-content: space-between; gap: 16px; padding: 9px 0; border-bottom: 1px dashed var(--line); font-size: 14px; color: var(--muted); }
.removed .num { font: 500 13px var(--mono); color: var(--faint); white-space: nowrap; }
.background { list-style: none; margin-top: 6px; }
.background li { padding: 10px 0; border-bottom: 1px solid var(--line); font-size: 15px; line-height: 1.55; color: var(--ink-2); }
.source-list { list-style: none; }
.source-list > li { border-bottom: 1px solid var(--line); scroll-margin-top: 90px; }
.source-list summary {
  display: grid; grid-template-columns: 34px minmax(0, 1fr) auto; align-items: center; gap: 12px;
  padding: 12px 0; cursor: pointer; list-style: none; font-size: 14px;
}
.source-list summary::-webkit-details-marker { display: none; }
.source-list summary:hover .src-title { text-decoration: underline; text-underline-offset: 3px; text-decoration-color: var(--line-2); }
.facts { list-style: none; display: grid; gap: 14px; padding: 4px 0 12px 46px; }
.fact-claim { font-size: 14px; color: var(--ink); }
.fact-kind { font: 11px var(--mono); color: var(--muted); margin-left: 8px; }
.fact-quote { margin-top: 4px; padding-left: 12px; border-left: 2px solid var(--line-2); font-size: 13.5px; line-height: 1.55; color: var(--muted); }
.src-link {
  display: inline-flex; align-items: center; gap: 4px; margin: 0 0 14px 46px;
  font: 500 13px var(--sans); color: var(--ink); text-decoration: none;
}
.src-link:hover { text-decoration: underline; text-underline-offset: 3px; }

.md-head { display: flex; align-items: center; gap: 10px; margin-top: 24px; }
.md-head .field-label { font-family: var(--mono); font-size: 13px; margin: 0; }
.edited { font: 500 11px var(--mono); color: var(--accent-ink); background: var(--accent-soft); padding: 3px 6px; border-radius: 5px; }
.md-editor {
  display: block; width: 100%; min-height: 460px; resize: vertical;
  border: 1px solid var(--line-2); border-radius: 12px; background: var(--surface);
  padding: 16px 18px; font: 13px/1.65 var(--mono); color: var(--ink);
}
.md-editor:focus { outline: none; border-color: var(--ink); box-shadow: 0 0 0 4px rgba(212, 83, 31, 0.1); }
.launch { margin-top: 44px; padding-top: 28px; border-top: 1px solid var(--line); }

/* rail: the pipeline drawn as a commit graph */
.rail { position: sticky; top: 104px; padding-top: 6px; }
.trail { list-style: none; position: relative; margin-top: 20px; }
.trail-step { position: relative; display: grid; grid-template-columns: 13px 1fr; gap: 18px; padding-bottom: 22px; }
.trail-step::before {
  content: ''; position: absolute; left: 6px; top: 19px; bottom: -3px; width: 1px;
  background: var(--line-2); transition: background 0.5s var(--ease);
}
.trail-step:last-child::before { display: none; }
.trail-step.done::before { background: var(--ink); }
.node {
  position: relative; z-index: 1; margin-top: 4px;
  width: 13px; height: 13px; border-radius: 50%; background: var(--bg); border: 1.5px solid var(--line-2);
  transition: background 0.4s var(--ease), border-color 0.4s var(--ease);
}
.trail-step.done .node { background: var(--ink); border-color: var(--ink); }
.trail-step.active .node { background: var(--accent); border-color: var(--accent); }
.trail-step.active .node::after {
  content: ''; position: absolute; inset: -5px; border-radius: 50%; border: 1px solid var(--accent);
  animation: ring 2s var(--ease) infinite;
}
.trail-title { display: flex; align-items: baseline; gap: 10px; font: 500 15px/1.3 var(--sans); color: var(--ink-2); }
.trail-n { font: 500 11px var(--mono); color: var(--faint); }
.trail-step.active .trail-title, .trail-step.done .trail-title { color: var(--ink); }
.trail-text { font-size: 13.5px; line-height: 1.5; color: var(--muted); margin-top: 4px; }
.trail-detail { font: 500 12px var(--mono); color: var(--accent-ink); margin-top: 6px; font-variant-numeric: tabular-nums; }
.trail-step.done .trail-detail { color: var(--ink-2); }

/* history */
.history-wrap { border-top: 1px solid var(--line); background: var(--surface); padding: 24px 0 40px; scroll-margin-top: 64px; }

/* skeletons and motion */
.skeleton {
  display: block; border-radius: 6px;
  background: linear-gradient(90deg, #EDEDED 0%, #F6F6F6 50%, #EDEDED 100%); background-size: 200% 100%;
  animation: shimmer 1.4s linear infinite;
}
.sk-line { height: 16px; }
.sk-line.thin { height: 12px; }
.sk-chips { display: flex; gap: 8px; }
.sk-chip { width: 110px; height: 30px; border-radius: 999px; }
.sk-input { height: 44px; border-radius: 10px; }

.reveal { animation: rise 0.7s var(--ease) both; animation-delay: calc(var(--i, 0) * 55ms); }
.stage-enter-active, .stage-leave-active { transition: opacity 0.35s var(--ease), transform 0.45s var(--ease); }
.stage-enter-from { opacity: 0; transform: translateY(14px); }
.stage-leave-to { opacity: 0; transform: translateY(-8px); }

@keyframes rise { from { opacity: 0; transform: translateY(10px); } to { opacity: 1; transform: none; } }
@keyframes pulse { 0%, 100% { opacity: 1; transform: scale(1); } 50% { opacity: 0.45; transform: scale(0.85); } }
@keyframes ring { 0% { opacity: 0.7; transform: scale(0.7); } 100% { opacity: 0; transform: scale(1.5); } }
@keyframes shimmer { from { background-position: 200% 0; } to { background-position: -200% 0; } }
@keyframes sweep { to { transform: translateX(100%); } }

@media (prefers-reduced-motion: reduce) {
  .reveal, .tab-panel, .pulse-dot, .phases li.active .phase-dot, .row.searching .row-dot,
  .trail-step.active .node::after, .skeleton, .pill.reading::after { animation: none !important; }
  .stage-enter-active, .stage-leave-active, .seg-ink, .progress-fill { transition: none; }
}

/* narrower screens: one column, rail after the stage */
@media (max-width: 1100px) {
  .workspace { grid-template-columns: minmax(0, 1fr); gap: 56px; padding-top: 56px; }
  .rail { position: static; max-width: 740px; }
}
@media (max-width: 640px) {
  .topbar { padding: 0 16px; }
  .top-actions { gap: 12px; }
  .workspace { padding: 36px 16px 56px; }
  .display { font-size: 38px; }
  .lede { font-size: 16px; margin-bottom: 32px; }
  .title { font-size: 26px; }
  .prompt-box textarea { font-size: 16px; padding: 16px 16px 4px; }
  .prompt-foot { flex-wrap: wrap; }
  .segmented { order: -1; width: 100%; }
  .segmented .seg { flex: 1; }
  .hint { display: none; }
  .prompt-foot .btn-primary { margin-left: auto; }
  .q-why, .q-options { margin-left: 0; }
  .q-item .plain-input { margin-left: 0; width: 100%; }
  .plan-grid, .roles { grid-template-columns: minmax(0, 1fr); }
  .phases { gap: 14px; flex-wrap: wrap; }
  .actions-meta { margin-left: 0; width: 100%; }
  .facts, .src-link { padding-left: 0; margin-left: 0; }
}
</style>
