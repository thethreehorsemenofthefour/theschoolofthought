<template>
  <!-- /3 Rail: the prompt on the left, history as a column on the right -->
  <div class="sot l3">
    <LandingNav sticky />
    <main class="main">
      <section class="stage">
        <h1 class="h1">Rehearse a decision<br><em>before you make it.</em></h1>
        <form
          class="box"
          :class="{ over: dragOver, invalid: !!error }"
          novalidate
          @submit.prevent="submit"
          @dragover.prevent="dragOver = true"
          @dragleave.prevent="dragOver = false"
          @drop.prevent="onDrop"
        >
          <textarea
            ref="promptEl"
            v-model="prompt"
            rows="4"
            :maxlength="MAX_PROMPT"
            placeholder="What are you deciding?"
            aria-label="What are you deciding?"
            :aria-invalid="!!error"
            @input="onInput"
            @keydown="onKey"
          ></textarea>
          <div class="foot">
            <ModelSwitch :models="models" :switching="switching" @choose="chooseProfile" />
            <Attachments :files="files" @add="addFiles" @remove="removeFile" />
            <span class="grow"></span>
            <button type="submit" class="go" :disabled="!canSubmit">
              Continue
              <PhCircleNotch v-if="busy" class="spin" :size="16" />
              <PhArrowRight v-else class="arrow" :size="16" />
            </button>
          </div>
        </form>
        <p v-if="error" class="err" role="alert">{{ error }}</p>
      </section>
      <aside id="history" class="rail"><HistoryDatabase /></aside>
    </main>
  </div>
</template>

<script setup>
import { PhArrowRight, PhCircleNotch } from '@phosphor-icons/vue'
import HistoryDatabase from '../../components/HistoryDatabase.vue'
import LandingNav from '../../components/landing/LandingNav.vue'
import ModelSwitch from '../../components/landing/ModelSwitch.vue'
import Attachments from '../../components/landing/Attachments.vue'
import { useLandingCompose } from '../../composables/landingCompose'
import './tokens.css'

const {
  MAX_PROMPT, prompt, error, busy, promptEl, files, dragOver, models, switching, canSubmit,
  onInput, onKey, addFiles, removeFile, onDrop, submit, chooseProfile
} = useLandingCompose()
</script>

<style scoped>
.main {
  max-width: 1320px; margin: 0 auto; padding: 8vh 40px 80px;
  display: grid; grid-template-columns: minmax(0, 1fr) 380px; gap: 80px; align-items: start;
}
.stage { max-width: 720px; }
.h1 {
  font: 500 clamp(38px, 4.2vw, 54px)/1.04 var(--sans); letter-spacing: -0.04em;
  margin-bottom: 32px;
}
.h1 em { font-style: normal; color: var(--muted); }

.box {
  background: var(--surface); border: 1px solid var(--ink); border-radius: 12px;
  transition: box-shadow 0.25s var(--ease), background 0.2s, border-color 0.2s;
}
.box:focus-within { box-shadow: 0 0 0 4px rgba(22, 22, 22, 0.08); }
.box.over { background: var(--accent-soft); }
.box.invalid { border-color: var(--danger); }
.box textarea {
  display: block; width: 100%; min-height: 120px; resize: none;
  border: 0; outline: none; background: transparent;
  padding: 16px 18px 8px; font-size: 17px; line-height: 1.5;
}
.foot { display: flex; flex-wrap: wrap; align-items: center; gap: 10px; padding: 10px; border-top: 1px solid var(--line); }
.foot .go { margin-left: auto; }
.go {
  display: inline-flex; align-items: center; gap: 8px;
  height: 36px; padding: 0 14px; border-radius: 8px; border: 0; cursor: pointer;
  background: var(--ink); color: var(--bg); font: 500 14px/1 var(--sans);
  transition: background 0.2s, transform 0.15s var(--ease);
}
.go:hover:not(:disabled) { background: #2B2B2B; }
.go .arrow { transition: transform 0.3s var(--ease); }
.go:hover:not(:disabled) .arrow { transform: translateX(3px); }
.go:active:not(:disabled) { transform: translateY(1px) scale(0.985); }
.go:disabled { background: var(--line); color: var(--faint); cursor: not-allowed; }

.rail { border-left: 1px solid var(--line); padding-left: 40px; min-width: 0; }
.rail :deep(.history) { padding: 0; max-width: none; }
.rail :deep(.title) { font-size: 18px; }
.rail :deep(.grid) { grid-template-columns: 1fr; }

@media (max-width: 1080px) {
  .main { grid-template-columns: 1fr; gap: 56px; padding: 6vh 24px 72px; }
  .rail { border-left: 0; padding-left: 0; border-top: 1px solid var(--line); padding-top: 32px; }
  .rail :deep(.grid) { grid-template-columns: repeat(auto-fill, minmax(280px, 1fr)); }
}
@media (max-width: 640px) { .main { padding: 5vh 16px 56px; } }
</style>
