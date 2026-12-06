from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone
from news.models import Article, Story
from news.services import is_blocked_publisher, is_noise, load_context, process_article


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
            checked = checked.filter(published__gte=timezone.now() - timedelta(days=3))
        for a in checked:
            if is_noise(a.title) or is_blocked_publisher(a.title, a.source.name):
                a.delete()
                removed += 1
        if removed:
            self.stdout.write(f"Removed {removed} items that are not news or are from India-only publishers.")
        if opts['reset']:
            Story.objects.all().delete()
        else:
            Story.objects.filter(articles__isnull=True).delete()
        ctx = load_context()
        n = 0
        for a in (Article.objects.filter(story__isnull=True)
                  .select_related('source').order_by('published')):
            process_article(a, ctx)
            n += 1
        self.stdout.write(f"Organized {n} articles into {Story.objects.count()} stories.")
