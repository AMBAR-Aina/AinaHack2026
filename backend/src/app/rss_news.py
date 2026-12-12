import re
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from html.parser import HTMLParser
from typing import Annotated
from xml.parsers import expat

import httpx
from pydantic import BaseModel, Field, HttpUrl, ValidationError

from .domain import FactCheckError

USER_AGENT = "AinaHack2026/0.1"
REQUEST_TIMEOUT_SECONDS = 6.0
CONNECT_TIMEOUT_SECONDS = 3.0
KEEPALIVE_EXPIRY_SECONDS = 60.0
HTTP_CLIENT = httpx.Client(
    timeout=httpx.Timeout(REQUEST_TIMEOUT_SECONDS, connect=CONNECT_TIMEOUT_SECONDS),
    limits=httpx.Limits(
        max_connections=20,
        max_keepalive_connections=15,
        keepalive_expiry=KEEPALIVE_EXPIRY_SECONDS,
    ),
    follow_redirects=True,
)
MIN_KEYWORD_LENGTH = 4
MIN_TOKEN_OVERLAP = 2
WORD_PATTERN = re.compile(r"[a-z0-9]+")
VALID_RSS_ROOT_TAGS = frozenset({"rss", "rdf"})
BLOCK_HTML_TAGS = frozenset(
    {
        "address",
        "article",
        "blockquote",
        "br",
        "dd",
        "div",
        "dt",
        "h1",
        "h2",
        "h3",
        "h4",
        "h5",
        "h6",
        "hr",
        "li",
        "p",
        "pre",
        "section",
        "tr",
    }
)
IGNORED_HTML_TAGS = frozenset({"script", "style"})


@dataclass(frozen=True)
class NewsFeed:
    name: str
    url: str


@dataclass(frozen=True)
class NewsArticle:
    source: str
    title: str
    summary: str
    url: str
    published_at: str


DEFAULT_FEEDS: tuple[NewsFeed, ...] = (
    NewsFeed(name="Verificat", url="https://www.verificat.cat/feed/"),
    NewsFeed(name="3CatInfo", url="https://api.3cat.cat/noticies?_format=rss&items_pagina=15"),
    NewsFeed(name="VilaWeb", url="https://www.vilaweb.cat/feed/"),
    NewsFeed(name="Ara", url="https://www.ara.cat/rss/"),
    NewsFeed(name="El Punt Avui", url="https://www.elpuntavui.cat/nacional.feed?type=rss"),
    NewsFeed(name="NacióDigital", url="https://www.naciodigital.cat/rss"),
    NewsFeed(name="betevé", url="https://beteve.cat/feed/"),
    NewsFeed(name="El Periódico", url="https://www.elperiodico.cat/ca/rss/rss_portada.xml"),
    NewsFeed(name="EFE Verifica", url="https://verifica.efe.com/feed/"),
    NewsFeed(name="Maldita.es", url="https://maldita.es/feed/"),
    NewsFeed(name="Newtral", url="https://www.newtral.es/feed/"),
    NewsFeed(name="elDiario.es Catalunya", url="https://www.eldiario.es/rss/catalunya/"),
    NewsFeed(name="La Vanguardia", url="https://www.lavanguardia.com/rss/home.xml"),
    NewsFeed(name="RTVE", url="https://api2.rtve.es/rss/temas_noticias.xml"),
)


class ValidatedRssItem(BaseModel):
    title: Annotated[str, Field(min_length=1)]
    link: HttpUrl
    summary: str = ""
    published_at: str = ""


@dataclass(frozen=True)
class _RawRssItem:
    title: str
    link: str
    summary: str
    published_at: str


class _HtmlTextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._parts: list[str] = []
        self._ignored_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        del attrs
        lowered = tag.lower()
        if lowered in IGNORED_HTML_TAGS:
            self._ignored_depth += 1
        elif self._ignored_depth == 0 and lowered in BLOCK_HTML_TAGS:
            self._parts.append(" ")

    def handle_endtag(self, tag: str) -> None:
        lowered = tag.lower()
        if lowered in IGNORED_HTML_TAGS and self._ignored_depth > 0:
            self._ignored_depth -= 1
        elif self._ignored_depth == 0 and lowered in BLOCK_HTML_TAGS:
            self._parts.append(" ")

    def handle_data(self, data: str) -> None:
        if self._ignored_depth == 0:
            self._parts.append(data)

    def extract(self) -> str:
        return " ".join("".join(self._parts).split())


class _RssItemCollector:
    def __init__(self) -> None:
        self.root_tag = ""
        self.items: list[_RawRssItem] = []
        self._path: list[str] = []
        self._item_depth: int | None = None
        self._fields: dict[str, list[str]] = {}

    def start_element(self, name: str, attrs: dict[str, str]) -> None:
        del attrs
        if not self.root_tag:
            self.root_tag = name
        self._path.append(name)
        if self._item_depth is None and _local_tag_name(name) == "item":
            self._item_depth = len(self._path)
            self._fields = {}

    def char_data(self, data: str) -> None:
        if self._item_depth is not None and len(self._path) == self._item_depth + 1:
            tag = self._path[-1]
            self._fields.setdefault(tag, []).append(data)

    def end_element(self, name: str) -> None:
        del name
        if self._item_depth is not None and len(self._path) == self._item_depth:
            title = _strip_html("".join(self._fields.get("title", ())))
            link = _normalize_whitespace("".join(self._fields.get("link", ())))
            description = _strip_html("".join(self._fields.get("description", ())))
            content_encoded = _strip_html("".join(self._fields.get("content:encoded", ())))
            pub_date = _normalize_whitespace("".join(self._fields.get("pubDate", ())))
            dc_date = _normalize_whitespace("".join(self._fields.get("dc:date", ())))
            self.items.append(
                _RawRssItem(
                    title=title,
                    link=link,
                    summary=description or content_encoded,
                    published_at=pub_date or dc_date,
                )
            )
            self._item_depth = None
            self._fields = {}
        self._path.pop()


def _local_tag_name(tag: str) -> str:
    return tag.rsplit(":", maxsplit=1)[-1].lower()


def _normalize_whitespace(text: str) -> str:
    return " ".join(text.split())


def _strip_html(raw_html: str) -> str:
    extractor = _HtmlTextExtractor()
    extractor.feed(raw_html)
    extractor.close()
    return extractor.extract()


def _reject_xml_entity(*_args: object) -> None:
    raise FactCheckError("RSS XML must not declare XML entities.")


def _parse_rss_xml(content: bytes, *, feed_name: str) -> tuple[_RawRssItem, ...]:
    collector = _RssItemCollector()
    parser = expat.ParserCreate()
    parser.StartElementHandler = collector.start_element
    parser.EndElementHandler = collector.end_element
    parser.CharacterDataHandler = collector.char_data
    parser.EntityDeclHandler = _reject_xml_entity
    parser.UnparsedEntityDeclHandler = _reject_xml_entity
    is_final = True
    try:
        parser.Parse(content, is_final)
    except expat.ExpatError as error:
        raise FactCheckError(f"RSS feed {feed_name} returned malformed XML.") from error
    if _local_tag_name(collector.root_tag) not in VALID_RSS_ROOT_TAGS:
        raise FactCheckError(
            f"RSS feed {feed_name} returned unexpected root element <{collector.root_tag}>."
        )
    return tuple(collector.items)


def _validate_rss_item(raw_item: _RawRssItem, *, source: str) -> NewsArticle | None:
    article: NewsArticle | None = None
    try:
        validated = ValidatedRssItem.model_validate(
            {
                "title": raw_item.title,
                "link": raw_item.link,
                "summary": raw_item.summary,
                "published_at": raw_item.published_at,
            }
        )
    except ValidationError:
        validated = None
    if validated is not None:
        article = NewsArticle(
            source=source,
            title=validated.title,
            summary=validated.summary,
            url=str(validated.link),
            published_at=validated.published_at,
        )
    return article


def fetch_rss_feed(feed: NewsFeed, *, limit: int = 15) -> tuple[NewsArticle, ...]:
    try:
        response = HTTP_CLIENT.get(
            feed.url,
            headers={"User-Agent": USER_AGENT},
        )
        response.raise_for_status()
    except httpx.HTTPError as error:
        raise FactCheckError(f"RSS feed request failed for {feed.name}.") from error
    raw_items = _parse_rss_xml(response.content, feed_name=feed.name)
    articles: list[NewsArticle] = []
    if limit > 0:
        for raw_item in raw_items:
            article = _validate_rss_item(raw_item, source=feed.name)
            if article is not None:
                articles.append(article)
                if len(articles) >= limit:
                    break
    return tuple(articles)


def _fetch_feed_outcome(feed: NewsFeed, *, limit: int) -> tuple[tuple[NewsArticle, ...], str]:
    try:
        return fetch_rss_feed(feed, limit=limit), ""
    except FactCheckError as error:
        return (), str(error)


def fetch_news_articles(
    feeds: tuple[NewsFeed, ...] = DEFAULT_FEEDS,
    *,
    limit_per_feed: int = 12,
) -> tuple[NewsArticle, ...]:
    if len(feeds) > 1:
        with ThreadPoolExecutor(max_workers=len(feeds)) as executor:
            outcomes = tuple(
                executor.map(
                    lambda feed: _fetch_feed_outcome(feed, limit=limit_per_feed),
                    feeds,
                )
            )
    else:
        outcomes = tuple(_fetch_feed_outcome(feed, limit=limit_per_feed) for feed in feeds)
    articles: list[NewsArticle] = []
    seen_urls: set[str] = set()
    errors: list[str] = []
    succeeded_feeds = 0
    for feed_articles, error_message in outcomes:
        if error_message:
            errors.append(error_message)
        else:
            succeeded_feeds += 1
            for article in feed_articles:
                if article.url not in seen_urls:
                    seen_urls.add(article.url)
                    articles.append(article)
    if succeeded_feeds == 0:
        details = "; ".join(errors) if errors else "no feeds configured"
        raise FactCheckError(f"All RSS feeds failed: {details}")
    return tuple(articles)


def _tokenize_keywords(text: str) -> frozenset[str]:
    decomposed = unicodedata.normalize("NFKD", text)
    ascii_folded = "".join(
        char for char in decomposed if not unicodedata.combining(char)
    ).casefold()
    return frozenset(
        token for token in WORD_PATTERN.findall(ascii_folded) if len(token) >= MIN_KEYWORD_LENGTH
    )


def _negative_score(scored_article: tuple[int, NewsArticle]) -> int:
    return -scored_article[0]


def select_relevant_articles_by_keywords(
    query: str,
    articles: tuple[NewsArticle, ...],
    *,
    limit: int = 5,
    min_overlap: int = MIN_TOKEN_OVERLAP,
) -> tuple[NewsArticle, ...]:
    required_overlap = max(1, min_overlap)
    query_tokens = _tokenize_keywords(query)
    scored: list[tuple[int, NewsArticle]] = []
    if len(query_tokens) >= required_overlap and limit > 0:
        for article in articles:
            article_tokens = _tokenize_keywords(f"{article.title} {article.summary}")
            overlap = len(query_tokens & article_tokens)
            if overlap >= required_overlap:
                scored.append((overlap, article))
        scored.sort(key=_negative_score)
    return tuple(article for _, article in scored[:limit])
