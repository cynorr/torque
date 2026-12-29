"""Scan and Review configuration and Massive credentials."""
from dataclasses import dataclass
from datetime import time
import json
import math
import os
from pathlib import Path

from ..config import DEFAULT_CREDENTIALS, credential_values

CONFIG_PATH = Path(__file__).resolve().parents[2] / 'config' / 'scan.json'


@dataclass(frozen=True)
class Thresholds:
    minimum_mdv20_usd: float
    minimum_adr20_percent: float

    def __post_init__(self):
        for value in (self.minimum_mdv20_usd, self.minimum_adr20_percent):
            if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
                raise ValueError('Scan thresholds must be finite and nonnegative')


@dataclass(frozen=True)
class ScanConfig(Thresholds):
    etf: Thresholds
    leveraged_etf: Thresholds
    minimum_daily_bars: int
    close_price_above_usd: float
    momentum_top_n: int


def load_config(path=None):
    settings = json.loads(Path(path or CONFIG_PATH).read_text())
    for key in ('etf', 'leveraged_etf'):
        settings[key] = Thresholds(**settings[key])
    return ScanConfig(**{key: value for key, value in settings.items() if key not in ('massive', 'review')})


def ready_time():
    return time.fromisoformat(json.loads(CONFIG_PATH.read_text())['massive']['ready_at_et'])


def post_event_days():
    days = json.loads(CONFIG_PATH.read_text())['review']['post_event_days']
    if type(days) is not int or days < 0:
        raise ValueError('Review post-event days must be a nonnegative integer')
    return days


def directory_for_database(path):
    parent = Path(path).parent
    return (parent.parent if parent.name == 'massive' else parent) / 'symbol-directory.json'


def read_massive_token(path: Path = DEFAULT_CREDENTIALS) -> str:
    token = os.environ.get('MASSIVE_API_KEY', '').strip()
    return token or credential_values(path, 'massive', 'api_key')[0]
