import html
import re

import httpx

from .domain import SourcePageError

PAGE_TIMEOUT = httpx.Timeout(1.5, connect=1.0)
HIDDEN_MARKUP_PATTERN = re.compile(r"<(script|style)\b.*?</\1>", re.DOTALL | re.IGNORECASE)
BLOCK_TAG_PATTERN = re.compile(
    r"</?(p|div|li|ul|ol|br|h[1-6]|tr|td|th|section|article|header|footer|nav|aside|main)\b[^>]*>",
    re.IGNORECASE,
)
INLINE_TAG_PATTERN = re.compile(r"<[^>]+>")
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
    visible_markup = HIDDEN_MARKUP_PATTERN.sub(" ", response.text)
    return html.unescape(INLINE_TAG_PATTERN.sub(" ", BLOCK_TAG_PATTERN.sub("\n", visible_markup)))
