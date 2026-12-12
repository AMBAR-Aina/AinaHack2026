import html
import re

import httpx

from .domain import SourcePageError

PAGE_TIMEOUT = httpx.Timeout(1.5, connect=1.0)
MARKUP_PATTERN = re.compile(r"<(script|style)\b.*?</\1>|<[^>]+>", re.DOTALL | re.IGNORECASE)
HTTP_CLIENT = httpx.Client(
    timeout=PAGE_TIMEOUT,
    follow_redirects=True,
    headers={"User-Agent": "Mozilla/5.0 (compatible; fals.cat source check)"},
)


def read_page_text(url: str) -> str:
    try:
        response = HTTP_CLIENT.get(url)
        response.raise_for_status()
    except httpx.HTTPError as error:
        raise SourcePageError(f"Could not read the source page {url}.") from error
    return html.unescape(MARKUP_PATTERN.sub(" ", response.text))
