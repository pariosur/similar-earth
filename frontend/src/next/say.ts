import i18next from 'i18next'

/** One file per language, named after its code, such as pt.json. A new file is all the page needs. The keys are the English sentences, so English has no file.
 * ponytail: every visitor downloads all of them, about 10 KB each. Load only the one that is needed when there are more than a few. */
const files = import.meta.glob<{ page: Record<string, string>; service: Record<string, string> }>('./locales/*.json', { eager: true, import: 'default' })
const resources = Object.fromEntries(Object.entries(files).map(([path, words]) => [path.slice(-7, -5), words]))
export const LANGUAGES = ['en', ...Object.keys(resources)]

const PICKED = 'language'
const picked = () => {
  try {
    return localStorage.getItem(PICKED) ?? ''
  } catch {
    return '' // private windows may not allow it
  }
}
/** A link with ?lang=es, then what they picked at the bottom of the page, then the first language of their browser that we have. */
export const LANG =
  [new URLSearchParams(location.search).get('lang') ?? '', picked(), ...navigator.languages].map((x) => x.slice(0, 2)).find((x) => LANGUAGES.includes(x)) ?? 'en'
document.documentElement.lang = LANG

export function speak(language: string) {
  const a = new URL(location.href)
  a.searchParams.delete('lang')
  try {
    localStorage.setItem(PICKED, language)
  } catch {
    a.searchParams.set('lang', language)
  }
  if (a.href === location.href) location.reload()
  else location.replace(a)
}

void i18next.init({
  lng: LANG,
  resources,
  fallbackLng: false, // a sentence without a translation stays in English
  defaultNS: 'page',
  keySeparator: false,
  nsSeparator: false,
  interpolation: { prefix: '{', suffix: '}', escapeValue: false }, // React does the escaping
  initAsync: false, // the words are here already
})

/** Our own words, in the language of the page: t`Show ${n} more` is "Show {0} more" in the files. */
export const t = (words: TemplateStringsArray, ...values: (string | number)[]) =>
  i18next.t(words.reduce((all, x, i) => `${all}{${i - 1}}${x}`), { ...values })

const service = resources[LANG]?.service ?? {}
const PATTERNS = Object.keys(service)
  .filter((en) => en.includes('{0}'))
  .map((en) => [new RegExp('^' + en.replace(/[.*+?^$()|[\]\\]/g, '\\$&').replace(/\{\d\}/g, '(.+)') + '$'), en] as const)

/** What the service says in English. Words of the agent or of other people stay as they are. */
export function say(text: string) {
  if (service[text]) return service[text]
  for (const [pattern, en] of PATTERNS) {
    const found = pattern.exec(text)
    if (found) return i18next.t(en, { ns: 'service', ...found.slice(1) })
  }
  return text
}
