import time
from datetime import timedelta

from django.core.management.base import BaseCommand
from django.db.models.functions import Length
from django.utils import timezone

from news import ai
from news.models import Story
from news.services import is_relevant
from news.views import ai_material, recent_stories, visible_stories

_retried = {}


class Command(BaseCommand):
    help = "Write a short AI overview for recent stories that have none (needs GROQ_API_KEY)"

    def add_arguments(self, parser):
        parser.add_argument('--limit', type=int, default=20)

    def handle(self, *args, limit=20, **opts):
        if not ai.enabled():
            self.stdout.write("GROQ_API_KEY is not set; skipping.")
            return
        # Remove any overview that was cut off mid-sentence by an earlier version
        # (The database does the check itself, so no overview text is downloaded each run.)
        (Story.objects.exclude(overview='')
         .exclude(overview__regex=r'[.!?"\'”’)]$').update(overview=''))
        since = timezone.now() - timedelta(days=14)
        done = tried = 0
        # First: the stories the home page shows right now (top story, headlines, topic lists, feed).
        # Each gets a full overview, or a better one if its overview is still short.
        try:
            shown = visible_stories(recent_stories(), timezone.now())
        except Exception as e:
            shown = []
            self.stdout.write(f"Could not list the shown stories: {e}")
        for s in shown:
            if tried >= limit + 40:
                break
            if s.overview and len(s.overview) >= 300:
                continue
            tried += 1
            try:
                text = ai.make_overview(s.title, ai_material(s), labels=ai.story_labels(s))
            except ai.RateLimited:
                self.stdout.write("Rate limit reached; will continue next time.")
                self.stdout.write(f"Wrote {done} overviews ({tried} tried).")
                return
            except Exception as e:
                self.stdout.write(f"AI error: {e}")
                break
            if text and len(text) > len(s.overview or '') + 40:
                Story.objects.filter(pk=s.pk).update(overview=text)
                done += 1
            time.sleep(2.0)
        qs = Story.objects.filter(published__gte=since, overview='').order_by('-published')
        # Articles are read only for the few stories that really get an overview, not for all 300.
        for s in qs.select_related('category', 'market').prefetch_related('firms')[:120]:
            if tried >= limit:
                break
            if not is_relevant(s):
                continue
            excerpts = ai_material(s)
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
            time.sleep(2.0)
        # Then try again for stories whose overview is still short, now that more text may be readable.
        # A longer result replaces it; otherwise the old one stays. Each story is retried once a day.
        short = Story.objects.annotate(n=Length('overview')).filter(
            published__gte=since, n__gt=0, n__lt=300).order_by('-published')
        for s in short.select_related('category', 'market').prefetch_related('firms')[:80]:
            if tried >= limit + 40:
                break
            if time.time() - _retried.get(s.pk, 0) < 3600 or not is_relevant(s):
                continue
            _retried[s.pk] = time.time()
            excerpts = ai_material(s)
            tried += 1
            try:
                text = ai.make_overview(s.title, excerpts, labels=ai.story_labels(s))
            except Exception:
                break
            if text and len(text) > len(s.overview) + 40:
                s.overview = text
                s.save(update_fields=['overview'])
                done += 1
            time.sleep(2.0)
        self.stdout.write(f"Wrote {done} overviews ({tried} tried).")
