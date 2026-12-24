"""Follow split pages only within the original Massive endpoint."""
from urllib.parse import urlsplit


async def pages(url, fetch_json):
    expected = urlsplit(url).path
    seen = set()
    while url is not None:
        if not isinstance(url, str):
            raise ValueError('Invalid Massive next page')
        parts = urlsplit(url)
        if parts.scheme != 'https' or parts.netloc != 'api.massive.com' or parts.path != expected:
            raise ValueError('Invalid Massive page endpoint')
        if url in seen:
            raise ValueError('Repeated Massive page')
        seen.add(url)
        data = await fetch_json(url)
        if not isinstance(data, dict):
            raise ValueError('Invalid Massive page response')
        yield data
        url = data.get('next_url')
