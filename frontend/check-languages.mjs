// Does every file in src/next/locales have every sentence of the page and the service? Run: node check-languages.mjs
import { readdirSync, readFileSync } from 'node:fs'

const here = (f) => readFileSync(new URL(f, import.meta.url), 'utf8')
const page = ['App.tsx', 'GoogleButton.tsx', 'MapView.tsx'].map((f) => here(`src/next/${f}`)).join('\n')
const used = new Set([...page.matchAll(/\bt`((?:[^`\\]|\\.)*)`/g)].map(([, x]) => {
  let i = 0
  return x.replace(/\$\{[^}]*\}/g, () => `{${i++}}`).replaceAll('\\`', '`')
}))
const python = here('../change/service.py') + here('../change/people.py')
const unseen = ['Starting', 'Failed', 'Done', 'No examples found', 'Are these right?', 'Comparing pictures', 'running', 'failed', 'done'] // steps the page does not show, or says itself
const said = [...python.matchAll(/(?:\b(?:message|note)=|HTTPException\(\d+, |\bstep\(|step=|" else )(f?)"([^"]{4,})"/g)]
  .map(([, , x]) => x)
  .filter((x) => !unseen.includes(x) && !x.startsWith('Real places before')) // that one is for link previews
  .map((x) => x.replace('{how}', 'warmer').replace(/\{[^}]*\}/g, '7'))
const holes = (x) => (x.match(/\{\d\}/g) ?? []).sort().join()

const wrong = []
const files = readdirSync(new URL('src/next/locales', import.meta.url))
for (const file of files) {
  const { page, service } = JSON.parse(here(`src/next/locales/${file}`))
  const patterns = Object.keys(service).map((x) => new RegExp('^' + x.replace(/[.*+?^$()|[\]\\]/g, '\\$&').replace(/\{\d\}/g, '.+') + '$'))
  const no = (why, list) => wrong.push(...list.map((x) => `${file} ${why}: ${x}`))
  no('misses, in page', [...used].filter((x) => !page[x]))
  no('misses, in service', said.filter((x) => !patterns.some((p) => p.test(x))))
  no('has a sentence nobody uses', Object.keys(page).filter((x) => !used.has(x)))
  no('has other {} than the English', Object.entries({ ...page, ...service }).filter(([en, x]) => holes(en) !== holes(x)).map(([en]) => en))
  if (!new RegExp(`\\b${file.slice(0, 2)}=\\("`).test(python)) wrong.push(`${file} misses its line in FOUND, in change/service.py`)
  if (!new RegExp(`titles=obj\\(.*\\b${file.slice(0, 2)}=STR`).test(here('../change/agent.py'))) wrong.push(`${file} is not in "titles", in change/agent.py. Then run change/titles.py for the searches that exist`)
}
console.log(wrong.join('\n') || `${files.join(', ')}: complete, with ${used.size} sentences of the page and ${said.length} of the service`)
process.exit(wrong.length ? 1 : 0)
