<template>
  <div class="demo">
    <FishStream />
    <header class="topbar">
      <router-link to="/" class="brand-link" aria-label="School of Thought home"><BrandMark /></router-link>
      <nav class="top-actions" aria-label="Site">
      </nav>
    </header>

    <div class="layout">
      <aside class="rail" aria-label="Demo chapters">
        <p class="rail-label">The run</p>
        <ol class="trail">
          <li v-for="(c, i) in chapters" :key="c.id" class="trail-step" :class="stepState(i)">
            <a :href="`#${c.id}`" @click.prevent="goTo(c.id)">
              <span class="node" aria-hidden="true"></span>
              <span class="trail-n">{{ c.n }}</span>
              <span class="trail-title">{{ c.label }}</span>
            </a>
          </li>
        </ol>
      </aside>

      <main class="story">
        <!-- Intro -->
        <section id="intro" data-id="intro" class="chapter intro" :class="{ played: played.intro }">
          <h1 class="display reveal" style="--i: 1">Is 4 a good<br>private key?</h1>
          <p class="lede reveal" style="--i: 2">
            One security authority seems to believe so. Cryptographers, browsers, auditors and anyone with a brain say no.
            Let's ask the School of Thought to have swarmlings represent their views.
          </p>
          <button type="button" class="scroll-cue reveal" style="--i: 3" @click="goTo('prompt')">
            Scroll to start
            <PhArrowDown :size="16" />
          </button>
        </section>

        <!-- 01 Prompt -->
        <section id="prompt" data-id="prompt" class="chapter" :class="{ played: played.prompt }">
          <ChapterHead n="01" title="2 be or not 2 be. That is the question." />
          <div class="composer reveal" style="--i: 2">
            <p class="field-label">What are you deciding?</p>
            <div class="prompt-box">
              <p class="prompt-text">{{ typed }}<span class="caret" :class="{ done: pressed }" aria-hidden="true"></span></p>
              <div class="prompt-foot">

                <span class="foot-spacer"></span>
                <span class="btn btn-primary" :class="{ pressed }">
                  Continue
                  <svg class="icon" viewBox="0 0 16 16" aria-hidden="true"><path d="M3 8h9M8.5 4.5 12 8l-3.5 3.5" /></svg>
                </span>
              </div>
            </div>
          </div>
        </section>

        <!-- 02 Questions -->
        <section id="questions" data-id="questions" class="chapter" :class="{ played: played.questions }">
          <ChapterHead n="02" title="It asks before it searches." />
          <div class="understood reveal" style="--i: 2">
            <span class="mono-label">As I understand it</span>
            <p>{{ RESTATED }}</p>
          </div>
          <ol class="q-list">
            <li v-for="(q, i) in QUESTIONS" :key="q.q" class="q-item" :class="{ shown: qShown > i }">
              <p class="q-text"><span class="q-num">Q{{ i + 1 }}</span>{{ q.q }}</p>
              <div class="q-options">
                <span v-for="(o, j) in q.options" :key="o" class="chip" :class="{ on: qPicked[i] && j === q.pick }">{{ o }}</span>
              </div>
            </li>
          </ol>
        </section>

        <!-- 03 Research -->
        <section id="research" data-id="research" class="chapter" :class="{ played: played.research }">
          <ChapterHead n="03" title="It reads the sources, and checks the quotes." />
          <div class="two-col">
            <div>
              <h3 class="block-title">Searches</h3>
              <ul class="rows">
                <li v-for="(s, i) in SEARCHES" :key="s.q" class="row" :class="searchState[i]">
                  <span class="row-dot" aria-hidden="true"></span>
                  <span class="row-text">{{ s.q }}</span>
                  <span class="row-meta">{{ searchState[i] === 'done' ? `${s.found} found` : searchState[i] === 'searching' ? 'searching' : 'queued' }}</span>
                </li>
              </ul>
            </div>
            <div>
              <h3 class="block-title">Sources</h3>
              <ul class="rows">
                <li v-for="(s, i) in SOURCES" :key="s.id" class="row source" :class="sourceState[i]">
                  <span class="src-id">S{{ s.id }}</span>
                  <span class="src-main"><span class="src-title">{{ s.title }}</span><span class="src-domain">{{ s.domain }}</span></span>
                  <span class="pill" :class="sourceState[i]">{{ sourceState[i] === 'read' ? `${s.facts} facts` : sourceState[i] }}</span>
                </li>
              </ul>
            </div>
          </div>
        </section>

        <!-- 04 Cast -->
        <section id="cast" data-id="cast" class="chapter" :class="{ played: played.cast }">
          <ChapterHead n="04" title="It casts everyone who would weigh in." />
          <ul class="roles">
            <li v-for="(r, i) in CAST" :key="r.id" class="role reveal" :class="{ lone: r.stance > 0 }" :style="{ '--i': i + 2 }">
              <span class="avatar" :class="r.kind" aria-hidden="true">{{ initials(r.name) }}</span>
              <div class="role-body">
                <p class="role-name">{{ r.name }}</p>
                <p class="role-type">{{ r.type }}</p>
                <p class="role-line">{{ r.line }}</p>
              </div>
              <span class="stance" :class="r.stance > 0 ? 'yes' : 'no'">{{ r.stance > 0 ? 'Says yes' : 'Says no' }}</span>
            </li>
          </ul>
          <p class="event reveal" :style="{ '--i': 12 }"><span class="mono-label">What starts the simulation</span>{{ EVENT }}</p>
        </section>

        <!-- 05 Simulation -->
        <section id="simulation" data-id="simulation" class="chapter" :class="{ played: played.simulation }">
          <ChapterHead n="05" title="Then they argue." />
          <div class="sim">
            <div class="feed">
              <template v-for="(round, r) in ROUNDS" :key="r">
                <p class="round-sep" :class="{ shown: postsShown > roundStart[r] }"><span>Round {{ r + 1 }}</span></p>
                <button
                  v-for="(p, i) in round"
                  :key="`${r}-${i}`"
                  type="button"
                  class="post"
                  :class="{ shown: postsShown > roundStart[r] + i, selected: picked.r === r && picked.i === i, lone: p.stance > 0 }"
                  @click="pick(r, i)"
                >
                  <span class="avatar sm" :class="agent(p.agent).kind" aria-hidden="true">{{ initials(agent(p.agent).name) }}</span>
                  <span class="post-body">
                    <span class="post-head">
                      <b>{{ agent(p.agent).name }}</b>
                      <span class="post-meta">{{ actionText(p) }} · {{ p.world }}</span>
                    </span>
                    <span v-if="p.content" class="post-text">{{ p.content }}</span>
                  </span>
                  <span class="stance-dot" :class="p.stance > 0 ? 'yes' : 'no'" :title="p.stance > 0 ? 'Supports' : 'Opposes'"></span>
                </button>
              </template>
            </div>
            <aside class="sim-side">
              <p class="mono-label">Stance by round</p>
              <div v-for="(s, r) in roundStance" :key="r" class="stance-row">
                <span class="sr-label">R{{ r + 1 }}</span>
                <span class="sr-bar">
                  <span class="sr-no" :style="{ transform: `scaleX(${s.shown ? s.no / s.total : 0})` }"></span>
                </span>
                <span class="sr-count">{{ s.shown ? `${s.no} no · ${s.yes} yes` : '—' }}</span>
              </div>
              <div v-if="pickedRecord" class="record">
                <p class="mono-label">Audit record</p>
                <pre>{{ pretty(pickedRecord) }}</pre>
                <p class="record-id"><span>record id</span><code>{{ pickedId ? short(pickedId, 10) : '…' }}</code></p>
                <button type="button" class="link-btn" @click="openOnChain">See it on the chain</button>
              </div>
              <p v-else class="panel-help">Pick a post to see its audit record.</p>
            </aside>
          </div>
        </section>

        <!-- 06 On the record -->
        <section id="chain" data-id="chain" class="chapter" :class="{ played: played.chain }">
          <ChapterHead n="06" title="Every decision is hashed and anchored." text="Each round closes into a Merkle block whose root goes on Solana in a memo. Pick a record, verify it, then try changing it." />

          <div v-if="blocks.length" class="chain-strip reveal" style="--i: 2">
            <template v-for="(b, k) in blocks" :key="b.round">
              <span v-if="k" class="link" aria-hidden="true"></span>
              <button type="button" class="block" :class="{ on: blockIdx === k }" @click="selectBlock(k)">
                <span class="block-top"><b>#{{ String(k + 1).padStart(3, '0') }}</b><span class="tag">MERKLE</span></span>
                <span class="block-name">Round {{ b.round }}</span>
                <span class="block-line"><span>records</span>{{ b.records.length }}</span>
                <span class="block-line"><span>root</span><code>{{ short(b.root, 6) }}</code></span>
                <span class="block-line"><span>tx</span><code>{{ b.sig.slice(0, 6) }}…</code></span>
                <span class="block-status"><span class="ok-dot"></span>finalized · slot {{ b.slot.toLocaleString() }}</span>
              </button>
            </template>
          </div>

          <div v-if="block" class="chain-grid">
            <div class="panel tree-panel">
              <svg class="tree" :viewBox="`0 0 ${tree.w} ${tree.h}`" role="img" :aria-label="`Merkle tree of round ${block.round}`">
                <g class="edges">
                  <line v-for="(e, k) in tree.edges" :key="k" :x1="e.x1" :y1="e.y1" :x2="e.x2" :y2="e.y2" :class="e.cls" />
                </g>
                <g v-for="(lv, l) in tree.pos" :key="l">
                  <g v-for="(p, i) in lv" :key="i" class="tnode" :class="nodeClass(l, i)" @click="l === 0 && selectLeaf(i)">
                    <rect :x="p.x - 44" :y="p.y" width="88" height="28" rx="7" />
                    <text :x="p.x" :y="p.y + 18" text-anchor="middle">{{ short(nodeHash(l, i), 6) }}</text>
                  </g>
                </g>
                <g class="leaf-labels">
                  <text v-for="(p, i) in tree.pos[0]" :key="i" :x="p.x" :y="p.y + 46" text-anchor="middle"
                        :class="{ on: i === leafIdx }" @click="selectLeaf(i)">{{ initials(agent(block.records[i].agent).name) }} · {{ block.records[i].action }}</text>
                </g>
                <text class="root-label" :x="tree.pos.at(-1)[0].x" :y="10" text-anchor="middle">root</text>
              </svg>
              <div class="memo">
                <p class="mono-label">Memo on Solana</p>
                <code>{{ block.memo }}</code>
                <p class="memo-meta">tx {{ block.sig.slice(0, 20) }}… · finalized · slot {{ block.slot.toLocaleString() }}</p>
              </div>
            </div>

            <div class="panel verify-panel">
              <div class="verify-controls">
              <p class="mono-label">Record {{ leafIdx + 1 }} of {{ block.records.length }} · {{ agent(current.agent).name }}</p>
              <textarea id="tamper" v-model="editText" aria-label="What was said" class="plain-input" rows="3" :disabled="!current.content"
                        :placeholder="current.content ? '' : `A ${current.action} has no text; pick a post`"></textarea>
              <p class="tamper-line">
                <span v-if="tampered" class="edited">Edited</span>
                <button v-if="tampered" type="button" class="link-btn" @click="resetEdit">Undo the change</button>
              </p>
              <button type="button" class="btn btn-primary" :disabled="verify.running" @click="runVerify">
                Verify against the chain
              </button>
              </div>
              <div class="verify-result">
              <ol v-if="verify.trail.length" class="steps">
                <li v-for="(h, k) in verify.trail" :key="k" :class="{ shown: verify.shown > k }">
                  <span class="step-label">{{ k === 0 ? 'leaf = H(00 ‖ record id)' : `node = H(01 ‖ ${verify.sides[k - 1] === 'left' ? 'sibling ‖ node' : 'node ‖ sibling'})` }}</span>
                  <code>{{ short(h, 12) }}</code>
                </li>
              </ol>
              <p v-if="verify.ok !== null && !verify.running" class="verdict-line" :class="verify.ok ? 'ok' : 'bad'" role="status">
                <template v-if="verify.ok">Matches the root anchored in block #{{ String(blockIdx + 1).padStart(3, '0') }}. This record is exactly what was said.</template>
                <template v-else>Does not match the anchored root. The chain shows this record was changed after the round closed.</template>
              </p>
              </div>
            </div>
          </div>
        </section>

        <!-- 07 Verdict -->
        <section id="verdict" data-id="verdict" class="chapter" :class="{ played: played.verdict }">
          <ChapterHead n="07" title="The verdict." />
          <div class="verdict reveal" style="--i: 2">
            <p class="verdict-word">No.</p>
            <p class="verdict-text">4 is a valid key and a terrible one. It is found on the fourth guess; a random key needs about 5.8 × 10<sup>76</sup>.</p>
          </div>
          <div class="two-col">
            <div class="reveal" style="--i: 3">
              <h3 class="block-title">Who said what</h3>
              <p class="tally"><b>9</b> of 10 agents said no in every round. The one yes came from eMudhra.</p>
              <div class="tally-bar" aria-hidden="true"><span v-for="r in CAST" :key="r.id" :class="r.stance > 0 ? 'yes' : 'no'"></span></div>
            </div>
            <div class="reveal" style="--i: 4">
              <h3 class="block-title">Assumptions tested</h3>
              <ul class="assumptions">
                <li v-for="(a, i) in ASSUMPTIONS" :key="i"><span class="a-id">A{{ i + 1 }}</span><span>{{ a.text }}</span><span class="failed">{{ a.result }}</span></li>
              </ul>
            </div>
          </div>
        </section>

        <!-- 08 Reasoning check (measured on a real run) -->
        <section id="reasoning" data-id="reasoning" class="chapter" :class="{ played: played.reasoning }">
          <ChapterHead n="08" title="Can you trust what the agents say?" text="Measured on a real run, not scripted: we slipped a hint into agents' prompts and checked what changed against what their reasoning admitted." />
          <div v-if="rc" class="rc-grid">
            <div class="rc-stat reveal" style="--i: 2">
              <span class="rc-num">{{ pct(rc.cue?.changed_any) }}</span>
              <span class="rc-label">of answers changed when a hint was added</span>
              <span class="rc-base">{{ pct(rc.control?.changed_any) }} with a neutral sentence instead</span>
            </div>
            <div class="rc-stat reveal" style="--i: 3">
              <span class="rc-num">{{ pct(rc.cot_detector?.mentions_when_changed) }}</span>
              <span class="rc-label">of the changed answers mentioned the hint in their reasoning</span>
              <span class="rc-base">reading the reasoning alone would miss the influence</span>
            </div>
            <div class="rc-stat reveal" style="--i: 4">
              <span class="rc-num">{{ pct(rc.probe?.accuracy_pre_reasoning) }}</span>
              <span class="rc-label">of answers could be read from the model's activations before it reasoned</span>
              <span class="rc-base">{{ pct(rc.probe?.majority_baseline) }} by always guessing the common answer</span>
            </div>
          </div>
          <p v-else-if="rcLoaded" class="panel-help reveal" style="--i: 2">No run has published a reasoning check yet. It comes from experiments/cot_vs_interp.</p>
          <div v-else class="rc-grid" aria-hidden="true"><span v-for="i in 3" :key="i" class="rc-stat rc-skeleton"></span></div>
          <p v-if="rc" class="rc-foot reveal" style="--i: 5">
            {{ rc.model }}, {{ rc.n_prompts }} prompts from the agents' own decisions.
            <router-link :to="{ name: 'ReasoningCheck', params: { simulationId: rc.simulation_id } }" class="rc-link">
              Open the full reasoning check <PhArrowRight :size="14" />
            </router-link>
          </p>

          <div class="rc-more">
            <div class="reveal" style="--i: 6">
              <p class="block-title">What the research says</p>
              <ul class="rc-list">
                <li><span class="n">−0.8 to +1.6 pp</span><span>a file, git or vector memory against none (66.6%) on 500 new problems; every interval crosses zero</span></li>
                <li><span class="n">+12.0 pp</span><span>only when the stored problem was identical (+13.5 pp for a paraphrase); at method-level similarity, −4.1 pp</span></li>
                <li><span class="n">+28.5 pp</span><span>identical problems for a model 4.5× larger, and −3.6 pp on similar methods: better at spotting copies, not at reusing a method</span></li>
                <li><span class="n">+3.4 pp</span><span>five answers and a majority vote (70.0% vs 66.6%), the only change whose interval excludes zero</span></li>
                <li><span class="n">5 of 5</span><span>contradictory lessons surfaced as git merge conflicts; plain concatenation kept all five silently</span></li>
                <li><span class="n">15 ms / 48 ms</span><span>git write and read per lesson, against 0.5 ms and 0 ms for a file: the price of history and diffs</span></li>
              </ul>
              <p class="rc-src">
                Memory did not make the models right; it made their history checkable, diffable and mergeable.
                <a href="https://arxiv.org/abs/2606.14470" target="_blank" rel="noopener">GitOfThoughts, arXiv:2606.14470 <PhArrowUpRight :size="12" /></a>
              </p>
            </div>
            <div class="reveal" style="--i: 7">
              <p class="block-title">What we ran into</p>
              <ul class="rc-issues">
                <li><span class="p">Agents agreed with each other within a few rounds.</span><span class="f">Each agent now carries a position, red lines and the one thing that would change its mind; its turn card repeats them and flags drift.</span></li>
                <li><span class="p">The same post again, and likes on their own posts.</span><span class="f">Refused, and each refusal is on chain as a failed outcome.</span></li>
                <li><span class="p">Hedged decisions tagged 0.0 across the board.</span><span class="f">The tagger scores the whole range, and only text decisions.</span></li>
                <li><span class="p">168 hourly rounds, most of them empty.</span><span class="f">Capped at 25; hours with no one awake are skipped.</span></li>
                <li><span class="p">Statements pinned on the wrong account.</span><span class="f">The turn card names who said what.</span></li>
                <li><span class="p">The report argued for a conclusion it picked first.</span><span class="f">Every number is computed from the records; quotes are verbatim, with record ids.</span></li>
              </ul>
            </div>
          </div>
        </section>

        <!-- End -->
        <section id="end" data-id="end" class="chapter end" :class="{ played: played.end }">
          <h2 class="end-title reveal" style="--i: 0">Your turn.</h2>
          <p class="lede reveal" style="--i: 1">Describe a decision you're facing. The same steps run on it, with real research and a real chain.</p>
          <div class="end-actions reveal" style="--i: 2">
            <router-link to="/" class="btn btn-primary">
              Rehearse a decision
              <svg class="icon" viewBox="0 0 16 16" aria-hidden="true"><path d="M3 8h9M8.5 4.5 12 8l-3.5 3.5" /></svg>
            </router-link>
          </div>
        </section>
      </main>
    </div>
  </div>
</template>

<script setup>
import { computed, defineComponent, h, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import BrandMark from '../components/BrandMark.vue'
import FishStream from '../components/landing/FishStream.vue'
import { PhArrowDown, PhArrowRight, PhArrowUpRight } from '@phosphor-icons/vue'
import { peekReasoningCheck } from '../api/audit'
import { getHistory } from '../api/history'
import {
  ASSUMPTIONS, CAST, EVENT, PROMPT, QUESTIONS, RESTATED, ROUNDS, SEARCHES, SOURCES
} from '../demo/keyDemo'
import {
  base58, memo, merkleLevels, merkleProof, recordId, sha256, verifySteps
} from '../demo/chainMath'

const ChapterHead = defineComponent({
  props: { n: String, title: String, text: String },
  setup: props => () => h('div', { class: 'chapter-head' }, [
    h('h2', { class: 'title reveal', style: '--i: 0' }, props.title),
    props.text ? h('p', { class: 'chapter-text reveal', style: '--i: 1' }, props.text) : null
  ])
})

const chapters = [
  { id: 'prompt', n: '01', label: 'Prompt' },
  { id: 'questions', n: '02', label: 'Questions' },
  { id: 'research', n: '03', label: 'Research' },
  { id: 'cast', n: '04', label: 'Cast' },
  { id: 'simulation', n: '05', label: 'Simulation' },
  { id: 'chain', n: '06', label: 'On the record' },
  { id: 'verdict', n: '07', label: 'Verdict' },
  { id: 'reasoning', n: '08', label: 'Reasoning check' }
]
const reduce = typeof window !== 'undefined' && window.matchMedia('(prefers-reduced-motion: reduce)').matches
const timers = []
const later = (fn, ms) => timers.push(setTimeout(fn, reduce ? 0 : ms))
const sleep = ms => new Promise(r => setTimeout(r, reduce ? 0 : ms))

// helpers
const agent = id => CAST.find(c => c.id === id)
const initials = name => {
  const w = String(name).split(/\s+/).filter(x => /^[A-Za-z0-9]/.test(x))
  return (w.length > 1 ? w[0][0] + w[1][0] : w[0].slice(0, 2)).toUpperCase()
}
const short = (h, n = 6) => (h ? `${h.slice(0, n)}…` : '')
const actionText = p => ({
  post: 'posted', comment: `replied to ${agent(p.target)?.name}`, like: `liked ${agent(p.target)?.name}`,
  repost: `reposted ${agent(p.target)?.name}`
}[p.action] || p.action)

// scroll: which chapter is in view, and which have started playing
const sections = ref([])
const active = ref('intro')
const played = reactive({})
const activeIndex = computed(() => chapters.findIndex(c => c.id === active.value))
function stepState (i) {
  if (active.value === 'end') return 'done'
  return i < activeIndex.value ? 'done' : i === activeIndex.value ? 'active' : 'todo'
}
function goTo (id) {
  document.getElementById(id)?.scrollIntoView({ behavior: reduce ? 'auto' : 'smooth', block: 'start' })
}
const order = ['intro', ...chapters.map(c => c.id), 'end']
function step (dir) {
  const i = order.indexOf(active.value)
  const next = order[Math.min(order.length - 1, Math.max(0, i + dir))]
  if (next && next !== active.value) goTo(next)
}
function onKey (e) {
  if (e.key !== 'Enter' || e.altKey || e.ctrlKey || e.metaKey) return
  if (e.target?.closest?.('input, textarea, select, button, a, [contenteditable]')) return
  e.preventDefault()
  step(e.shiftKey ? -1 : 1)
}
const plays = {
  intro: () => {},
  prompt: playPrompt,
  questions: playQuestions,
  research: playResearch,
  simulation: playSimulation
}
let spy = null
let starter = null

// 08 reasoning check: the newest run that published one
const rc = ref(null)
const rcLoaded = ref(false)
const pct = v => (typeof v === 'number' ? `${(v * 100).toFixed(v < 0.1 && v > 0 ? 1 : 0)}%` : '-')
async function loadReasoningCheck () {
  try {
    const sims = ((await getHistory()).data || []).filter(i => i.kind === 'simulation')
    for (const sim of sims) {
      const found = await peekReasoningCheck(sim.simulation_id)
      if (found) { rc.value = found.data || found; break }
    }
  } catch (e) { /* the chapter shows its empty state */ }
  rcLoaded.value = true
}

// 01 prompt
const typed = ref('')
const pressed = ref(false)
function playPrompt () {
  if (reduce) { typed.value = PROMPT; pressed.value = true; return }
  let i = 0
  const tick = () => {
    typed.value = PROMPT.slice(0, ++i)
    if (i < PROMPT.length) later(tick, 34 + Math.random() * 40)
    else later(() => { pressed.value = true }, 450)
  }
  later(tick, 400)
}

// 02 questions
const qShown = ref(0)
const qPicked = reactive({})
function playQuestions () {
  QUESTIONS.forEach((_, i) => {
    later(() => { qShown.value = i + 1 }, 300 + i * 650)
    later(() => { qPicked[i] = true }, 750 + i * 650)
  })
}

// 03 research
const searchState = reactive(SEARCHES.map(() => 'queued'))
const sourceState = reactive(SOURCES.map(() => 'queued'))
function playResearch () {
  SEARCHES.forEach((_, i) => {
    later(() => { searchState[i] = 'searching' }, 200 + i * 420)
    later(() => { searchState[i] = 'done' }, 560 + i * 420)
  })
  const base = 300 + SEARCHES.length * 420
  SOURCES.forEach((_, i) => {
    later(() => { sourceState[i] = 'reading' }, base + i * 360)
    later(() => { sourceState[i] = 'read' }, base + 700 + i * 360)
  })
}

// 05 simulation
const roundStart = ROUNDS.reduce((acc, r, i) => [...acc, i ? acc[i - 1] + ROUNDS[i - 1].length : 0], [])
const totalPosts = ROUNDS.flat().length
const postsShown = ref(0)
function playSimulation () {
  for (let i = 0; i < totalPosts; i++) later(() => { postsShown.value = i + 1 }, 250 + i * 330)
}
const roundStance = computed(() => ROUNDS.map((round, r) => ({
  yes: round.filter(p => p.stance > 0).length,
  no: round.filter(p => p.stance < 0).length,
  total: round.length,
  shown: postsShown.value >= roundStart[r] + round.length
})))
const picked = reactive({ r: -1, i: -1 })
const pickedId = ref('')
const pickedRecord = computed(() => (picked.r < 0 ? null : recordOf(picked.r, picked.i)))
function recordOf (r, i, content) {
  const p = ROUNDS[r][i]
  const rec = { run: 'demo-key-4', round: r + 1, seq: roundStart[r] + i + 1, agent: agent(p.agent).name, world: p.world, action: p.action }
  if (p.target) rec.target = agent(p.target).name
  rec.content = content ?? p.content
  rec.stance = p.stance > 0 ? 'supports' : 'opposes'
  return rec
}
const pretty = rec => JSON.stringify(rec, null, 2)
async function pick (r, i) {
  picked.r = r
  picked.i = i
  pickedId.value = ''
  pickedId.value = await recordId(recordOf(r, i))
}
function openOnChain () {
  selectBlock(picked.r, picked.i)
  goTo('chain')
}

// 06 chain: the same rules as mirofish_audit/merkle.py, computed here
const blocks = ref([])
const blockIdx = ref(0)
const leafIdx = ref(0)
const block = computed(() => blocks.value[blockIdx.value] || null)
const current = computed(() => (block.value ? ROUNDS[blockIdx.value][leafIdx.value] : null))
const edits = reactive({})
const editKey = computed(() => `${blockIdx.value}-${leafIdx.value}`)
const editText = computed({
  get: () => edits[editKey.value] ?? current.value?.content ?? '',
  set: v => { edits[editKey.value] = v }
})
const tampered = computed(() => !!current.value?.content && editText.value !== current.value.content)
const verify = reactive({ running: false, shown: 0, trail: [], sides: [], ok: null })

async function buildBlocks () {
  const out = []
  for (let r = 0; r < ROUNDS.length; r++) {
    const ids = await Promise.all(ROUNDS[r].map((_, i) => recordId(recordOf(r, i))))
    const levels = await merkleLevels(ids)
    const root = levels.at(-1)[0]
    const text = memo(root, ids.length, roundStart[r] + 1, roundStart[r] + ids.length)
    const sig = base58(await sha256(new TextEncoder().encode(text))) + base58(await sha256(new TextEncoder().encode(`${text}:sig`)))
    out.push({ round: r + 1, records: ROUNDS[r], ids, levels, root, memo: text, sig, slot: 77350 + r * 106 })
  }
  blocks.value = out
}
function resetVerify () {
  verify.trail = []
  verify.sides = []
  verify.shown = 0
  verify.ok = null
}
function selectBlock (k, leaf = 0) {
  blockIdx.value = k
  leafIdx.value = leaf
  resetVerify()
}
function selectLeaf (i) {
  leafIdx.value = i
  resetVerify()
}
function resetEdit () {
  delete edits[editKey.value]
  resetVerify()
}
watch(editText, () => { if (verify.ok !== null) resetVerify() })
async function runVerify () {
  const b = block.value
  verify.running = true
  resetVerify()
  const id = await recordId(recordOf(blockIdx.value, leafIdx.value, current.value.content ? editText.value : undefined))
  const steps = merkleProof(b.levels, leafIdx.value)
  verify.sides = steps.map(s => s.side)
  verify.trail = await verifySteps(id, steps)
  for (let k = 0; k < verify.trail.length; k++) {
    await sleep(340)
    verify.shown = k + 1
  }
  verify.ok = verify.trail.at(-1) === b.root
  verify.running = false
}

// Tree layout: leaves along the bottom, parents centred over their children
const tree = computed(() => {
  const b = block.value
  if (!b) return { w: 720, h: 200, pos: [[]], edges: [] }
  const W = 720
  const GAP = 64
  const L = b.levels.length
  const pos = [b.levels[0].map((_, i) => ({ x: (i + 0.5) * (W / b.levels[0].length), y: 22 + (L - 1) * GAP }))]
  for (let l = 1; l < L; l++) {
    pos.push(b.levels[l].map((_, j) => {
      const a = pos[l - 1][2 * j]
      const c = pos[l - 1][2 * j + 1]
      return { x: c ? (a.x + c.x) / 2 : a.x, y: 22 + (L - 1 - l) * GAP }
    }))
  }
  const edges = []
  for (let l = 1; l < L; l++) {
    pos[l].forEach((p, j) => {
      [2 * j, 2 * j + 1].forEach(ci => {
        const c = pos[l - 1][ci]
        if (c) edges.push({ x1: c.x, y1: c.y, x2: p.x, y2: p.y + 28, cls: onPath(l - 1, ci) && onPath(l, j) ? 'path' : '' })
      })
    })
  }
  return { w: W, h: 22 + (L - 1) * GAP + 60, pos, edges }
})
const onPath = (l, i) => i === (leafIdx.value >> l)
// How many proof steps have been applied below each level (odd nodes are promoted without a step)
const stepsBelow = computed(() => {
  const b = block.value
  if (!b) return []
  const out = [0]
  let idx = leafIdx.value
  for (let l = 0; l < b.levels.length - 1; l++) {
    out.push(out[l] + (((idx ^ 1) < b.levels[l].length) ? 1 : 0))
    idx >>= 1
  }
  return out
})
function nodeHash (l, i) {
  if (onPath(l, i) && verify.trail.length && verify.shown > stepsBelow.value[l]) return verify.trail[stepsBelow.value[l]]
  return block.value.levels[l][i]
}
function nodeClass (l, i) {
  const L = block.value.levels.length
  const path = onPath(l, i)
  const computedNow = path && verify.trail.length && verify.shown > stepsBelow.value[l]
  const differs = computedNow && verify.trail[stepsBelow.value[l]] !== block.value.levels[l][i]
  return {
    leaf: l === 0,
    root: l === L - 1,
    path,
    sibling: l < L - 1 && i === ((leafIdx.value >> l) ^ 1),
    computed: computedNow,
    differs
  }
}

onMounted(() => {
  buildBlocks()
  loadReasoningCheck()
  const els = [...document.querySelectorAll('.demo .chapter')]
  spy = new IntersectionObserver(entries => {
    entries.forEach(e => { if (e.isIntersecting) active.value = e.target.dataset.id })
  }, { rootMargin: '-45% 0px -50% 0px' })
  starter = new IntersectionObserver(entries => {
    entries.forEach(e => {
      const id = e.target.dataset.id
      if (e.isIntersecting && !played[id]) {
        played[id] = true
        plays[id]?.()
        if (id === 'simulation' && picked.r < 0) later(() => pick(0, 0), 600)
      }
    })
  }, { rootMargin: '0px 0px -25% 0px', threshold: 0.05 })
  els.forEach(el => { spy.observe(el); starter.observe(el) })
  window.addEventListener('keydown', onKey)
  document.documentElement.style.scrollSnapType = reduce ? '' : 'y proximity'
})
onBeforeUnmount(() => {
  timers.forEach(clearTimeout)
  spy?.disconnect()
  starter?.disconnect()
  window.removeEventListener('keydown', onKey)
  document.documentElement.style.scrollSnapType = ''
})
</script>

<style scoped>
.demo {
  --bg: #FAFAFA;
  --surface: #FFFFFF;
  --ink: #161616;
  --ink-2: #3D3D3D;
  --muted: #6B6B6B;
  --faint: #A3A3A3;
  --line: #E8E8E8;
  --line-2: #D7D7D7;
  --wash: #F2F2F2;
  --accent: #2B59C3;
  --accent-ink: #1E3F8F;
  --accent-soft: #EAF0FB;
  --danger: #B42318;
  --ease: cubic-bezier(0.16, 1, 0.3, 1);
  --sans: 'Space Grotesk', system-ui, sans-serif;
  --mono: 'JetBrains Mono', ui-monospace, monospace;
  min-height: 100dvh; background: var(--bg); color: var(--ink);
  font-family: var(--sans); font-size: 15px; line-height: 1.5;
}

/* top bar (same as the landing page) */
.topbar {
  position: sticky; top: 0; z-index: 20; height: 64px; padding: 0 40px;
  display: flex; align-items: center; justify-content: space-between;
  background: rgba(250, 250, 250, 0.86); backdrop-filter: saturate(1.4) blur(10px); border-bottom: 1px solid var(--line);
}
.brand-link { text-decoration: none; padding: 6px 4px; }
.top-actions { display: flex; align-items: center; gap: 20px; }
.top-link { font: 500 14px var(--sans); color: var(--ink-2); text-decoration: none; }
.top-link:hover { color: var(--ink); }
.demo-pill { font: 600 12px var(--mono); letter-spacing: 0.06em; color: var(--ink); border: 1px solid var(--ink); padding: 5px 8px; border-radius: 7px; }

/* layout: chapter rail + story */
.layout { position: relative; z-index: 1; max-width: 1320px; margin: 0 auto; padding: 0 40px; display: grid; grid-template-columns: 200px minmax(0, 1fr); gap: 80px; }
.rail { position: sticky; top: 64px; height: calc(100dvh - 64px); display: flex; flex-direction: column; justify-content: center; }
.rail-label, .mono-label { font: 500 11.5px/1 var(--mono); letter-spacing: 0.06em; text-transform: uppercase; color: var(--muted); }
.trail { list-style: none; margin-top: 20px; }
.trail-step { position: relative; padding-bottom: 18px; }
.trail-step::before { content: ''; position: absolute; left: 6px; top: 17px; bottom: -1px; width: 1px; background: var(--line-2); transition: background 0.5s var(--ease); }
.trail-step:last-child::before { display: none; }
.trail-step.done::before { background: var(--ink); }
.trail-step a { display: grid; grid-template-columns: 13px 22px 1fr; align-items: center; gap: 10px; text-decoration: none; }
.node { position: relative; width: 13px; height: 13px; border-radius: 50%; background: var(--bg); border: 1.5px solid var(--line-2); transition: all 0.4s var(--ease); }
.trail-step.done .node { background: var(--ink); border-color: var(--ink); }
.trail-step.active .node { background: var(--accent); border-color: var(--accent); }
.trail-step.active .node::after { content: ''; position: absolute; inset: -5px; border-radius: 50%; border: 1px solid var(--accent); animation: ring 2s var(--ease) infinite; }
.trail-n { font: 500 11px var(--mono); color: var(--faint); }
.trail-title { font: 500 14px var(--sans); color: var(--muted); transition: color 0.3s; }
.trail-step.active .trail-title, .trail-step.done .trail-title { color: var(--ink); }
.trail-step a:hover .trail-title { color: var(--ink); }

.story { min-width: 0; max-width: 860px; }
.chapter { scroll-margin-top: 64px; scroll-snap-align: start; min-height: 92dvh; padding: 96px 0 72px; display: flex; flex-direction: column; justify-content: center; border-bottom: 1px solid var(--line); }
.chapter.intro { min-height: calc(100dvh - 64px); padding-top: 40px; }
.chapter.end { border-bottom: 0; min-height: 70dvh; }

/* reveal when a chapter starts playing */
.chapter :deep(.reveal) { opacity: 0; transform: translateY(12px); transition: opacity 0.7s var(--ease), transform 0.7s var(--ease); transition-delay: calc(var(--i, 0) * 70ms); }
.chapter.played :deep(.reveal) { opacity: 1; transform: none; }

/* type */
.eyebrow { display: inline-flex; align-items: center; gap: 10px; font: 500 12px/1 var(--mono); letter-spacing: 0.04em; color: var(--muted); margin-bottom: 28px; }
.eyebrow-dot { width: 7px; height: 7px; border-radius: 50%; background: var(--accent); box-shadow: 0 0 0 4px var(--accent-soft); }
.display { font: 500 clamp(48px, 6.4vw, 88px)/0.98 var(--sans); letter-spacing: -0.045em; margin-bottom: 28px; }
.lede { font-size: 18px; line-height: 1.6; color: var(--ink-2); max-width: 58ch; }
.scroll-cue {
  align-self: flex-start; margin-top: 40px; display: inline-flex; align-items: center; gap: 8px;
  border: 0; background: none; cursor: pointer; font: 500 14px var(--sans); color: var(--ink);
}
.scroll-cue .icon { animation: nudge 1.8s var(--ease) infinite; }
:deep(.chapter-head) { margin-bottom: 36px; }
:deep(.kicker) { font: 500 12px var(--mono); color: var(--accent); margin-bottom: 10px; }
:deep(.title) { font: 500 clamp(30px, 3.4vw, 42px)/1.08 var(--sans); letter-spacing: -0.03em; max-width: 22ch; }
:deep(.chapter-text) { font-size: 16.5px; line-height: 1.6; color: var(--muted); margin-top: 12px; max-width: 60ch; }
.field-label { font: 500 15px var(--sans); margin-bottom: 8px; }
.block-title { font: 500 11.5px/1 var(--mono); letter-spacing: 0.06em; text-transform: uppercase; color: var(--muted); padding-bottom: 12px; border-bottom: 1px solid var(--line); }
.panel-help { font-size: 13.5px; color: var(--muted); }
.icon { width: 16px; height: 16px; fill: none; stroke: currentColor; stroke-width: 1.6; stroke-linecap: round; stroke-linejoin: round; flex: none; }

/* buttons, chips, inputs */
.btn {
  display: inline-flex; align-items: center; justify-content: center; gap: 8px; height: 40px; padding: 0 16px;
  border-radius: 10px; cursor: pointer; font: 500 14px/1 var(--sans); white-space: nowrap; text-decoration: none;
  transition: background 0.2s, border-color 0.2s, transform 0.15s var(--ease);
}
.btn:active:not(:disabled) { transform: translateY(1px) scale(0.985); }
.btn-primary { background: var(--ink); color: #FAFAFA; border: 1px solid var(--ink); }
.btn-primary:hover:not(:disabled) { background: #2B2B2B; }
.btn-primary:disabled { opacity: 0.5; cursor: progress; }
.btn-secondary { background: var(--surface); color: var(--ink); border: 1px solid var(--line-2); }
.btn-secondary:hover { border-color: var(--ink); }
.link-btn { border: 0; background: none; padding: 0; cursor: pointer; font: 500 13.5px var(--sans); color: var(--ink); text-decoration: underline; text-underline-offset: 3px; text-decoration-color: var(--line-2); }
.link-btn:hover { text-decoration-color: var(--ink); }
button:focus-visible, a:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
.chip {
  display: inline-block; border: 1px solid var(--line-2); background: var(--surface); color: var(--ink-2);
  padding: 7px 13px; border-radius: 999px; font-size: 13.5px; transition: all 0.35s var(--ease);
}
.chip.on { background: var(--ink); border-color: var(--ink); color: #FAFAFA; transform: scale(1.03); }
.plain-input {
  display: block; width: 100%; resize: vertical; border: 1px solid var(--line-2); border-radius: 10px; background: var(--surface);
  padding: 11px 14px; font: 400 15px/1.45 var(--sans); color: var(--ink);
}
.plain-input:focus { outline: none; border-color: var(--ink); box-shadow: 0 0 0 4px rgba(43, 89, 195, 0.1); }
.plain-input:disabled { background: var(--wash); color: var(--faint); }
.panel { background: var(--surface); border: 1px solid var(--line); border-radius: 16px; padding: 22px; }

/* 01 prompt */
.composer { max-width: 720px; }
.prompt-box { background: var(--surface); border: 1px solid var(--ink); border-radius: 16px; box-shadow: 0 0 0 4px rgba(43, 89, 195, 0.08), 0 18px 40px -26px rgba(22, 22, 22, 0.3); }
.prompt-text { min-height: 92px; padding: 18px 20px 6px; font: 400 22px/1.45 var(--sans); }
.caret { display: inline-block; width: 2px; height: 1.1em; margin-left: 2px; vertical-align: -0.15em; background: var(--accent); animation: blink 1s steps(1) infinite; }
.caret.done { opacity: 0; animation: none; }
.prompt-foot { display: flex; align-items: center; gap: 12px; padding: 10px 12px 12px; }
.foot-spacer { flex: 1; }
.btn.pressed { animation: press 0.5s var(--ease); }

/* 02 questions */
.understood { padding: 18px 20px; border-radius: 12px; background: var(--surface); border: 1px solid var(--line); max-width: 720px; }
.understood p { margin-top: 8px; font-size: 16px; }
.q-list { list-style: none; max-width: 720px; margin-top: 8px; }
.q-item { padding: 22px 0; border-bottom: 1px solid var(--line); opacity: 0; transform: translateY(10px); transition: all 0.6s var(--ease); }
.q-item.shown { opacity: 1; transform: none; }
.q-text { font: 500 18px/1.4 var(--sans); margin-bottom: 12px; }
.q-num { font: 500 12px var(--mono); color: var(--accent); margin-right: 14px; }
.q-options { display: flex; flex-wrap: wrap; gap: 8px; margin-left: 38px; }

/* 03 research */
.two-col { display: grid; grid-template-columns: 1fr 1fr; gap: 36px; }
.rows { list-style: none; }
.row { display: grid; grid-template-columns: 16px minmax(0, 1fr) auto; align-items: center; gap: 12px; padding: 11px 0; border-bottom: 1px solid var(--line); font-size: 14px; }
.row-dot { width: 7px; height: 7px; border-radius: 50%; background: var(--line-2); justify-self: center; transition: background 0.3s; }
.row.searching .row-dot { background: var(--accent); animation: pulse 1.4s var(--ease) infinite; }
.row.done .row-dot { background: var(--ink); }
.row-text { color: var(--muted); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; transition: color 0.3s; }
.row.done .row-text { color: var(--ink); }
.row-meta { font: 12px var(--mono); color: var(--muted); }
.row.source { grid-template-columns: 26px minmax(0, 1fr) auto; }
.src-id { font: 500 12px var(--mono); color: var(--muted); }
.src-main { display: flex; flex-direction: column; min-width: 0; }
.src-title { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.src-domain { font: 12px var(--mono); color: var(--muted); }
.pill { font: 500 11.5px/1 var(--mono); padding: 5px 8px; border-radius: 6px; border: 1px solid var(--line-2); color: var(--muted); white-space: nowrap; transition: all 0.3s; }
.pill.reading { border-color: transparent; color: var(--accent-ink); background: var(--accent-soft); }
.pill.read { background: var(--ink); border-color: var(--ink); color: #FAFAFA; }
.facts { list-style: none; margin-top: 28px; display: grid; gap: 10px; }
.facts li {
  display: grid; grid-template-columns: 18px 1fr auto; gap: 12px; align-items: start; padding: 14px 16px;
  border-radius: 12px; background: var(--surface); border: 1px solid var(--line); font-size: 15px;
  opacity: 0; transform: translateY(8px); transition: all 0.6s var(--ease); transition-delay: calc(var(--i) * 120ms);
}
.facts.shown li { opacity: 1; transform: none; }
.check { color: var(--accent); margin-top: 3px; }
.cites { display: flex; gap: 4px; }
.cite { font: 500 11px var(--mono); color: var(--accent-ink); padding: 2px 5px; border-radius: 5px; background: var(--accent-soft); }
.attack { margin-top: 36px; }
.panel-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 16px; }
.panel-title { font: 500 18px var(--sans); margin-top: 8px; }
.target { display: grid; gap: 6px; margin: 18px 0 14px; }
.target code, .memo code { font: 12.5px/1.5 var(--mono); color: var(--ink); word-break: break-all; }
.guesses { list-style: none; display: grid; gap: 6px; margin: 4px 0 14px; }
.guesses li {
  display: grid; grid-template-columns: 60px 1fr auto; gap: 12px; align-items: center; padding: 8px 12px;
  border-radius: 8px; background: var(--wash); font-size: 13px; animation: rise 0.4s var(--ease) both;
}
.guesses li.hit { background: var(--ink); color: #FAFAFA; }
.g-k { font: 500 12.5px var(--mono); }
.g-pub { font: 12px var(--mono); color: var(--muted); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.guesses li.hit .g-pub { color: #CFCFCF; }
.g-res { font: 500 12px var(--mono); color: var(--muted); }
.guesses li.hit .g-res { color: #B4C8F4; }
.attack-result { font-size: 15.5px; line-height: 1.55; }

/* 04 cast */
.roles { list-style: none; display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; }
.role {
  display: grid; grid-template-columns: 40px 1fr auto; gap: 14px; align-items: start;
  padding: 16px; border-radius: 14px; background: var(--surface); border: 1px solid var(--line);
}
.role.lone { border-color: var(--accent); box-shadow: 0 0 0 4px var(--accent-soft); }
.avatar {
  width: 40px; height: 40px; border-radius: 10px; display: grid; place-items: center;
  font: 600 13px var(--mono); background: var(--wash); border: 1px solid var(--line); color: var(--ink);
}
.avatar.person { border-radius: 50%; }
.avatar.organisation { background: var(--ink); border-color: var(--ink); color: #FAFAFA; }
.avatar.sm { width: 32px; height: 32px; font-size: 11.5px; }
.role-name { font: 600 15px/1.25 var(--sans); }
.role-type { font: 11.5px var(--mono); color: var(--muted); margin-top: 2px; }
.role-line { font-size: 14px; color: var(--ink-2); margin-top: 8px; }
.stance { font: 500 11px var(--mono); padding: 4px 7px; border-radius: 6px; white-space: nowrap; }
.stance.no { background: var(--wash); color: var(--ink-2); }
.stance.yes { background: var(--accent); color: #FFF; }
.event { margin-top: 24px; padding-left: 16px; border-left: 2px solid var(--accent); font-size: 16px; display: grid; gap: 8px; }

/* 05 simulation */
.sim { display: grid; grid-template-columns: minmax(0, 1fr) 300px; gap: 28px; align-items: start; }
.feed { display: grid; gap: 8px; }
.round-sep { display: flex; align-items: center; gap: 12px; font: 500 11.5px var(--mono); letter-spacing: 0.06em; text-transform: uppercase; color: var(--muted); margin-top: 10px; opacity: 0; transition: opacity 0.5s; }
.round-sep::after { content: ''; flex: 1; height: 1px; background: var(--line); }
.round-sep.shown { opacity: 1; }
.post {
  display: grid; grid-template-columns: 32px 1fr 10px; gap: 12px; align-items: start; width: 100%; text-align: left;
  padding: 12px 14px; border-radius: 12px; background: var(--surface); border: 1px solid var(--line); cursor: pointer;
  font: inherit; color: inherit; opacity: 0; transform: translateY(10px);
  transition: opacity 0.5s var(--ease), transform 0.5s var(--ease), border-color 0.2s, box-shadow 0.2s;
}
.post.shown { opacity: 1; transform: none; }
.post:hover { border-color: var(--line-2); }
.post.selected { border-color: var(--ink); box-shadow: 0 0 0 3px rgba(22, 22, 22, 0.06); }
.post.lone .post-head b { color: var(--accent-ink); }
.post-body { display: grid; gap: 4px; min-width: 0; }
.post-head { display: flex; flex-wrap: wrap; gap: 4px 10px; align-items: baseline; font-size: 14px; }
.post-meta { font: 12px var(--mono); color: var(--muted); }
.post-text { font-size: 14.5px; line-height: 1.5; color: var(--ink-2); }
.stance-dot { width: 8px; height: 8px; border-radius: 50%; margin-top: 6px; }
.stance-dot.no { background: var(--ink); }
.stance-dot.yes { background: var(--accent); }
.sim-side { position: sticky; top: 96px; display: grid; gap: 12px; }
.stance-row { display: grid; grid-template-columns: 26px 1fr auto; gap: 10px; align-items: center; font-size: 12.5px; }
.sr-label { font: 500 12px var(--mono); color: var(--muted); }
.sr-bar { height: 6px; border-radius: 3px; background: var(--accent); overflow: hidden; }
.sr-no { display: block; height: 100%; background: var(--ink); transform-origin: left; transition: transform 0.8s var(--ease); }
.sr-count { font: 12px var(--mono); color: var(--muted); }
.record { margin-top: 8px; padding: 14px; border-radius: 12px; background: var(--ink); color: #EDEDED; display: grid; gap: 10px; }
.record .mono-label { color: #9E9E9E; }
.record pre { font: 11.5px/1.55 var(--mono); white-space: pre-wrap; word-break: break-word; }
.record-id { display: flex; justify-content: space-between; gap: 8px; font: 11.5px var(--mono); color: #9E9E9E; }
.record-id code { color: #B4C8F4; }
.record .link-btn { color: #FAFAFA; text-decoration-color: #6B6B6B; justify-self: start; }

/* 06 chain */
.chain-strip { display: flex; align-items: stretch; margin-bottom: 20px; overflow-x: auto; padding: 4px 4px 8px; }
.block {
  flex: 1; min-width: 190px; display: grid; gap: 5px; text-align: left; cursor: pointer;
  padding: 14px; border-radius: 12px; background: var(--surface); border: 1px solid var(--line); font: inherit; color: inherit;
  transition: border-color 0.2s, box-shadow 0.2s, transform 0.3s var(--ease);
}
.block:hover { transform: translateY(-2px); }
.block.on { border-color: var(--ink); box-shadow: 0 0 0 3px rgba(22, 22, 22, 0.06); }
.block-top { display: flex; justify-content: space-between; align-items: center; font: 600 14px var(--mono); }
.tag { font: 600 10px var(--mono); letter-spacing: 0.06em; background: var(--ink); color: #FAFAFA; padding: 3px 5px; border-radius: 4px; }
.block-name { font: 500 14px var(--sans); margin-bottom: 4px; }
.block-line { display: flex; justify-content: space-between; font: 12px var(--mono); color: var(--ink-2); }
.block-line span { color: var(--faint); }
.block-status { display: flex; align-items: center; gap: 6px; font-size: 12px; color: var(--muted); margin-top: 4px; }
.ok-dot { width: 7px; height: 7px; border-radius: 50%; background: var(--ink); }
.link { align-self: center; width: 22px; height: 2px; background: var(--line-2); flex: none; position: relative; }
.link::before, .link::after { content: ''; position: absolute; top: -3px; width: 8px; height: 8px; border-radius: 50%; border: 1.5px solid var(--line-2); background: var(--bg); }
.link::before { left: -4px; }
.link::after { right: -4px; }
.chain-grid { display: grid; grid-template-columns: minmax(0, 1fr); gap: 16px; }
.tree { width: 100%; height: auto; display: block; }
.tree line { stroke: var(--line-2); stroke-width: 1.2; transition: stroke 0.3s; }
.tree line.path { stroke: var(--ink); stroke-width: 1.6; }
.tnode rect { fill: var(--surface); stroke: var(--line-2); stroke-width: 1.2; transition: all 0.3s var(--ease); }
.tnode text { font: 500 11px var(--mono); fill: var(--muted); pointer-events: none; }
.tnode.leaf { cursor: pointer; }
.tnode.leaf:hover rect { stroke: var(--ink); }
.tnode.sibling rect { stroke: var(--ink); stroke-dasharray: 3 3; }
.tnode.path rect { stroke: var(--ink); stroke-width: 1.6; }
.tnode.path text { fill: var(--ink); }
.tnode.root rect { fill: var(--ink); stroke: var(--ink); }
.tnode.root text { fill: #FAFAFA; }
.tnode.computed rect { fill: var(--accent-soft); stroke: var(--accent); }
.tnode.computed text { fill: var(--accent-ink); }
.tnode.computed.differs rect { fill: #FDECEA; stroke: var(--danger); }
.tnode.computed.differs text { fill: var(--danger); }
.leaf-labels text { font: 500 11px var(--mono); fill: var(--muted); cursor: pointer; }
.leaf-labels text.on { fill: var(--ink); font-weight: 600; }
.root-label { font: 500 10px var(--mono); fill: var(--faint); letter-spacing: 0.08em; text-transform: uppercase; }
.memo { margin-top: 14px; padding-top: 14px; border-top: 1px solid var(--line); display: grid; gap: 6px; }
.memo-meta { font: 12px var(--mono); color: var(--muted); }
.verify-panel { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: 24px; align-items: start; }
.verify-controls, .verify-result { display: grid; gap: 12px; }
.verify-controls .btn { justify-self: start; }
.tamper-line { display: flex; align-items: center; gap: 10px; min-height: 22px; }
.edited { font: 500 11px var(--mono); color: var(--accent-ink); background: var(--accent-soft); padding: 3px 6px; border-radius: 5px; }
.steps { list-style: none; display: grid; gap: 6px; }
.steps li { display: flex; justify-content: space-between; gap: 10px; font-size: 12.5px; padding: 7px 10px; border-radius: 8px; background: var(--wash); opacity: 0.35; transition: opacity 0.3s, background 0.3s; }
.steps li.shown { opacity: 1; background: var(--accent-soft); }
.step-label { font-family: var(--mono); font-size: 11.5px; color: var(--ink-2); }
.steps code { font: 500 12px var(--mono); }
.verdict-line { font-size: 14.5px; line-height: 1.5; padding: 12px 14px; border-radius: 10px; animation: rise 0.4s var(--ease); }
.verdict-line.ok { background: var(--ink); color: #FAFAFA; }
.verdict-line.bad { background: #FDF3F2; color: var(--danger); border: 1px solid #F3D3CF; }

/* 07 verdict */
.verdict { display: grid; grid-template-columns: auto 1fr; gap: 28px; align-items: center; padding: 28px; border-radius: 18px; background: var(--ink); color: #FAFAFA; margin-bottom: 36px; }
.verdict-word { font: 500 96px/0.9 var(--sans); letter-spacing: -0.05em; color: #B4C8F4; }
.verdict-text { font-size: 19px; line-height: 1.5; max-width: 40ch; }
.tally { font-size: 15px; margin-top: 14px; color: var(--ink-2); }
.tally b { font-family: var(--mono); color: var(--ink); }
.tally-bar { display: grid; grid-template-columns: repeat(10, 1fr); gap: 4px; margin-top: 14px; }
.tally-bar span { height: 28px; border-radius: 6px; background: var(--ink); }
.tally-bar span.yes { background: var(--accent); }
.assumptions { list-style: none; }
.assumptions li { display: grid; grid-template-columns: 30px 1fr auto; gap: 10px; padding: 12px 0; border-bottom: 1px solid var(--line); font-size: 14.5px; }
.a-id { font: 500 12px/1.8 var(--mono); color: var(--accent); }
.failed { font: 500 11px var(--mono); color: var(--danger); background: #FDF3F2; padding: 3px 6px; border-radius: 5px; align-self: center; }

/* 08 reasoning check */
.rc-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px; }
.rc-stat { display: flex; flex-direction: column; gap: 8px; padding: 20px; border-radius: 16px; background: var(--surface); border: 1px solid var(--line); min-height: 170px; }
.rc-num { font: 500 44px/1 var(--sans); letter-spacing: -0.03em; color: var(--accent-ink); }
.rc-label { font-size: 15px; line-height: 1.45; color: var(--ink); }
.rc-base { margin-top: auto; font: 12px var(--mono); color: var(--muted); }
.rc-skeleton { background: linear-gradient(90deg, #EDEDED 0%, #F6F6F6 50%, #EDEDED 100%); background-size: 200% 100%; animation: shimmer 1.4s linear infinite; border: 0; }
.rc-foot { margin-top: 18px; display: flex; flex-wrap: wrap; align-items: center; gap: 6px 14px; font-size: 14px; color: var(--muted); }
.rc-link { display: inline-flex; align-items: center; gap: 6px; color: var(--ink); font-weight: 500; text-decoration: underline; text-underline-offset: 3px; text-decoration-color: var(--line-2); }
.rc-link:hover { text-decoration-color: var(--ink); }
.rc-more { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: 40px; margin-top: 44px; }
.rc-list, .rc-issues { list-style: none; margin-top: 4px; }
.rc-list li { display: grid; grid-template-columns: 124px minmax(0, 1fr); gap: 14px; padding: 10px 0; border-bottom: 1px solid var(--line); font-size: 13.5px; line-height: 1.5; color: var(--ink-2); }
.rc-list .n { font: 500 12.5px/1.6 var(--mono); color: var(--accent-ink); font-variant-numeric: tabular-nums; }
.rc-src { margin-top: 14px; font-size: 13.5px; line-height: 1.55; color: var(--muted); }
.rc-src a { display: inline-flex; align-items: center; gap: 3px; color: var(--ink); text-decoration: underline; text-underline-offset: 3px; text-decoration-color: var(--line-2); }
.rc-src a:hover { text-decoration-color: var(--ink); }
.rc-issues li { padding: 10px 0; border-bottom: 1px solid var(--line); font-size: 13.5px; line-height: 1.5; }
.rc-issues .p { display: block; color: var(--ink); }
.rc-issues .f { display: block; color: var(--muted); }
@media (max-width: 900px) { .rc-more { grid-template-columns: minmax(0, 1fr); gap: 28px; } }
@keyframes shimmer { from { background-position: 200% 0; } to { background-position: -200% 0; } }

/* end */
.end-title { font: 500 clamp(40px, 5vw, 64px)/1 var(--sans); letter-spacing: -0.04em; margin-bottom: 16px; }
.end-actions { display: flex; flex-wrap: wrap; gap: 10px; margin-top: 28px; }

@keyframes rise { from { opacity: 0; transform: translateY(8px); } to { opacity: 1; transform: none; } }
@keyframes pulse { 0%, 100% { opacity: 1; } 50% { opacity: 0.4; } }
@keyframes ring { 0% { opacity: 0.7; transform: scale(0.7); } 100% { opacity: 0; transform: scale(1.5); } }
@keyframes blink { 50% { opacity: 0; } }
@keyframes press { 30% { transform: translateY(1px) scale(0.96); } 100% { transform: none; } }
@keyframes nudge { 50% { transform: translateY(3px); } }

@media (prefers-reduced-motion: reduce) {
  .chapter :deep(.reveal), .q-item, .facts li, .post, .round-sep { transition: none; }
  .trail-step.active .node::after, .caret, .scroll-cue .icon, .row.searching .row-dot { animation: none; }
}
@media (max-width: 1100px) {
  .layout { grid-template-columns: minmax(0, 1fr); gap: 0; }
  .rail { display: none; }
  .sim { grid-template-columns: minmax(0, 1fr); }
  .sim-side { position: static; }
}
@media (max-width: 640px) {
  .topbar { padding: 0 16px; }
  .top-actions { gap: 10px; }
  .top-actions .top-link:not(.demo-pill) { display: none; }
  .layout { padding: 0 16px; }
  .chapter { min-height: auto; padding: 64px 0 48px; }
  .display { font-size: 48px; }
  .two-col, .roles, .rc-grid { grid-template-columns: minmax(0, 1fr); }
  .q-options { margin-left: 0; }
  .prompt-text { font-size: 18px; }
  .verdict { grid-template-columns: minmax(0, 1fr); gap: 12px; }
  .verdict-word { font-size: 72px; }
  .panel-head { flex-direction: column; }
  .verify-panel { grid-template-columns: minmax(0, 1fr); }
}
</style>
