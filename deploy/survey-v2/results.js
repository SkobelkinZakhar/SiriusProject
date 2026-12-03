import {y as api} from './index-DhYhfS3T.js'
import {button, card, node, page} from './survey-shared.js'

const assets = {stocks:'Акции',bonds:'Облигации',cash:'Денежный резерв',alternatives:'Альтернативные активы'}
const categories = {Conservative:'Консервативный',Moderate:'Умеренный',Growth:'Рост',Aggressive:'Агрессивный'}
const rub = new Intl.NumberFormat('ru-RU',{style:'currency',currency:'RUB',minimumFractionDigits:0,maximumFractionDigits:2})
const percent = new Intl.NumberFormat('ru-RU',{maximumFractionDigits:2})

function radar(axes) {
  const section = card('Карта ваших ответов')
  if (axes.length !== 4) {
    section.append(node('p','muted','Пройдите обновлённую анкету, чтобы увидеть карту горизонта, резерва, допустимой просадки и опыта.'))
    return section
  }
  section.append(node('p','muted','Каждая ось показывает выбранный вариант по шкале от 1 до 4.'))
  const graph = node('div','radar-grid')
  const plot = node('div','radar-plot')
  const vertices = [0,1,2,3].map(index => {
    const r = 83 * axes[index].value / axes[index].max
    return [[120,105-r],[120+r,105],[120,105+r],[120-r,105]][index]
  })
  const rings = [21,42,62,83].map(r => `<polygon points="120,${105-r} ${120+r},105 120,${105+r} ${120-r},105"/>`).join('')
  const markers = vertices.map(([x,y],index) => `<circle cx="${x}" cy="${y}" r="4"/><text x="${x}" y="${y-8}" text-anchor="middle">${Number(axes[index].value)}</text>`).join('')
  plot.innerHTML = `<svg viewBox="0 0 240 210" role="img" aria-label="Радар четырёх ответов анкеты"><g class="radar-rings">${rings}<path d="M37 105H203M120 22V188"/></g><polygon class="radar-shape" points="${vertices.map(vertex=>vertex.join(',')).join(' ')}"/><g class="radar-markers">${markers}</g></svg>`
  const legend = node('dl','radar-legend')
  axes.forEach(axis => {
    const item = node('div','radar-axis')
    item.append(node('dt','',`${axis.label} · ${axis.value} из ${axis.max}`),node('dd','',axis.answer))
    legend.append(item)
  })
  graph.append(plot,legend)
  section.append(graph)
  return section
}

function riskSummary(result) {
  const section = card()
  section.classList.add('result-heading')
  const value = Number(result.risk_score)
  const score = Number.isFinite(value) ? Math.min(100, Math.max(0, Math.round(value))) : null
  section.append(node('p','survey-overview','Результат анкеты'),
    node('h1','',`${categories[result.risk_category] || result.risk_category} профиль`))
  if (score !== null) {
    const meter = node('div','risk-meter')
    meter.setAttribute('role','meter')
    meter.setAttribute('aria-label','Склонность к риску')
    meter.setAttribute('aria-valuemin','0')
    meter.setAttribute('aria-valuemax','100')
    meter.setAttribute('aria-valuenow',String(score))
    meter.innerHTML = `<svg viewBox="0 0 180 180" aria-hidden="true"><circle class="risk-track" cx="90" cy="90" r="76"/><circle class="risk-value" cx="90" cy="90" r="76" pathLength="100" stroke-dasharray="${score} 100" transform="rotate(-90 90 90)"/></svg>`
    const readout = node('span','risk-readout')
    readout.setAttribute('aria-hidden','true')
    readout.append(node('strong','',`${score}%`),node('small','',`${score} из 100`))
    meter.append(readout)
    section.append(meter,node('p','result-score','Склонность к риску'))
  }
  return section
}

function allocation(section, data) {
  const bar = node('div','allocation-bar')
  bar.setAttribute('aria-hidden','true')
  const grid = node('div','allocation-grid')
  Object.entries(assets).forEach(([key,label]) => {
    const value = Number(data.allocation[key])
    if (value > 0) {
      const segment = node('span', `asset-${key}`)
      segment.style.flexGrow = String(value)
      bar.append(segment)
    }
    const bucket = node('div','allocation-tile')
    bucket.append(node('strong','',`${percent.format(value)}%`),node('span','',label))
    grid.append(bucket)
  })
  section.append(bar,grid)
}

function budgetDetails(data) {
  const contents = node('div','budget-details')
  for (const [asset,label] of Object.entries(assets)) {
    const bucket = data.buckets[asset]
    if (!Number(bucket.target)) continue
    const group = node('section','portfolio-group')
    const header = node('div','group-header')
    header.append(node('h3','',label),node('strong','',rub.format(bucket.target)))
    group.append(header)
    if (asset === 'cash' || asset === 'alternatives') {
      group.append(node('p','muted',asset === 'cash' ? 'Эта сумма остаётся в резерве.' : 'Эта сумма отведена под альтернативные активы. Подбор для этой категории пока отсутствует.'))
    } else {
      const rows = data.positions.filter(position => position.class === asset)
      if (!rows.length) group.append(node('p','muted','Для этой части бюджета сейчас нет подходящих выпусков в учебном наборе.'))
      for (const row of rows) {
        const instrument = node('div','instrument')
        const info = node('div')
        info.append(node('strong','',`${row.name} · ${row.ticker}`),node('small','muted',row.reason))
        const priced = node('div','instrument-price')
        if(row.status === 'priced') {
          priced.append(node('strong','',row.lots ? `${row.lots} лот. · ${rub.format(row.amount)}` : 'Бюджета на лот не хватает'))
          const asOf = row.price_as_of?.replace('T',' ').replace('+03:00',' МСК')
          priced.append(node('small','muted',`${rub.format(row.lot_price)} за лот${asOf ? ` · ${asOf}` : ''}${row.price_source==='previous_session'?' (пред. сессия)':''}`))
        } else priced.append(node('small','muted','Котировка временно недоступна'))
        instrument.append(info,priced)
        group.append(instrument)
      }
      group.append(node('p','muted',`Покупка на ${rub.format(bucket.spent)}. Остаток в этой категории — ${rub.format(bucket.remainder)}.`))
    }
    contents.append(group)
  }
  if (Number(data.unallocated)) contents.append(node('p','muted',`Остаток после округления долей — ${rub.format(data.unallocated)}.`))
  return contents
}

function portfolio(data) {
  const name = categories[data.profile.risk_category] || data.profile.risk_category
  const section = card('Распределение и конструктор портфеля')
  section.append(node('p','muted','Введите бюджет, чтобы сравнить три состава с долями из вашей анкеты.'))
  allocation(section,data)
  const form = node('form','budget-form')
  const label = node('label','','Учебный бюджет в рублях')
  const input = node('input')
  input.type = 'number'; input.min = '1'; input.max = '9999999999.99'; input.step = '0.01'; input.required = true
  label.append(input)
  const submit = node('button','primary','Рассчитать лоты')
  submit.type = 'submit'
  const priority = node('label','','Показать первым')
  const select = node('select')
  for (const [value,title] of [['sectors','Больше отраслей'],['compact','Меньше позиций'],['horizon','ОФЗ под срок']]) {
    const option = node('option','',title)
    option.value = value
    select.append(option)
  }
  priority.append(select)
  form.append(label,priority,submit)
  const filters = node('details','portfolio-filters')
  filters.append(node('summary','','Исключить отдельные бумаги'))
  const filtersGrid = node('div','portfolio-filter-grid')
  const checkboxes = (data.catalog || []).map(item => {
    const option = node('label','',`${item.name} · ${item.ticker}`)
    const checkbox = node('input')
    checkbox.type = 'checkbox'; checkbox.value = item.ticker
    option.prepend(checkbox)
    filtersGrid.append(option)
    return checkbox
  })
  filters.append(filtersGrid)
  form.append(filters)
  const output = node('div','budget-output')
  const status = node('p','muted')
  status.setAttribute('role','status')
  form.addEventListener('submit',async event=>{
    event.preventDefault()
    if (submit.disabled) return
    submit.disabled = true
    output.replaceChildren()
    status.textContent = 'Получаем котировки и считаем лоты…'
    const params = {budget:input.value, preferred:select.value, exclude:checkboxes.filter(item=>item.checked).map(item=>item.value).join(',')}
    try {
      const {data: calculated} = await api.get('/recommendations/moex-portfolio/',{params})
      status.textContent = 'Суммы ориентировочные, без брокерских комиссий. Для ОФЗ учтён накопленный купонный доход.'
      const variants = calculated.variants || [calculated]
      let active = variants[0]
      const switcher = node('div','variant-picker')
      switcher.setAttribute('role','group')
      switcher.setAttribute('aria-label','Варианты портфеля')
      const selected = node('div')
      let labels = {}
      function show() {
        switcher.replaceChildren()
        for (const variant of variants) {
          const item = button(labels[variant.id]?.name || variant.name || 'Состав портфеля','variant-choice',()=>{active=variant;show()})
          item.setAttribute('aria-pressed',String(variant===active))
          item.append(node('small','',`${variant.position_count ?? variant.positions.length} поз. · ${rub.format(Number(variant.buckets.stocks.spent)+Number(variant.buckets.bonds.spent))}`))
          switcher.append(item)
        }
        selected.replaceChildren(node('p','variant-summary',labels[active.id]?.description || active.description),budgetDetails(active))
      }
      output.append(switcher,selected)
      if (calculated.variants) {
        const aiStatus = node('p','muted')
        aiStatus.setAttribute('role','status')
        const explain = button('Объяснить различия с ИИ','secondary',async()=>{
          explain.disabled = true
          aiStatus.textContent = 'Сравниваем готовые варианты…'
          try {
            const {data: explained} = await api.get('/recommendations/moex-portfolio/',{params:{...params,explain:1}})
            const signature = variant => JSON.stringify([variant.positions.map(item=>[item.ticker,item.lots,item.status]),variant.buckets.stocks.remainder,variant.buckets.bonds.remainder])
            const same = variants.every(variant => explained.variants?.some(other=>other.id===variant.id && signature(other)===signature(variant)))
            labels = same ? explained.explanations || {} : {}
            aiStatus.textContent = Object.keys(labels).length ? 'Добавлены пояснения ИИ по рассчитанным вариантам.' : 'Пояснения ИИ сейчас недоступны. Можно сравнить варианты по расчётам.'
            show()
          } catch { aiStatus.textContent = 'Пояснения ИИ сейчас недоступны.' }
          finally { explain.disabled = false }
        })
        output.append(explain,aiStatus)
      }
      show()
    } catch (failure) {
      status.textContent = typeof failure.response?.data?.detail === 'string' ? failure.response.data.detail : 'Не удалось рассчитать лоты. Попробуйте ещё раз.'
    } finally {submit.disabled = false}
  })
  section.append(node('p','muted',`Для профиля «${name}» калькулятор подбирает бумаги из учебного списка по котировкам, размеру лота и срокам погашения ОФЗ. Исключения применяются ко всем вариантам.`),form,status,output)
  const source = node('a','market-source','Источник котировок — Московская биржа')
  source.href = 'https://www.moex.com/a2193'
  source.target = '_blank'
  source.rel = 'noopener noreferrer'
  section.append(source)
  return section
}

async function mount(host,surface,router) {
  const loading = node('p','muted','Загружаем результат анкеты…')
  loading.setAttribute('role','status')
  surface.replaceChildren(loading)
  try {
    const {data} = await api.get('/recommendations/moex-portfolio/')
    const result = data.profile
    const overview = node('div','result-overview')
    overview.append(riskSummary(result),radar(data.radar || []))
    surface.replaceChildren(overview)
    if (Array.isArray(result.recommendations) && result.recommendations.length) {
      const insights = card('Что учитывать при принятии решений')
      const list = node('ul','profile-insights')
      for (const item of result.recommendations) list.append(node('li','',item))
      insights.append(list)
      surface.append(insights)
    }
    surface.append(portfolio(data))
  } catch (failure) {
    const missing = failure.response?.status === 404
    const panel = card(missing ? 'Результат появится после анкеты' : 'Не удалось загрузить результат')
    if (missing) panel.append(button('Пройти анкету','primary',()=>router.push('/survey')))
    else panel.append(button('Повторить','primary',()=>mount(host,surface,router)))
    surface.replaceChildren(panel)
  }
}

export default page(mount,'results-page')
