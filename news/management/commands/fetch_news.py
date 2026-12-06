import feedparser
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from time import mktime
from django.core.management.base import BaseCommand
from news.models import Source, Category, Article
from news.services import FEED_AGENT, is_blocked_publisher, is_noise, keyword_match, load_context, process_article, tidy


class Command(BaseCommand):
    help = "Fetch new articles from all sources and group them into stories"

    def handle(self, *args, **kwargs):
        ctx = load_context()
        added = 0
        oldest = datetime.now(timezone.utc) - timedelta(days=7)  # older news is not stored

        sources = list(Source.objects.all())

        def load(src):
            try:
                return feedparser.parse(src.feed_url, agent=FEED_AGENT)
            except Exception:
                return feedparser.FeedParserDict(entries=[])

        # Download the feeds six at a time (the slow part), then store the articles one by one.
        with ThreadPoolExecutor(max_workers=6) as pool:
            feeds = list(pool.map(load, sources))

        for source, feed in zip(sources, feeds):
            self.stdout.write(f"{source.name}: {len(feed.entries)} items found")

            # One database question per feed, not one per article.
            seen = set(Article.objects.filter(link__in=[e.get("link") for e in feed.entries if e.get("link")])
                       .values_list("link", flat=True))

            for e in feed.entries:
                link = e.get("link")
                title = e.get("title")
                if not link or not title:
                    continue
                if link in seen or is_noise(title) or is_blocked_publisher(title, source.name):
                    continue
                seen.add(link)

                text = tidy(title, source.name)[0].lower()
                category = next((c for c in ctx['categories']
                                 if keyword_match(text, c.keywords)), None)

                t = e.get("published_parsed")
                published = (
                    datetime.fromtimestamp(mktime(t), tz=timezone.utc)
                    if t else datetime.now(timezone.utc)
                )

                if published < oldest:
                    continue

                article = Article.objects.create(
                    source=source,
                    category=category,
                    title=title[:300],
                    link=link[:1000],
                    summary=e.get("summary", "")[:1000],
                    published=published,
                )
                process_article(article, ctx)
                added += 1

        self.stdout.write(f"Done. Added {added} new articles.")
