from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from news.models import Article, Story
from news.services import is_fund_close

KEEP_DAYS = 14         # ordinary news is kept this long
KEEP_CLOSE_DAYS = 90   # fund closes are kept longer, for the "Fund closes" page


class Command(BaseCommand):
    help = "Delete news older than two weeks (fund closes are kept 90 days) so the database stays small"

    def handle(self, *args, **opts):
        now = timezone.now()
        cut = now - timedelta(days=KEEP_DAYS)
        close_cut = now - timedelta(days=KEEP_CLOSE_DAYS)
        old = Story.objects.filter(published__lt=cut).only('id', 'title', 'published')
        drop = [s.id for s in old if not (s.published >= close_cut and is_fund_close(s.title))]
        gone = Article.objects.filter(story_id__in=drop).delete()[0]
        gone += Article.objects.filter(story__isnull=True, published__lt=cut).delete()[0]
        Story.objects.filter(articles__isnull=True).delete()
        self.stdout.write(f"Removed {len(drop)} old stories and {gone} old articles.")
