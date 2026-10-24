import { createI18n } from 'vue-i18n'
import languages from '../../../locales/languages.json'

const localeFiles = import.meta.glob('../../../locales/!(languages).json', { eager: true })

const messages = {}
const availableLocales = []

for (const path in localeFiles) {
  const key = path.match(/\/([^/]+)\.json$/)[1]
  if (languages[key]) {
    messages[key] = localeFiles[path].default
    availableLocales.push({ key, label: languages[key].label })
  }
}

const DEFAULT_LOCALE = 'en'

// Use the saved preference only if that locale still exists (e.g. an old
// saved 'zh' falls back to English instead of rendering raw keys).
let savedLocale = null
try {
  savedLocale = localStorage.getItem('locale')
} catch (e) {
  savedLocale = null
}
const initialLocale = savedLocale && messages[savedLocale] ? savedLocale : DEFAULT_LOCALE
if (savedLocale && savedLocale !== initialLocale) {
  try {
    localStorage.setItem('locale', initialLocale)
  } catch (e) {
    // ignore storage errors
  }
}
if (typeof document !== 'undefined') {
  document.documentElement.lang = initialLocale
}

const i18n = createI18n({
  legacy: false,
  locale: initialLocale,
  fallbackLocale: DEFAULT_LOCALE,
  messages
})

export { availableLocales }
export default i18n
