"""Read public MOEX equity quotes and calculate whole lots for a survey allocation."""

import argparse
import json
import re
import ssl
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from decimal import Decimal, InvalidOperation
from functools import lru_cache
from time import monotonic
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import urlopen


ISS_SHARES = "https://iss.moex.com/iss/engines/stock/markets/shares/boards/TQBR/securities"
ISS_BONDS = "https://iss.moex.com/iss/engines/stock/markets/bonds/boards/TQOB/securities"
CACHE_SECONDS = 300


def positive_decimal(value):
    number = Decimal(str(value))
    if not number.is_finite() or number <= 0:
        raise ValueError("Expected a finite positive number")
    return number


def table_row(table):
    if not table["data"]:
        return {}
    return dict(zip(table["columns"], table["data"][0]))


def market_quote(security, market, asset):
    lot_size = security.get('LOTSIZE')
    if type(lot_size) is not int or lot_size <= 0:
        raise ValueError('Missing or invalid lot size')
    last = market.get('LAST')
    quote_date = ((market.get('SYSTIME') or '').split(' ')[0] if last else security.get('PREVDATE'))
    if asset == 'bonds':
        if security.get('FACEUNIT') not in ('SUR', 'RUB'):
            raise ValueError('Expected a ruble-denominated bond')
        accrued = Decimal(str(security['ACCRUEDINT']))
        if not accrued.is_finite() or accrued < 0:
            raise ValueError('Invalid accrued interest')
        price = positive_decimal(last or security.get('PREVPRICE')) * positive_decimal(security['FACEVALUE']) / 100 + accrued
    else:
        price = positive_decimal(last or security.get('PREVPRICE'))
    timestamp = quote_date
    if last and quote_date and market.get('UPDATETIME'):
        timestamp = f"{quote_date}T{market['UPDATETIME']}+03:00"
    return price, lot_size, 'last_trade' if last else 'previous_session', timestamp


class MoexQuotes:
    def __init__(self, *, ca_file=None, ssl_context=None):
        self.context = ssl_context if ssl_context is not None else ssl.create_default_context(cafile=ca_file)

    @lru_cache(maxsize=128)
    def _fetch(self, ticker, cache_period, asset='stocks'):
        fields = urlencode({
            "iss.meta": "off",
            "iss.only": "securities,marketdata",
            "securities.columns": "SECID,LOTSIZE,PREVPRICE,PREVDATE,FACEVALUE,FACEUNIT,ACCRUEDINT",
            "marketdata.columns": "SECID,LAST,UPDATETIME,SYSTIME",
        })
        base = ISS_BONDS if asset == 'bonds' else ISS_SHARES
        with urlopen(f"{base}/{ticker}.json?{fields}", context=self.context, timeout=5) as response:
            payload = json.load(response, parse_float=Decimal)
        security = table_row(payload["securities"])
        market = table_row(payload["marketdata"])
        if security.get('SECID') != ticker:
            raise ValueError('Unexpected instrument')
        return market_quote(security, market, asset)

    def get(self, ticker, asset='stocks'):
        return self._fetch(ticker, int(monotonic() // CACHE_SECONDS), asset)

    def board(self, asset):
        return self._board(asset, int(monotonic() // CACHE_SECONDS))

    @lru_cache(maxsize=12)
    def _board(self, asset, cache_period):
        base = ISS_BONDS if asset == 'bonds' else ISS_SHARES
        query = urlencode({
            'iss.meta': 'off', 'iss.only': 'securities,marketdata',
            'securities.columns': 'SECID,SHORTNAME,SECNAME,LOTSIZE,INSTRID,SECTYPE,FACEVALUE,FACEUNIT,ACCRUEDINT,PREVPRICE,PREVDATE,MATDATE',
            'marketdata.columns': 'SECID,LAST,UPDATETIME,SYSTIME,VALTODAY_RUR',
        })
        with urlopen(f'{base}.json?{query}', context=self.context, timeout=7) as response:
            payload = json.load(response, parse_float=Decimal)

        def rows(table):
            return (dict(zip(table['columns'], row)) for row in table['data'])

        market = {row['SECID']: row for row in rows(payload['marketdata'])}
        instruments = []
        for security in rows(payload['securities']):
            ticker = security['SECID']
            if not re.fullmatch(r'[A-Z0-9]{1,14}', ticker) or security.get('FACEUNIT') not in ('SUR', 'RUB'):
                continue
            try:
                maturity = None
                if asset == 'bonds':
                    if not str(security.get('SHORTNAME') or '').startswith('ОФЗ'):
                        continue
                    maturity = date.fromisoformat(security['MATDATE'])
                    if maturity <= date.today():
                        continue
                elif security.get('INSTRID') != 'EQIN' or str(security.get('SECTYPE')) not in ('1', '2'):
                    continue
                current = market.get(ticker, {})
                quote = market_quote(security, current, asset)
                quote_day = date.fromisoformat(quote[3][:10])
                if (date.today() - quote_day).days > 10:
                    continue
            except (ValueError, KeyError, TypeError, InvalidOperation):
                continue
            instruments.append({'ticker': ticker, 'name': security.get('SHORTNAME') or ticker, 'asset': asset,
                                'maturity': maturity, 'turnover': current.get('VALTODAY_RUR') or 0, 'quote': quote})
        return instruments


def calculate_portfolio(allocation, tickers, quotes, *, budget=None):
    """Use the survey's allocation percentages and a curated basket of TQBR equities."""
    tickers = list(dict.fromkeys(ticker.strip().upper() for ticker in tickers))
    if not 1 <= len(tickers) <= 5 or any(not re.fullmatch(r"[A-Z0-9]{1,14}", ticker) for ticker in tickers):
        raise ValueError("Supply between one and five valid equity tickers")
    equity_percent = Decimal(str(allocation["stocks"]))
    if not equity_percent.is_finite() or not 0 <= equity_percent <= 100:
        raise ValueError("Equities must be between 0 and 100 percent")
    budget = positive_decimal(budget) if budget is not None else None
    result = {"allocation": allocation, "currency": "RUB", "positions": []}
    if equity_percent == 0:
        if budget is not None:
            result.update(spent_on_equities=Decimal(0), unspent_budget=budget)
        return result

    equity_budget = budget * equity_percent / 100 if budget is not None else None
    target = equity_budget / len(tickers) if equity_budget is not None else None
    spent = Decimal(0)
    missing_quotes = 0

    def position(ticker):
        row = {"ticker": ticker, "target_percent": equity_percent / len(tickers)}
        try:
            price, lot_size, source, timestamp = quotes.get(ticker)
        except (URLError, OSError, ValueError, KeyError, TypeError, InvalidOperation):
            return {**row, "status": "quote_unavailable"}
        row.update(status="priced", price_per_share=price, lot_size=lot_size, price_source=source, price_as_of=timestamp)
        if target is not None:
            lot_price = price * lot_size
            lots = int(target // lot_price)
            row.update(lots=lots, amount=lot_price * lots)
        return row

    with ThreadPoolExecutor(max_workers=len(tickers)) as pool:
        for row in pool.map(position, tickers):
            result["positions"].append(row)
            missing_quotes += row["status"] == "quote_unavailable"
            spent += row.get("amount", Decimal(0))
    result["missing_quotes"] = missing_quotes
    if budget is not None:
        result.update(spent_on_equities=spent, unspent_budget=budget - spent)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stocks", required=True, help="Equity allocation in percent from the survey")
    parser.add_argument("--tickers", nargs="+", required=True, help="Up to five TQBR equity tickers")
    parser.add_argument("--budget", help="Optional educational budget in rubles")
    parser.add_argument("--ca-file", help="PEM file containing the trusted root certificate for MOEX ISS")
    args = parser.parse_args()
    try:
        result = calculate_portfolio({"stocks": args.stocks}, args.tickers, MoexQuotes(ca_file=args.ca_file), budget=args.budget)
    except (ValueError, KeyError, OSError, InvalidOperation) as error:
        parser.error(str(error))
    print(json.dumps(result, indent=2, ensure_ascii=False, default=str))


if __name__ == "__main__":
    main()
