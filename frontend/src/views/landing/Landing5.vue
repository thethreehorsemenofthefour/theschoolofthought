<template>
  <!-- /5 Band: an ink band holds the nav and heading; the box sits across its lower edge -->
  <div class="sot l5">
    <div class="band">
      <LandingNav tone="dark" />
      <div class="band-in">
        <h1 class="h1">Rehearse a decision<br><em>before you make it.</em></h1>
      </div>
    </div>
    <main class="main">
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
          rows="3"
          :maxlength="MAX_PROMPT"
          placeholder="What are you deciding?"
          aria-label="What are you deciding?"
          :aria-invalid="!!error"
          @input="onInput"
          @keydown="onKey"
        ></textarea>
        <div class="foot">
          <Attachments :files="files" @add="addFiles" @remove="removeFile" />
          <ModelSwitch :models="models" :switching="switching" @choose="chooseProfile" />
          <span class="grow"></span>
          <button type="submit" class="go" :disabled="!canSubmit">
            Continue
            <PhCircleNotch v-if="busy" class="spin" :size="16" />
            <PhArrowRight v-else class="arrow" :size="16" />
          </button>
        </div>
      </form>
      <p v-if="error" class="err" role="alert">{{ error }}</p>
    </main>
    <section id="history" class="hist"><HistoryDatabase /></section>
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
.band { background: var(--ink); color: #FAFAFA; padding-bottom: 104px; }
.band-in { max-width: 1320px; margin: 0 auto; padding: 9vh 40px 0; }
.h1 {
  max-width: 900px;
  font: 500 clamp(40px, 4.8vw, 64px)/1.02 var(--sans); letter-spacing: -0.04em; color: #FAFAFA;
}
.h1 em { font-style: normal; color: #8C8C8C; }

.main { max-width: 1320px; margin: -64px auto 0; padding: 0 40px 110px; }
.box {
  max-width: 900px;
  background: var(--surface); border: 1px solid var(--line-2); border-radius: 16px;
  box-shadow: 0 32px 64px -32px rgba(0, 0, 0, 0.45);
  transition: border-color 0.25s var(--ease), background 0.2s;
}
.box:focus-within { border-color: var(--ink); }
.box.over { background: var(--accent-soft); }
.box.invalid { border-color: var(--danger); }
.box textarea {
  display: block; width: 100%; min-height: 112px; resize: none;
  border: 0; outline: none; background: transparent;
  padding: 20px 22px 8px; font-size: 18px; line-height: 1.5;
}
.foot { display: flex; flex-wrap: wrap; align-items: center; gap: 10px; padding: 8px 12px 12px 12px; }
.foot .go { margin-left: auto; }
.go {
  display: inline-flex; align-items: center; gap: 8px;
  height: 40px; padding: 0 16px; border-radius: 10px; border: 0; cursor: pointer;
  background: var(--ink); color: var(--bg); font: 500 14px/1 var(--sans);
  transition: background 0.2s, transform 0.15s var(--ease);
}
.go:hover:not(:disabled) { background: #2B2B2B; }
.go .arrow { transition: transform 0.3s var(--ease); }
.go:hover:not(:disabled) .arrow { transform: translateX(3px); }
.go:active:not(:disabled) { transform: translateY(1px) scale(0.985); }
.go:disabled { background: var(--line); color: var(--faint); cursor: not-allowed; }

.hist { border-top: 1px solid var(--line); padding: 24px 0 40px; scroll-margin-top: 24px; }

@media (max-width: 640px) {
  .band { padding-bottom: 80px; }
  .band-in { padding: 6vh 16px 0; }
  .main { margin-top: -56px; padding: 0 16px 72px; }
  .box textarea { font-size: 16px; padding: 16px 16px 4px; }
}
</style>
