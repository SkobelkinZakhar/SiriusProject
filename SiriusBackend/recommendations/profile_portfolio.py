from concurrent.futures import ThreadPoolExecutor
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_CEILING, ROUND_DOWN

from surveys.models import QuestionAnswer, Questionnaire
from surveys.survey_v2 import CATALOG, FIRST_ORDER


INSTRUMENTS = {
    'MTSS': ('МТС', 'Акции телекоммуникационного сектора'),
    'MOEX': ('Московская биржа', 'Акции биржевой инфраструктуры'),
    'SBER': ('Сбер', 'Акции банковского сектора'),
    'LKOH': ('Лукойл', 'Акции нефтегазового сектора'),
    'YDEX': ('Яндекс', 'Акции технологического сектора'),
    'SU26232RMFS7': ('ОФЗ 26232', 'Государственная облигация с погашением в 2027 году'),
    'SU26207RMFS9': ('ОФЗ 26207', 'Государственная облигация с погашением в феврале 2027 года'),
    'SU26244RMFS2': ('ОФЗ 26244', 'Государственная облигация с погашением в 2034 году'),
}
STOCKS = {
    'Conservative': ('MTSS', 'MOEX'),
    'Moderate': ('SBER', 'LKOH', 'MTSS'),
    'Growth': ('YDEX', 'SBER', 'LKOH'),
    'Aggressive': ('YDEX', 'MOEX', 'LKOH'),
}
BOND_MATURITY = {'SU26207RMFS9': date(2027, 2, 3), 'SU26232RMFS7': date(2027, 10, 6), 'SU26244RMFS2': date(2034, 3, 15)}
AXES = ((1, 'Горизонт'), (2, 'Резерв'), (4, 'Допустимая просадка'), (5, 'Опыт'))
CENT = Decimal('0.01')


def profile_radar(profile):
    offsets = {FIRST_ORDER + index: (index, label) for index, label in AXES}
    questionnaire = Questionnaire.objects.filter(user_id=profile.user_id, completed_at__lte=profile.updated_at).order_by('-completed_at', '-id').first()
    if questionnaire is None:
        return []
    rows = QuestionAnswer.objects.filter(
        questionnaire=questionnaire,
        question__order__in=offsets,
    ).order_by('-questionnaire__completed_at', 'question__order').values_list('questionnaire_id', 'question__order', 'answer_value')[:4]
    rows = list(rows)
    if len(rows) != len(AXES) or len({row[0] for row in rows}) != 1:
        return []
    axes = []
    for _, order, value in rows:
        index, label = offsets[order]
        options = CATALOG[index]['options']
        if not 1 <= value <= len(options):
            return []
        axes.append({'label': label, 'value': value, 'max': len(options), 'answer': options[value - 1]})
    return axes


def build_portfolio(profile, quotes, budget=None, *, groups=None):
    allocation = {key: Decimal(str(profile.asset_allocation.get(key, 0))) for key in ('stocks', 'bonds', 'cash', 'alternatives')}
    if not all(value.is_finite() and 0 <= value <= 100 for value in allocation.values()) or abs(sum(allocation.values()) - 100) > Decimal('0.1'):
        raise ValueError('Invalid profile allocation')
    allocation_total = sum(allocation.values())
    stocks = STOCKS.get(profile.risk_category, STOCKS['Moderate'])
    bonds = ['SU26232RMFS7'] if profile.risk_category == 'Conservative' and date.today() < BOND_MATURITY['SU26232RMFS7'] else list(BOND_MATURITY)
    bonds = [ticker for ticker in bonds if date.today() < BOND_MATURITY[ticker]]
    result = {'allocation': allocation, 'positions': [], 'buckets': {}}
    if groups is None:
        groups = {'stocks': stocks, 'bonds': bonds}
    for key, value in allocation.items():
        result['buckets'][key] = {'percent': value}
        if budget is not None:
            result['buckets'][key]['target'] = (budget * value / allocation_total).quantize(CENT, rounding=ROUND_DOWN)

    def run(job):
        asset, ticker = job
        name, reason = INSTRUMENTS[ticker]
        row = {'class': asset, 'ticker': ticker, 'name': name, 'reason': reason, 'status': 'planned'}
        if budget is None:
            return row
        target = result['buckets'][asset]['target'] / len(groups[asset])
        try:
            price, lot_size, source, timestamp = quotes.get(ticker, asset)
            lot_price = (price * lot_size).quantize(CENT, rounding=ROUND_CEILING)
            lots = int(target // lot_price)
        except (OSError, ValueError, KeyError, TypeError, InvalidOperation):
            return {**row, 'status': 'quote_unavailable', 'target': target}
        return {**row, 'status': 'priced', 'target': target, 'lots': lots, 'lot_price': lot_price,
                'amount': lots * lot_price, 'price_as_of': timestamp, 'price_source': source}

    jobs = [(asset, ticker) for asset, tickers in groups.items() if allocation[asset] > 0 for ticker in tickers]
    with ThreadPoolExecutor(max_workers=5) as pool:
        result['positions'] = list(pool.map(run, jobs))
    if budget is not None:
        for asset in groups:
            bucket = result['buckets'][asset]
            priced = [row for row in result['positions'] if row['class'] == asset and row['status'] == 'priced']
            spent = sum((row['amount'] for row in priced), Decimal(0))
            for row in sorted(priced, key=lambda row: row['target'] - row['amount'], reverse=True):
                lot = row['lot_price']
                improves_weight = abs(row['target'] - row['amount'] - lot) < row['target'] - row['amount']
                if spent + lot <= bucket['target'] and (not spent or improves_weight):
                    row['lots'] += 1
                    row['amount'] += lot
                    spent += lot
            bucket['spent'] = spent
            bucket['remainder'] = bucket['target'] - bucket['spent']
        result['budget'] = budget
        result['unallocated'] = budget - sum((bucket['target'] for bucket in result['buckets'].values()), Decimal(0))
    return result


VARIANTS = {
    'compact': ('Меньше позиций', 'По одной бумаге в каждом классе, с приоритетом доступного лота.'),
    'sectors': ('Больше отраслей', 'До четырёх отраслей в акциях и до двух сроков погашения ОФЗ.'),
    'horizon': ('ОФЗ под срок', 'Приоритет выпусков, погашающихся в пределах горизонта из анкеты, если они доступны.'),
}


def instrument_catalog():
    return [{'ticker': ticker, 'name': info[0]} for ticker, info in INSTRUMENTS.items()
            if ticker not in BOND_MATURITY or BOND_MATURITY[ticker] > date.today()]


def construct_portfolios(profile, quotes, budget, radar, preferred='sectors', excluded=()):
    baseline = build_portfolio(profile, quotes)
    allocation = baseline['allocation']
    category_stocks = STOCKS.get(profile.risk_category, STOCKS['Moderate'])
    stock_pool = tuple(dict.fromkeys((*category_stocks, *[ticker for ticker in INSTRUMENTS if ticker not in BOND_MATURITY])))
    bond_pool = tuple(ticker for ticker, maturity in BOND_MATURITY.items() if maturity > date.today())
    pools = {'stocks': stock_pool, 'bonds': bond_pool}

    def load(job):
        asset, ticker = job
        try:
            quote = quotes.get(ticker, asset)
            if quote[0] <= 0 or quote[1] <= 0:
                raise ValueError('Invalid lot price')
            return (asset, ticker), quote
        except (OSError, ValueError, KeyError, TypeError, InvalidOperation):
            return (asset, ticker), None

    with ThreadPoolExecutor(max_workers=8) as pool:
        snapshot = dict(pool.map(load, [(asset, ticker) for asset, names in pools.items()
                                       if allocation[asset] for ticker in names if ticker not in excluded]))

    class Snapshot:
        def get(self, ticker, asset):
            quote = snapshot.get((asset, ticker))
            if quote is None:
                raise ValueError('Quote unavailable')
            return quote

    def lot_cost(ticker, asset):
        price, size, *_ = snapshot[asset, ticker]
        return (price * size).quantize(CENT, rounding=ROUND_CEILING)

    tradable = {asset: [ticker for ticker in names if snapshot.get((asset, ticker))] for asset, names in pools.items()}
    horizon = next((axis['value'] for axis in radar if axis['label'] == 'Горизонт'), None)
    today = date.today()
    target = date(today.year + {1: 1, 2: 3, 3: 5, 4: 5}.get(horizon, 3), today.month, min(today.day, 28))

    def choices(asset, mode):
        names = tradable[asset]
        if not names:
            return []
        limit = (budget * allocation[asset] / sum(allocation.values())).quantize(CENT, rounding=ROUND_DOWN)
        eligible = [ticker for ticker in names if lot_cost(ticker, asset) <= limit]
        if not eligible:
            return [min(names, key=lambda ticker: lot_cost(ticker, asset))]
        if mode == 'compact':
            return [min(eligible, key=lambda ticker: lot_cost(ticker, asset))]
        if mode == 'horizon' and asset == 'bonds':
            return [min(eligible, key=lambda ticker: (BOND_MATURITY[ticker] > target, abs((BOND_MATURITY[ticker] - target).days)))]
        if mode == 'horizon':
            eligible = [ticker for ticker in eligible if ticker in category_stocks] or eligible
        maximum = min(len(eligible), 4 if asset == 'stocks' else 2)
        selection = []
        for ticker in eligible:
            candidate = [*selection, ticker]
            if max(lot_cost(item, asset) for item in candidate) * len(candidate) <= limit:
                selection = candidate
            if len(selection) == maximum:
                break
        return selection or eligible[:1]

    variants = []
    for mode in [preferred, *(mode for mode in VARIANTS if mode != preferred)]:
        name, description = VARIANTS[mode]
        groups = {asset: choices(asset, mode) for asset in pools}
        result = build_portfolio(profile, Snapshot(), budget, groups=groups)
        if mode == 'horizon' and horizon is None:
            description = 'Ориентир — три года. В сохранённом профиле нет ответа о горизонте.'
        if mode == 'horizon' and groups['bonds'] and BOND_MATURITY[groups['bonds'][0]] > target:
            description += ' Ближайший доступный выпуск погашается после выбранного срока.'
        result.update(id=mode, name=name, description=description,
                      position_count=sum(row.get('lots', 0) > 0 for row in result['positions']))
        variants.append(result)
    return {**variants[0], 'variants': variants, 'catalog': instrument_catalog()}
