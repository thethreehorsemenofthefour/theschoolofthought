/**
 * The compose box shared by the landing variations (/1 to /5).
 * No files: asks the model its questions and hands the session to the landing (/) at the questions stage.
 * With files: the prompt is what the simulation should answer, and the files are the brief.
 */
import { computed, nextTick, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { getModelSettings, grillPrompt, setModelProfile } from '../api/research'
import { setPendingUpload } from '../store/pendingUpload'

const STORE_KEY = 'got.landing.v1'
export const MAX_PROMPT = 4000

export function useLandingCompose () {
  const router = useRouter()
  const prompt = ref('')
  const error = ref('')
  const busy = ref(false)
  const promptEl = ref(null)
  const files = ref([])
  const dragOver = ref(false)
  const models = ref(null)
  const switching = ref(false)

  const canSubmit = computed(() => prompt.value.trim().length >= 12 && !busy.value)

  function autosize (max = 320) {
    const el = promptEl.value
    if (!el) return
    el.style.height = 'auto'
    el.style.height = `${Math.min(el.scrollHeight, max)}px`
  }
  function onInput () {
    error.value = ''
    autosize()
  }
  function onKey (e) {
    if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) {
      e.preventDefault()
      submit()
    }
  }

  function addFiles (list) {
    const have = new Set(files.value.map(f => `${f.name}:${f.size}`))
    Array.from(list || [])
      .filter(f => /\.(pdf|md|txt)$/i.test(f.name) && !have.has(`${f.name}:${f.size}`))
      .forEach(f => files.value.push(f))
  }
  function removeFile (i) {
    files.value.splice(i, 1)
  }
  function onDrop (e) {
    dragOver.value = false
    addFiles(e.dataTransfer?.files)
  }

  async function submit () {
    const text = prompt.value.trim()
    if (text.length < 12) {
      error.value = 'Describe the decision in a sentence or two.'
      return
    }
    error.value = ''
    if (files.value.length) {
      setPendingUpload(files.value.slice(), text)
      try { sessionStorage.removeItem(STORE_KEY) } catch (e) { /* ignore */ }
      router.push({ name: 'Process', params: { projectId: 'new' } })
      return
    }
    busy.value = true
    try {
      const res = await grillPrompt(text)
      const answers = {}
      ;(res.data.questions || []).forEach(q => { answers[q.id] = '' })
      sessionStorage.setItem(STORE_KEY, JSON.stringify({ stage: 'grill', prompt: text, grill: res.data, grillFor: text, answers }))
      router.push('/')
    } catch (e) {
      error.value = e.message || 'The model did not answer. Try again in a moment.'
    } finally {
      busy.value = false
    }
  }

  async function loadModels () {
    try {
      models.value = (await getModelSettings()).data
    } catch (e) { /* the server default is used */ }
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

  onMounted(() => {
    loadModels()
    nextTick(autosize)
  })

  return {
    MAX_PROMPT, prompt, error, busy, promptEl, files, dragOver, models, switching, canSubmit,
    onInput, onKey, addFiles, removeFile, onDrop, submit, chooseProfile
  }
}
