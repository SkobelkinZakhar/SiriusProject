"""Build validated alternatives from one current Moscow Exchange snapshot."""

import json
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from decimal import Decimal, ROUND_CEILING

import requests
from django.conf import settings

from .profile_portfolio import CENT, build_portfolio


ASSETS = ('stocks', 'bonds')
MODELS = ('ag/gemini-3.5-flash-lite', 'ds/deepseek-v4.1-flash')
MAX_VARIANTS = 6


def ask_json(prompt, facts, *, backup=False, max_tokens=1400):
    if not settings.POLZA_API_KEY:
        return {}
    for model in MODELS if backup else MODELS[:1]:
        try:
            response = requests.post(settings.POLZA_BASE_URL.rstrip('/') + '/chat/completions',
                                     headers={'Authorization': 'Bearer ' + settings.POLZA_API_KEY}, timeout=(3, 10),
                                     json={'model': model, 'temperature': 0.3, 'max_tokens': max_tokens,
                                           'response_format': {'type': 'json_object'}, 'messages': [
                                               {'role': 'system', 'content': prompt},
                                               {'role': 'user', 'content': json.dumps(facts, ensure_ascii=False)},
                                           ]})
            if response.status_code in {401, 402, 403}:
                break
            response.raise_for_status()
            decoded = json.loads(response.json()['choices'][0]['message']['content'])
            if isinstance(decoded, dict):
                return decoded
        except (requests.RequestException, ValueError, TypeError, KeyError, IndexError):
            continue
    return {}


def lot_cost(item):
    price, size, *_ = item['quote']
    return (price * size).quantize(CENT, rounding=ROUND_CEILING)


def market_variants(profile, quotes, budget, radar, excluded, preference):
    summary = build_portfolio(profile, quotes)
    total = sum(summary['allocation'].values())
    targets = {asset: budget * summary['allocation'][asset] / total for asset in ASSETS}

    def read_board(asset):
        if not targets[asset]:
            return asset, [], False
        try:
            return asset, quotes.board(asset), False
        except (OSError, ValueError, KeyError, TypeError):
            return asset, [], True

    with ThreadPoolExecutor(max_workers=2) as pool:
        boards = list(pool.map(read_board, ASSETS))
    unavailable = [asset for asset, _, error in boards if error]
    if unavailable and len(unavailable) == sum(value > 0 for value in targets.values()):
        raise OSError('MOEX boards unavailable')

    candidates = {}
    affordable = {}
    catalogue = []
    today = date.today()
    horizon = next((axis for axis in radar if axis['label'] == 'Горизонт'), {})
    horizon_date = date(today.year + {1: 1, 2: 3, 3: 5, 4: 5}.get(horizon.get('value'), 3), today.month, min(today.day, 28))

    for asset, items, _ in boards:
        eligible = [item for item in items if item['ticker'] not in excluded and lot_cost(item) <= targets[asset]]
        ordered = sorted(eligible, key=lambda item: (-item['turnover'], item['ticker']))
        cheap = sorted(eligible, key=lambda item: (lot_cost(item), item['ticker']))[:8]
        if asset == 'bonds':
            nearby = sorted(eligible, key=lambda item: (item['maturity'] > horizon_date, abs((item['maturity'] - horizon_date).days)))[:10]
            maturities = sorted(eligible, key=lambda item: item['maturity'])
            shortlist = ordered[:18] + cheap + nearby + maturities[:4] + maturities[-4:]
        else:
            shortlist = ordered[:30] + cheap
        affordable[asset] = list({item['ticker']: item for item in shortlist}.values())
        candidates.update({item['ticker']: item for item in affordable[asset]})
        shown = {item['ticker']: item for item in affordable[asset]}
        for item in items:
            if item['ticker'] in excluded:
                shown[item['ticker']] = item
        catalogue.extend({'ticker': item['ticker'], 'name': item['name']} for item in shown.values())

    class Snapshot:
        def get(self, ticker, asset):
            return candidates[ticker]['quote']

    details = {ticker: (item['name'], f"Погашение {item['maturity'].strftime('%d.%m.%Y')}" if item['maturity'] else 'Акция · основной режим Мосбиржи')
               for ticker, item in candidates.items()}
    facts = {'profile': profile.risk_category, 'preference': preference, 'excluded': sorted(excluded), 'horizon': horizon.get('answer'),
             'budget_by_class': {key: str(value.quantize(CENT)) for key, value in targets.items()},
             'candidates': {key: [{'ticker': item['ticker'], 'name': item['name'], 'lot_rub': str(lot_cost(item)),
                                   'maturity': str(item['maturity']) if item['maturity'] else None,
                                   'turnover_rub': str(item['turnover'])} for item in items] for key, items in affordable.items()}}
    prompt = ('Предложи до шести разных учебных составов, желательно от четырёх до шести. Верни JSON {"variants":[{"name":"…","description":"…","stocks":["TICKER"],"bonds":["TICKER"]}]}. '
              'Выбирай тикеры точным копированием из соответствующих списков. Тикеры из excluded запрещены. Если класс содержит кандидатов, включи хотя бы одну бумагу. '
              'До четырёх акций и трёх ОФЗ в составе. Цена самого дорогого лота в классе, умноженная на число бумаг этого класса, должна укладываться в бюджет класса. '
              'Учитывай предпочтение пользователя, только если оно совместимо с правилами. Ищи разные принципы подбора по доступной цене лота, обороту и срокам. '
              'Дай короткое русское название до 42 символов и объяснение до 200. Не придумывай отрасли, риски, дивиденды или доходность. '
              'Если вариантов мало, верни столько уникальных вариантов, сколько можно собрать. Не указывай количество лотов.')
    generated = ask_json(prompt, facts, backup=True, max_tokens=2200).get('variants') if candidates else []
    variants = []
    seen = set()

    def add(name, description, groups, source):
        result = build_portfolio(profile, Snapshot(), budget, groups=groups, instrument_details=details)
        active = frozenset(row['ticker'] for row in result['positions'] if row.get('lots'))
        if active in seen:
            return
        if source == 'ai' and len(active) != sum(map(len, groups.values())):
            return
        seen.add(active)
        result.update(id=f'variant-{len(variants) + 1}', name=name, description=description,
                      position_count=len(active), source=source)
        variants.append(result)

    def accept(proposals):
        if not isinstance(proposals, list):
            return
        for plan in proposals[:MAX_VARIANTS]:
            if len(variants) == MAX_VARIANTS:
                break
            if not isinstance(plan, dict):
                continue
            name, description = plan.get('name'), plan.get('description')
            if not all(isinstance(value, str) and 0 < len(value.strip()) <= limit for value, limit in [(name, 42), (description, 200)]):
                continue
            groups = {asset: plan.get(asset) for asset in ASSETS}
            if any(not isinstance(group, list) or len(group) > maximum or bool(group) != bool(affordable[asset])
                   or any(not isinstance(ticker, str) or ticker not in candidates or candidates[ticker]['asset'] != asset for ticker in group)
                   for (asset, group), maximum in zip(groups.items(), (4, 3))):
                continue
            if any(len(group) != len(set(group)) for group in groups.values()):
                continue
            add(name.strip(), description.strip(), groups, 'ai')

    accept(generated)
    if 0 < len(variants) < 4 and any(len(items) > 1 for items in affordable.values()):
        repair = {'already_used': [sorted(item) for item in seen], **facts}
        alternative = ask_json(prompt + ' Предложи дополнительные составы. Не повторяй наборы already_used. Перед ответом сверь каждый тикер с candidates.', repair, max_tokens=1800)
        accept(alternative.get('variants'))

    if candidates:
        for mode, name, description in [
            ('cheap', 'Доступные лоты', 'Одна бумага на класс с наименьшей доступной ценой лота.'),
            ('turnover', 'По обороту торгов', 'Позиции отобраны по обороту за торговую сессию с учётом бюджета на целые лоты.'),
            ('horizon', 'Погашение ОФЗ ближе к сроку', 'Сроки ОФЗ сопоставлены с горизонтом анкеты. При отсутствии ответа используется ориентир три года.'),
            ('spread', 'Разные сроки погашения', 'Более раннее и позднее погашение ОФЗ сочетаются, если бюджет позволяет взять оба выпуска.'),
            ('short', 'Ближайшие погашения', 'Облигации выбираются в порядке ближайших дат погашения.'),
            ('cheap_pair', 'Две позиции на класс', 'В каждом классе приоритет у двух бумаг с меньшей стоимостью лота, если хватает бюджета.'),
        ]:
            if len(variants) == MAX_VARIANTS:
                break
            groups = {}
            for asset, items in affordable.items():
                if mode in ('cheap', 'cheap_pair'):
                    ordered = sorted(items, key=lot_cost)
                elif mode == 'horizon' and asset == 'bonds':
                    ordered = sorted(items, key=lambda item: (item['maturity'] > horizon_date, abs((item['maturity'] - horizon_date).days)))
                elif mode in ('spread', 'short') and asset == 'bonds':
                    ordered = sorted(items, key=lambda item: item['maturity'])
                    if mode == 'spread' and len(ordered) > 2:
                        ordered = [ordered[0], ordered[-1], *ordered[1:-1]]
                else:
                    ordered = items
                selected = []
                maximum = 1
                if mode == 'turnover':
                    maximum = 3 if asset == 'stocks' else 2
                elif mode in ('spread', 'short', 'cheap_pair'):
                    maximum = 2
                for item in ordered:
                    tentative = [*selected, item]
                    if max(map(lot_cost, tentative)) * len(tentative) <= targets[asset]:
                        selected = tentative
                    if len(selected) == maximum:
                        break
                groups[asset] = [item['ticker'] for item in selected]
            add(name, description, groups, 'rules')

    if not variants:
        add('Свободный бюджет', 'С учётом долей, исключений и текущих цен подходящих целых лотов не нашлось.', {asset: [] for asset in ASSETS}, 'rules')
    return {**variants[0], 'variants': variants, 'catalog': catalogue,
            'market_size': sum(len(items) for _, items, _ in boards), 'unavailable': unavailable}
