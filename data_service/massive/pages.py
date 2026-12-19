"""Follow pages within the original Massive endpoint."""
from urllib.parse import urlsplit


def endpoint(url):
    path = urlsplit(url).path
    return path.rsplit('/', 2)[0] if '/range/' in path else path


def check_page_url(url, expected):
    if not isinstance(url, str):
        raise ValueError('Invalid Massive next page')
    parts = urlsplit(url)
    if parts.scheme != 'https' or parts.netloc != 'api.massive.com' or endpoint(url) != expected:
        raise ValueError('Invalid Massive page endpoint')


async def fetch_page(initial_url, url, fetch_json):
    expected = endpoint(initial_url)
    check_page_url(url, expected)
    data = await fetch_json(url)
    if not isinstance(data, dict):
        raise ValueError('Invalid Massive page response')
    next_url = data.get('next_url')
    if next_url is not None:
        check_page_url(next_url, expected)
        if next_url == url:
            raise ValueError('Repeated Massive page')
    return data


async def pages(url, fetch_json):
    initial_url = url
    seen = set()
    while url is not None:
        if url in seen:
            raise ValueError('Repeated Massive page')
        seen.add(url)
        data = await fetch_page(initial_url, url, fetch_json)
        yield data
        url = data.get('next_url')
