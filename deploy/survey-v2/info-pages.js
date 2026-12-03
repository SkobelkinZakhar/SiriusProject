import {u as useAuthStore} from './index-DhYhfS3T.js'
import {button, card, node, page} from './survey-shared.js'

const documentation = 'https://github.com/SkobelkinZakhar/SiriusProject/blob/feature/moex-survey/docs/PROJECT.md'
const methodology = '/contacts'

function link(text, href, className = 'info-link') {
  const anchor = node('a', className, text)
  anchor.href = href
  if (href.startsWith('https://')) {
    anchor.target = '_blank'
    anchor.rel = 'noopener noreferrer'
  }
  return anchor
}

function intro(surface, title, lead) {
  const panel = node('header', 'info-intro')
  panel.append(node('h1', '', title), node('p', '', lead))
  surface.append(panel)
}

function cards(surface, items) {
  const grid = node('div', 'info-grid')
  for (const [title, body] of items) {
    const panel = card(title)
    panel.append(node('p', 'muted', body))
    grid.append(panel)
  }
  surface.append(grid)
}

function followUp(surface, router, links) {
  const actions = node('nav', 'info-actions')
  actions.setAttribute('aria-label', 'Дальше по проекту')
  const auth = useAuthStore()
  actions.append(button('Пройти анкету', 'primary', () => {
    if (auth.isAuthenticated) router.push('/survey')
    else auth.showLoginModal = true
  }))
  links.forEach(([text, href]) => actions.append(link(text, href)))
  surface.append(actions)
}

export const About = page((host, surface, router) => {
  intro(surface, 'О проекте', 'Psy Otkliq — учебный проект о том, как люди принимают инвестиционные решения. Здесь можно сопоставить свои цели и ограничения с тем, как вы действуете в рыночных ситуациях, а затем посмотреть, как доли портфеля переводятся в целые лоты.')
  cards(surface, [
    ['Анкета', 'Восемь коротких вопросов охватывают цель, горизонт, резерв, опыт и отношение к снижению стоимости. В четырёх рыночных дилеммах вы выбираете действие и причину. Затем открываются продолжение графика и разбор выбора.'],
    ['Результат', 'Вы получаете учебный риск-профиль, пояснения и радар по четырём ответам. График помогает увидеть, какие горизонт, резерв, допустимую просадку и опыт вы указали в анкете.'],
    ['Портфель по бюджету', 'Введите сумму, чтобы посмотреть расчёт по долям из анкеты. Сайт покажет акции и ОФЗ из учебного набора, число целых лотов, денежный резерв и остаток. Котировки запрашиваются через Мосбиржу при расчёте.'],
  ])
  followUp(surface, router, [['Методология', methodology], ['Документация проекта', documentation]])
}, 'info-page')

export const Methodology = page((host, surface, router) => {
  intro(surface, 'Методология', 'Как ответы анкеты превращаются в учебный риск-профиль, карту ответов и пример портфеля по бюджету.')
  cards(surface, [
    ['Что оценивает анкета', 'Первые восемь вопросов описывают цели и ограничения. Дилеммы показывают, как вы обосновываете решение после роста, просадки, совета окружения или новых фактов. Продолжение условного графика служит для разбора ситуации. Угадывание цены баллов не приносит.'],
    ['Откуда берётся профиль', 'Ответы и выбранные причины поступают в модель, которая формирует балл, доли и пояснения. Сервер проверяет результат и выводит категорию по границам балла. Балл и доли могут различаться между повторными прогонами. При сбое внешних моделей применяется упрощённый локальный расчёт.'],
    ['Как читать радар', 'На оси показан номер выбранного варианта от 1 до 4, рядом — текст ответа. Высокое значение означает более поздний вариант в списке. Каждый луч относится к своему вопросу, поэтому общая площадь фигуры не измеряет инвестиционные способности.'],
    ['Как рассчитываются лоты', 'Бюджет распределяется по долям профиля. Категория задаёт учебный список акций и ОФЗ, затем сайт распределяет сумму внутри класса с учётом целых лотов. Для ОФЗ учитывается накопленный купонный доход. Резерв, доля альтернативных активов и остатки показаны отдельными строками.'],
  ])
  const note = card('Как использовать результат')
  note.append(node('p', 'muted', 'Это учебный разбор, а расчёт покупки — ориентир по доступным котировкам. Брокерские комиссии в суммы не входят. Сделки проект не отправляет.'))
  surface.append(note)
  followUp(surface, router, [['О проекте', '/about'], ['Документация и проверка', documentation]])
}, 'info-page')
