import {y as api,A as endpoints,m as useRouter,o as onMounted,d as element} from './index-DhYhfS3T.js'

const stylesheet = new URL('./survey-v2.css', import.meta.url).href
const range = (last) => Array.from({length: last}, (_, index) => index)

function node(tag, name, text) {
  const result = document.createElement(tag)
  if (name) result.className = name
  if (text) result.textContent = text
  return result
}

function button(text, name, click) {
  const result = node('button', name, text)
  result.type = 'button'
  result.addEventListener('click', click)
  return result
}

function chart(question, revealed) {
  const figure = node('figure', 'dilemma-chart')
  const all = [...question.before, ...question.after]
  const min = 70
  const max = 140
  const x = index => 52 + index * 480 / (all.length - 1)
  const y = value => 158 - (value - min) * 130 / (max - min)
  const line = (values, start = 0) => values.map((value, index) => `${x(start + index)},${y(value)}`).join(' ')
  const boundary = x(question.before.length - 1)
  const grid = range(4).map(index => {
    const value = Math.round(min + index * (max - min) / 3)
    return `<path d="M52 ${y(value)}H532"/><text x="43" y="${y(value) + 4}" text-anchor="end">${value}</text>`
  }).join('')
  const future = revealed ? `<polyline class="chart-future" points="${line([question.before.at(-1), ...question.after], question.before.length - 1)}"/>` : ''
  figure.innerHTML = `<svg viewBox="0 0 560 190" role="img" aria-label="${revealed ? 'Учебный график с продолжением рынка' : 'Учебный график до момента решения'}"><g class="chart-grid">${grid}</g><rect class="chart-window" x="${boundary}" y="18" width="${532 - boundary}" height="141" rx="8"/><polyline class="chart-past" points="${line(question.before)}"/>${future}<path class="chart-boundary" d="M${boundary} 18V158"/><circle class="chart-point" cx="${boundary}" cy="${y(question.before.at(-1))}" r="5"/><text class="chart-caption" x="${boundary}" y="178" text-anchor="middle">Момент решения</text></svg>`
  figure.append(node('figcaption', '', revealed ? 'Условный индекс · продолжение сценария' : 'Условный индекс · продолжение откроется после ответа'))
  return figure
}

function mount(host, router) {
  const root = host.attachShadow({mode: 'open'})
  const css = node('link')
  css.rel = 'stylesheet'
  css.href = stylesheet
  const surface = node('main', 'survey-surface')
  root.append(css, surface)
  let questions = []
  let answers = {}
  let index = 0
  let action = null
  let reason = null
  let pending = false
  let error = ''
  const token = localStorage.getItem('token') || ''
  let fingerprint = 2166136261
  for (const char of token) fingerprint = Math.imul(fingerprint ^ char.charCodeAt(0), 16777619)
  const key = `sirius-dilemmas-v2:${fingerprint >>> 0}`

  function remember() {
    try { sessionStorage.setItem(key, JSON.stringify({index, answers})) } catch {}
  }

  function render(focus = false) {
    const question = questions[index]
    surface.replaceChildren()
    if (!question) {
      surface.append(node('p', 'survey-status', error || 'Загружаем анкету…'))
      if (error) surface.append(button('Повторить', 'primary', load))
      return
    }
    const answer = answers[question.id]
    const dilemma = Boolean(question.actions)
    const overview = node('div', 'survey-overview')
    overview.append(node('span', '', dilemma ? 'Рыночная дилемма' : 'Инвестиционный профиль'), node('span', '', `${index + 1} из ${questions.length}`))
    const progress = node('progress')
    progress.setAttribute('aria-label', 'Прогресс анкеты')
    progress.max = questions.length
    progress.value = index + 1
    const panel = node('article', 'survey-panel')
    const heading = node('h1', '', question.title || question.text)
    heading.tabIndex = -1
    panel.append(heading)
    if (dilemma) {
      panel.append(node('p', 'scenario', question.text), chart(question, Boolean(answer)))
    }

    const choices = node('div', 'survey-choices')
    if (dilemma && answer) {
      const selectedAction = Math.floor((answer - 1) / 2)
      const selectedReason = (answer - 1) % 2
      const review = node('section', 'survey-feedback')
      review.setAttribute('aria-live', 'polite')
      review.append(node('h2', '', 'Разбор решения'), node('p', 'decision', `${question.actions[selectedAction]} · ${question.reasons[selectedAction][selectedReason]}`), node('p', '', question.feedback[answer - 1]))
      choices.append(review, button('Изменить ответ', 'secondary', () => {
        delete answers[question.id]
        action = selectedAction
        reason = selectedReason
        remember()
        render(true)
      }))
    } else if (dilemma) {
      choices.append(node('h2', '', 'Что вы сделаете?'))
      question.actions.forEach((value, choice) => choices.append(option(value, action === choice, () => {action = choice; reason = null; render(true)})))
      if (action !== null) {
        choices.append(node('h2', '', 'Почему?'))
        question.reasons[action].forEach((value, choice) => choices.append(option(value, reason === choice, () => {reason = choice; render()})))
        const reveal = button('Подтвердить и открыть график', 'primary', () => {
          answers[question.id] = action * 2 + reason + 1
          remember()
          render(true)
        })
        reveal.disabled = reason === null
        choices.append(reveal)
      }
    } else {
      question.options.forEach((value, choice) => choices.append(option(value, answer === choice + 1, () => {
        answers[question.id] = choice + 1
        remember()
        render()
      })))
    }
    panel.append(choices)
    if (error || pending) {
      const status = node('p', 'survey-status', error || 'Рассчитываем инвестиционный профиль…')
      status.setAttribute('role', error ? 'alert' : 'status')
      panel.append(status)
    }
    const navigation = node('div', 'survey-navigation')
    const back = button('Назад', 'secondary', () => move(-1))
    const next = button(index === questions.length - 1 ? 'Показать результат' : 'Далее', 'primary', () => index === questions.length - 1 ? submit() : move(1))
    back.disabled = index === 0 || pending
    next.disabled = !answer || pending
    navigation.append(back, next)
    panel.append(navigation)
    surface.append(overview, progress, panel)
    if (focus) heading.focus({preventScroll: true})
  }

  function option(label, selected, click) {
    const choice = button(label, 'survey-option', click)
    choice.setAttribute('aria-pressed', String(selected))
    choice.disabled = pending
    return choice
  }

  function move(direction) {
    index += direction
    action = reason = null
    error = ''
    remember()
    render(true)
    host.scrollIntoView({block: 'start'})
  }

  async function load() {
    error = ''
    render()
    try {
      const {data} = await api.get(endpoints.SURVEY.QUESTIONS, {params: {version: 2}})
      if (data.version !== 2 || data.questions.length !== 12) throw new Error('Анкета пока недоступна.')
      questions = data.questions
      try {
        const draft = JSON.parse(sessionStorage.getItem(key) || '{}')
        answers = draft.answers || {}
        index = Math.max(0, Math.min(Number(draft.index) || 0, questions.length - 1))
      } catch {}
    } catch (failure) {
      error = failure.response?.data?.detail || 'Не удалось загрузить анкету. Повторите попытку.'
    }
    render(true)
  }

  async function submit() {
    if (pending) return
    const missing = questions.findIndex(question => !answers[question.id])
    if (missing !== -1) { move(missing - index); return }
    pending = true
    error = ''
    render()
    try {
      const payload = questions.map(question => ({question_id: question.id, answer_value: answers[question.id]}))
      const {data} = await api.post(endpoints.SURVEY.SUBMIT, {version: 2, answers: payload}, {timeout: 75000})
      if (!data.risk_profile) throw new Error('Профиль пока недоступен.')
      localStorage.setItem('riskProfile', JSON.stringify(data.risk_profile))
      await router.push('/results')
      try { sessionStorage.removeItem(key) } catch {}
    } catch (failure) {
      error = typeof failure.response?.data?.error === 'string' ? failure.response.data.error : 'Не удалось получить профиль. Ответы сохранены в этой вкладке. Попробуйте снова.'
    } finally {
      pending = false
      if (host.isConnected) render()
    }
  }

  load()
}

export default {
  setup() {
    const router = useRouter()
    let host
    onMounted(() => mount(host, router))
    return () => element('div', {ref: value => {host = value}})
  },
}
