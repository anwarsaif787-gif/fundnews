from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone
from news.models import Article, Category, Story
from news.services import infer_market, is_blocked_publisher, is_fund_close, is_noise, load_context, process_article


class Command(BaseCommand):
    help = "Group existing articles into stories and tag topics, markets, firms and fund sizes"

    def add_arguments(self, parser):
        parser.add_argument('--all', action='store_true', help='Check every article, not only recent ones')
        parser.add_argument('--reset', action='store_true',
                            help='Delete all stories and group every article again')

    def handle(self, *args, **opts):
        removed = 0
        # Only recent articles are checked each time. Reading the whole table every refresh
        # used a lot of database network transfer.
        checked = Article.objects.select_related('source').only('id', 'title', 'source__name')
        if not opts['all']:
            checked = checked.filter(published__gte=timezone.now() - timedelta(days=8))
        for a in checked:
            if is_noise(a.title) or is_blocked_publisher(a.title, a.source.name):
                a.delete()
                removed += 1
        if removed:
            self.stdout.write(f"Removed {removed} items that are not news or are from India-only publishers.")
        # A story keeps the headline of its first article. If that headline is now filtered (stocks,
        # India, sports), drop the story. Its other articles are grouped again under their own headlines.
        bad = [st.pk for st in Story.objects.filter(
                   published__gte=timezone.now() - timedelta(days=15)).only('id', 'title', 'publisher')
               if is_noise(st.title) or is_blocked_publisher(st.title, st.publisher)]
        if bad:
            Story.objects.filter(pk__in=bad).delete()
            self.stdout.write(f"Dropped {len(bad)} stories with a filtered headline.")
        if opts['reset']:
            Story.objects.all().delete()
        else:
            Story.objects.filter(articles__isnull=True).delete()
        # Correct the topic of stories already saved
        fundraising = Category.objects.filter(name='Fundraising').first()
        if fundraising:
            (Story.objects.filter(title__iregex=r'fund-?rais(e|es|ed|ing)')
             .exclude(category=fundraising).update(category=fundraising))
        ctx = load_context()
        # Fund closes without a market (the headline names none): read it from the fund type or firm
        since = timezone.now() - timedelta(days=100)
        for st in Story.objects.filter(market__isnull=True, published__gte=since, category=fundraising) if fundraising else []:
            if is_fund_close(st.title):
                m = infer_market(st.title, ctx['markets'])
                if m:
                    st.market = m
                    st.save(update_fields=['market'])
        n = 0
        for a in (Article.objects.filter(story__isnull=True)
                  .select_related('source').order_by('published')):
            process_article(a, ctx)
            n += 1
        self.stdout.write(f"Organized {n} articles into {Story.objects.count()} stories.")
