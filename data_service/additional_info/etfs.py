"""Reviewed US funds for manual Scan. Research permissions are independent."""
from datetime import date
import json
from pathlib import Path
import re


def load_catalog(path):
    data = json.loads(path.read_text())
    verified_on = date.fromisoformat(data['verified_on']).isoformat()
    funds = data['funds']
    parents = set()
    for ticker, product in funds.items():
        if not (re.fullmatch('[A-Z]+', ticker) and product['name'] and product['source'].startswith('https://')):
            raise ValueError(f'Invalid ETF identity: {ticker}')
        parent = product.get('underlying')
        if parent is None:
            if not product.get('exposure') or 'multiple' in product:
                raise ValueError(f'Invalid ETF exposure: {ticker}')
        else:
            if (not re.fullmatch('[A-Z]+', parent) or parent in parents or
                    'underlying' in funds.get(parent, {}) or product.get('multiple') not in (2, 3)):
                raise ValueError(f'Invalid leveraged ETF mapping: {ticker}')
            parents.add(parent)
    return verified_on, funds


VERIFIED_ON, FUNDS = load_catalog(Path(__file__).resolve().parents[2] / 'config/etfs.json')


def scan_funds(directory):
    """Require both reviewed identity and independent ETF flags for the pair."""
    result = {}
    for ticker, product in FUNDS.items():
        symbol = ticker + '.US'
        if directory.get(symbol, {}).get('etf') is not True:
            continue
        parent = product.get('underlying')
        if parent and directory.get(parent + '.US', {}).get('etf') is not (parent in FUNDS):
            continue
        result[symbol] = product
    return result
