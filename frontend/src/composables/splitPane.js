// The graph / workbench split on every step page, with a draggable divider.
// The ratio is shared by all pages and remembered in this browser.
import { computed, ref } from 'vue'

const KEY = 'got.split'
const MIN = 0.2
const MAX = 0.8
const clamp = v => Math.min(MAX, Math.max(MIN, v))

function read () {
  try {
    const v = parseFloat(localStorage.getItem(KEY))
    return v >= MIN && v <= MAX ? v : 0.5
  } catch (e) {
    return 0.5
  }
}
function save (v) {
  try { localStorage.setItem(KEY, String(v)) } catch (e) { /* storage unavailable */ }
}
const relayout = () => setTimeout(() => window.dispatchEvent(new Event('resize')), 30) // the graph re-measures

export const splitRatio = ref(read())
export const dragging = ref(false)

export function useSplitPane (viewMode) {
  const leftPanelStyle = computed(() => {
    if (viewMode.value === 'graph') return { width: '100%', opacity: 1, transform: 'translateX(0)' }
    if (viewMode.value === 'workbench') return { width: '0%', opacity: 0, transform: 'translateX(-20px)' }
    return { width: `${splitRatio.value * 100}%`, opacity: 1, transform: 'translateX(0)' }
  })
  const rightPanelStyle = computed(() => {
    if (viewMode.value === 'workbench') return { width: '100%', opacity: 1, transform: 'translateX(0)' }
    if (viewMode.value === 'graph') return { width: '0%', opacity: 0, transform: 'translateX(20px)' }
    return { width: `${(1 - splitRatio.value) * 100}%`, opacity: 1, transform: 'translateX(0)' }
  })
  const handleStyle = computed(() => ({ left: `${splitRatio.value * 100}%` }))

  function startDrag (event) {
    const area = event.currentTarget.parentElement
    const rect = area.getBoundingClientRect()
    dragging.value = true
    const move = e => { splitRatio.value = clamp((e.clientX - rect.left) / rect.width) }
    const up = () => {
      dragging.value = false
      window.removeEventListener('pointermove', move)
      window.removeEventListener('pointerup', up)
      save(splitRatio.value)
      relayout()
    }
    window.addEventListener('pointermove', move)
    window.addEventListener('pointerup', up)
  }
  function nudge (delta) {
    splitRatio.value = clamp(splitRatio.value + delta)
    save(splitRatio.value)
    relayout()
  }
  function resetSplit () {
    splitRatio.value = 0.5
    save(0.5)
    relayout()
  }
  return { leftPanelStyle, rightPanelStyle, handleStyle, startDrag, nudge, resetSplit, dragging, splitRatio }
}
