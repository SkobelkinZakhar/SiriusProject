(() => {
  const api = '/api/recommendations/moex-portfolio/'
  const rub = new Intl.NumberFormat('ru-RU', { style: 'currency', currency: 'RUB' })
  let panel

  function showResult() {
    const token = localStorage.getItem('token')
    if (location.pathname.replace(/\/$/, '') !== '/results' || !token) {
      panel?.remove()
      panel = undefined
      return
    }
    if (panel?.isConnected) return
    const app = document.getElementById('app')
    if (!app?.firstElementChild) return
    panel = document.createElement('section')
    panel.id = 'moex-educational-portfolio'
    const root = panel.attachShadow({ mode: 'open' })
    root.innerHTML = `
      <style>
        :host{display:block;color:#18243b;font:inherit;margin:24px auto;width:min(940px,calc(100% - 32px))}
        article{background:#fff;border:1px solid #dfe6f2;border-radius:20px;padding:clamp(16px,4vw,28px)}
        h2{margin:0 0 8px} p{margin:8px 0 16px} form{display:flex;align-items:end;gap:12px;flex-wrap:wrap}
        label{display:grid;gap:6px} input,button{font:inherit;border-radius:9px;padding:8px 12px;border:1px solid #aebbd0}
        button{background:#264dd2;color:white;border-color:#264dd2;cursor:pointer} button:disabled{opacity:.6}
        .scroll{overflow:auto} table{width:100%;border-collapse:collapse;font-size:.95rem}
        th,td{text-align:left;padding:10px 8px;border-bottom:1px solid #e8edf5;white-space:nowrap}
        a{color:#2645ad} [hidden]{display:none}
      </style>
      <article><h2>Учебный портфель</h2>
      <p>Доля акций из анкеты делится поровну между тремя бумагами. Облигации и другие классы остаются в распределении анкеты.</p>
      <form><label>Учебный бюджет, ₽<input name="budget" type="number" min="1" max="9999999999" step="0.01" inputmode="decimal"></label>
      <button>Рассчитать лоты</button></form>
      <p id="status" role="status"></p>
      <div class="scroll"><table hidden><thead><tr><th>Тикер</th><th>Доля бюджета</th><th>Цена акции</th><th>Размер лота</th><th>Лоты</th><th>Сумма</th><th>Дата / время МСК</th></tr></thead><tbody></tbody></table></div>
      <p id="totals" hidden></p>
      <a href="https://www.moex.com/a2193" target="_blank" rel="noopener noreferrer">Источник данных: Московская биржа</a></article>`

    const form = root.querySelector('form')
    const button = form.querySelector('button')
    const status = root.querySelector('#status')
    const table = root.querySelector('table')
    const rows = root.querySelector('tbody')
    const totals = root.querySelector('#totals')

    async function calculate(budget) {
      button.disabled = true
      status.textContent = 'Загружаем котировки…'
      table.hidden = true
      totals.hidden = true
      try {
        const query = budget ? `?${new URLSearchParams({ budget })}` : ''
        const response = await fetch(api + query, { headers: { Authorization: `Token ${token}` } })
        const result = await response.json()
        if (!response.ok) throw new Error(result.detail || 'Не удалось рассчитать портфель.')
        const money = value => value == null ? '—' : rub.format(value)
        rows.replaceChildren(...result.positions.map(position => {
          const row = document.createElement('tr')
          const asOf = position.price_as_of?.replace('T', ' ').replace('+03:00', '') || '—'
          const cells = [position.ticker, `${Number(position.target_percent).toLocaleString('ru-RU', { maximumFractionDigits: 2 })}%`,
            position.status === 'priced' ? money(position.price_per_share) : 'Нет цены', position.lot_size ?? '—',
            position.lots ?? '—', money(position.amount), position.price_source === 'previous_session' ? `${asOf} (пред. сессия)` : asOf]
          for (const value of cells) row.insertCell().textContent = value
          return row
        }))
        table.hidden = !result.positions.length
        totals.hidden = result.unspent_budget == null
        if (!totals.hidden) totals.textContent = `На акции: ${money(result.spent_on_equities)}. Остаток всего бюджета: ${money(result.unspent_budget)}.`
        status.textContent = !result.positions.length ? 'Доля акций в профиле равна нулю.' : result.missing_quotes ?
          'Для части бумаг цена недоступна. Можно повторить расчёт.' : 'Показаны последние доступные цены.'
      } catch (error) {
        status.textContent = error.message
      } finally {
        button.disabled = false
      }
    }

    form.addEventListener('submit', event => {
      event.preventDefault()
      calculate(form.elements.budget.value)
    })
    const main = app.querySelector('main')
    if (main) main.append(panel)
    else app.after(panel)
    calculate('')
  }

  new MutationObserver(showResult).observe(document.getElementById('app'), { childList: true, subtree: true })
  window.addEventListener('popstate', showResult)
  showResult()
})()
