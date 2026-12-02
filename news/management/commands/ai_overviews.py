import time
from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from news import ai
from news.models import Story
from news.services import is_relevant
from news.views import clean_summary


class Command(BaseCommand):
    help = "Write a short AI overview for recent stories that have none (needs GROQ_API_KEY)"

    def add_arguments(self, parser):
        parser.add_argument('--limit', type=int, default=20)

    def handle(self, *args, limit=20, **opts):
        if not ai.enabled():
            self.stdout.write("GROQ_API_KEY is not set; skipping.")
            return
        # Remove any overview that was cut off mid-sentence by an earlier version
        for s in Story.objects.exclude(overview='').only('id', 'overview'):
            if s.overview[-1] not in '.!?"\'”’)':
                Story.objects.filter(pk=s.pk).update(overview='')
        since = timezone.now() - timedelta(days=3)
        done = tried = 0
        qs = Story.objects.filter(published__gte=since, overview='').order_by('-published')
        for s in qs.select_related('category', 'market').prefetch_related('articles')[:150]:
            if tried >= limit:
                break
            if not is_relevant(s):
                continue
            excerpts = [clean_summary(a.summary, a.title) for a in s.articles.all()]
            excerpts = [e for e in excerpts if e]
            tried += 1
            try:
                text = ai.make_overview(s.title, excerpts, labels=ai.story_labels(s))
            except ai.RateLimited:
                self.stdout.write("Rate limit reached; will continue next time.")
                break
            except Exception as e:
                self.stdout.write(f"AI error: {e}")
                break
            if text:
                s.overview = text
                s.save(update_fields=['overview'])
                done += 1
            time.sleep(2.5)
        self.stdout.write(f"Wrote {done} overviews ({tried} tried).")
