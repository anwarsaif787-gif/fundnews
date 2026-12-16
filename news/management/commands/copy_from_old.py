"""One-time copy of stories and articles from an old database into the current one.

Set OLD_DATABASE_URL (the old connection string) in the environment, then run:
    python manage.py copy_from_old
It only runs when the current database has no stories yet, so it is safe to leave in the build.
"""
import os

from django.core.management.base import BaseCommand
from django.db import connections

from news.models import Article, Category, Firm, Market, Source, Story

BATCH = 500


class Command(BaseCommand):
    help = "Copy stories and articles from OLD_DATABASE_URL into this database (once)."

    def handle(self, *args, **options):
        if 'old' not in connections.databases:
            self.stdout.write("OLD_DATABASE_URL is not set: nothing to copy.")
            return
        if Story.objects.exists():
            self.stdout.write("This database already has stories: nothing to copy.")
            return

        old = 'old'
        cats = {c.name: c for c in Category.objects.all()}
        markets = {m.slug: m for m in Market.objects.all()}
        firms = {f.slug: f for f in Firm.objects.all()}
        sources = {s.feed_url: s for s in Source.objects.all()}

        old_cat = {c.pk: cats.get(c.name) for c in Category.objects.using(old)}
        old_market = {m.pk: markets.get(m.slug) for m in Market.objects.using(old)}
        old_firm = {f.pk: firms.get(f.slug) for f in Firm.objects.using(old)}
        old_source = {s.pk: sources.get(s.feed_url) for s in Source.objects.using(old)}

        story_map = {}  # old id -> new Story
        old_stories = Story.objects.using(old).order_by('id')
        batch, old_ids = [], []

        def flush_stories():
            created = Story.objects.bulk_create(batch)
            for oid, st in zip(old_ids, created):
                story_map[oid] = st
            batch.clear()
            old_ids.clear()

        for s in old_stories.iterator(chunk_size=BATCH):
            batch.append(Story(
                title=s.title, link=s.link, publisher=s.publisher,
                category=old_cat.get(s.category_id), market=old_market.get(s.market_id),
                amount_usd=s.amount_usd, article_count=s.article_count,
                overview=s.overview, published=s.published))
            old_ids.append(s.pk)
            if len(batch) >= BATCH:
                flush_stories()
        if batch:
            flush_stories()
        self.stdout.write(f"Stories copied: {len(story_map)}")

        Through = Story.firms.through
        links = []
        for row in Through.objects.using(old).iterator(chunk_size=2000):
            st, fm = story_map.get(row.story_id), old_firm.get(row.firm_id)
            if st and fm:
                links.append(Through(story_id=st.pk, firm_id=fm.pk))
        Through.objects.bulk_create(links, batch_size=BATCH, ignore_conflicts=True)
        self.stdout.write(f"Firm links copied: {len(links)}")

        arts, n = [], 0
        for a in Article.objects.using(old).order_by('id').iterator(chunk_size=BATCH):
            src = old_source.get(a.source_id)
            if not src:
                continue
            st = story_map.get(a.story_id)
            arts.append(Article(
                source=src, category=old_cat.get(a.category_id), story=st, title=a.title,
                link=a.link, summary=a.summary, published=a.published))
            if len(arts) >= BATCH:
                Article.objects.bulk_create(arts, ignore_conflicts=True)
                n += len(arts)
                arts.clear()
        if arts:
            Article.objects.bulk_create(arts, ignore_conflicts=True)
            n += len(arts)
        self.stdout.write(f"Articles copied: {n}")
