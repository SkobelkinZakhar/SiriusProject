import {m as useRouter,o as onMounted,d as element} from './index-DhYhfS3T.js'

const stylesheet = new URL('./survey-v2.css', import.meta.url).href

export function node(tag, name, text) {
  const result = document.createElement(tag)
  if (name) result.className = name
  if (text) result.textContent = text
  return result
}

export function button(text, name, click) {
  const result = node('button', name, text)
  result.type = 'button'
  result.addEventListener('click', click)
  return result
}

export function card(title) {
  const panel = node('section', 'survey-panel')
  if (title) panel.append(node('h2', 'card-title', title))
  return panel
}

export function page(mount, className = '') {
  return {
    setup() {
      const router = useRouter()
      let host
      onMounted(() => {
        const root = host.attachShadow({mode: 'open'})
        const css = node('link')
        css.rel = 'stylesheet'
        css.href = stylesheet
        const surface = node('main', `survey-surface ${className}`.trim())
        root.append(css, surface)
        mount(host, surface, router)
      })
      return () => element('div', {ref: value => {host = value}})
    },
  }
}
