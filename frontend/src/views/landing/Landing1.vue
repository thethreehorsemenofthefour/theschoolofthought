<template>
  <!-- /1 Column: one centred column, the box carries every control -->
  <div class="sot l1">
    <FishStream />
    <LandingNav />
    <main class="main">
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
          <button type="submit" class="go" :disabled="!canSubmit" aria-label="Continue">
            <PhCircleNotch v-if="busy" class="spin" :size="18" />
            <PhArrowRight v-else :size="18" />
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
import FishStream from '../../components/landing/FishStream.vue'
import { useLandingCompose } from '../../composables/landingCompose'
import './tokens.css'

const {
  MAX_PROMPT, prompt, error, busy, promptEl, files, dragOver, models, switching, canSubmit,
  onInput, onKey, addFiles, removeFile, onDrop, submit, chooseProfile
} = useLandingCompose()
</script>

<style scoped>
.l1 > :not(.stream) { position: relative; z-index: 1; }
.main { max-width: 760px; margin: 0 auto; padding: 14vh 24px 110px; text-align: center; }
.h1 {
  font: 500 clamp(40px, 5vw, 60px)/1.02 var(--sans); letter-spacing: -0.04em;
  margin-bottom: 40px;
}
.h1 em { font-style: normal; color: var(--muted); }

.box {
  text-align: left;
  background: var(--surface); border: 1px solid var(--line-2); border-radius: 20px;
  box-shadow: 0 1px 0 rgba(22, 22, 22, 0.03), 0 24px 56px -30px rgba(22, 22, 22, 0.35);
  transition: border-color 0.25s var(--ease), box-shadow 0.25s var(--ease), background 0.2s;
}
.box:focus-within { border-color: var(--ink); box-shadow: 0 0 0 4px rgba(212, 83, 31, 0.1), 0 18px 40px -26px rgba(22, 22, 22, 0.3); }
.box.over { border-color: var(--ink); background: var(--accent-soft); }
.box.invalid { border-color: var(--danger); }
.box textarea {
  display: block; width: 100%; min-height: 96px; resize: none;
  border: 0; outline: none; background: transparent;
  padding: 18px 20px 6px; font-size: 18px; line-height: 1.5;
}
.foot { display: flex; flex-wrap: wrap; align-items: center; gap: 10px; padding: 8px 10px 10px 10px; }
.foot .go { margin-left: auto; }
.go {
  display: inline-flex; align-items: center; justify-content: center;
  width: 40px; height: 40px; border-radius: 50%; border: 0; cursor: pointer;
  background: var(--ink); color: var(--bg);
  transition: background 0.2s, transform 0.15s var(--ease);
}
.go:hover:not(:disabled) { background: #2B2B2B; }
.go:active:not(:disabled) { transform: scale(0.96); }
.go:disabled { background: var(--line); color: var(--faint); cursor: not-allowed; }

.hist { border-top: 1px solid var(--line); padding: 24px 0 40px; scroll-margin-top: 24px; }

@media (max-width: 640px) {
  .main { padding: 10vh 16px 72px; }
  .box textarea { font-size: 16px; padding: 16px 16px 4px; }
}
</style>
