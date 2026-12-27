import html as htmllib
import hashlib
import json
import re
import threading
import time
from datetime import timedelta

from django.conf import settings
from django.contrib.admin.views.decorators import staff_member_required
from django.core.mail import send_mail
from django.core.management import call_command
from django.http import HttpResponse, HttpResponseForbidden

from django.contrib.syndication.views import Feed
from django.core import signing
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import connection
from django.db.models import Count, Min
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.html import escape, strip_tags
from django.utils.safestring import mark_safe
from django.views.decorators.http import require_POST

from .models import Article, Category, Event, Firm, Market, Source, Story, Subscriber
from .summaries import fetch_article_text, fetch_description, probe
from . import ai
from .services import (FIRST_CLOSE_RE, MAX_CLOSE_USD, ROUND_RE, is_final_close, close_fund_name, close_manager,
                       format_usd, is_fund_close, is_relevant, keyword_match, load_context, process_article, tidy, tokens, GENERIC,
                       looks_like_news, SECTION_PAGE_RE, CUT_HEADLINE_RE)


# ---------- helpers ----------

def story_qs():
    return (Story.objects.select_related('category', 'market')
            .prefetch_related('articles__source', 'firms'))


CACHE_SECONDS = 1800  # 30 minutes: pages are rebuilt from the database only twice an hour


def cached(key, build):
    """Read from the database at most once every 5 minutes for each key."""
    value = cache.get(key)
    if value is None:
        value = build()
        cache.set(key, value, CACHE_SECONDS)
    return value


def bold_names(story):
    """The headline as safe HTML with the names of tracked firms in bold."""
    title = story.title
    names = []
    for f in story.firms.all():
        names.append(f.name)
        names.extend(x.strip() for x in f.aliases.split(',') if x.strip())
    names = sorted(set(names), key=len, reverse=True)
    spans = []
    for n in names:
        for m in re.finditer(r'(?<![\w])' + re.escape(n) + r'(?![\w])', title, re.I):
            if not any(m.start() < b and m.end() > a for a, b in spans):
                spans.append((m.start(), m.end()))
    out, pos = [], 0
    for a, b in sorted(spans):
        out.append(escape(title[pos:a]))
        out.append('<strong>' + escape(title[a:b]) + '</strong>')
        pos = b
    out.append(escape(title[pos:]))
    return mark_safe(''.join(out))


_GENERIC = {'the', 'a', 'an', 'new', 'us', 'uk', 'eu', 'private', 'private-equity', 'pe', 'fund', 'funds', 'global',
            'asian', 'european', 'american', 'top', 'how', 'why', 'what', 'who', 'is', 'as', 'in', 'on', 'at',
            'texas', 'sec', 'cftc', 'dol', 'ceo', 'cio'}


def lead_title_html(story):
    """Main headline with the company name in <strong> (styled red). Uses the tracked firm names;
    if none match, the first run of capitalised words that is not a generic word."""
    html = story.title_html
    if '<strong>' in str(html):
        return html
    words = story.title.split()
    start = None
    for i, w in enumerate(words):
        core = w.strip(',.:;()"\'')
        if core[:1].isupper() and core.lower() not in _GENERIC and not re.match(r'^[\W\d]', core):
            start = i
            break
    if start is None:
        return html
    end = start + 1
    while end < len(words) and end - start < 3:
        core = words[end].strip(',.:;()"\'')
        if core[:1].isupper() and core.lower() not in _GENERIC and not re.match(r'^[\W\d]', core):
            end += 1
        else:
            break
    name = ' '.join(words[start:end]).rstrip(',.:;')
    out = [escape(' '.join(words[:start])), '<strong>' + escape(name) + '</strong>',
           escape(words[end - 1][len(words[end - 1].rstrip(',.:;')):] + ' ' + ' '.join(words[end:]))]
    return mark_safe(' '.join(x for x in (out[0], out[1] + out[2].rstrip()) if x).replace('</strong> ', '</strong> ', 1))


def story_blurb(story, limit=520):
    """One short paragraph to show under a headline: the AI overview if there is one, otherwise
    the first publisher excerpt. Returns (text, is_ai)."""
    if story.overview:
        text, is_ai = story.overview, True
    else:
        text, is_ai = '', False
        for a in sorted(story.articles.all(), key=lambda a: a.published):
            text = clean_summary(a.summary, a.title)
            if text:
                break
    if len(text) > limit:
        text = text[:limit].rsplit(' ', 1)[0].rstrip(' ,;:-') + '…'
    return text, is_ai


def basic_line(story):
    """Shown until a summary exists: only facts we already hold, so nothing is guessed."""
    parts = [f"Reported by {story.publisher}."]
    if story.category_id:
        parts.append(f"Topic: {story.category.name}.")
    if story.amount_usd:
        parts.append(f"Amount in headline: {format_usd(story.amount_usd)}.")
    parts.append("Open the story for the original report.")
    return ' '.join(parts)


def same_pub(a, b):
    """True if two publisher names are the same outlet, e.g. "Financial Times" and
    "Financial Times Private Equity" (the second is a section of the first)."""
    x, y = a.lower().split(), b.lower().split()
    if not x or not y:
        return a == b
    n = min(len(x), len(y))
    return x[:n] == y[:n]


def seen_pub(name, seen):
    return any(same_pub(name, p) for p in seen)


def decorate(stories):
    """Add 'also reported by' publishers and a readable fund size to each story."""
    for s in stories:
        seen = {s.publisher}
        s.also = []
        for a in s.articles.all():
            _, pub = tidy(a.title, a.source.name)
            if not seen_pub(pub, seen):
                seen.add(pub)
                s.also.append({'publisher': pub, 'link': a.link})
        s.amount_text = format_usd(s.amount_usd)
        s.blurb, s.blurb_ai = story_blurb(s)
        s.blurb_basic = not s.blurb
        if s.blurb_basic:
            s.blurb = basic_line(s)
        s.title_html = bold_names(s)
        s.title_html = lead_title_html(s)
        pks = [a.pk for a in s.articles.all()]
        s.url = f"/story/{min(pks)}/" if pks else f"/s/{s.pk}/"
    return stories


def clean_summary(raw, title, min_chars=80, max_chars=300):
    """Ensure summary has consistent length: ~5-6 lines (80-300 chars).

    Rationale:
    - min_chars=80: Very low threshold - ensures we keep even short publisher meta descriptions
      rather than discarding them entirely. 80 chars ≈ 1.5-2 lines.
    - max_chars=300: ~5 lines maximum - caps at reasonable length for consistent display
    - Values chosen so that typical 5-6 line display at ~50-60 chars/line falls in 250-360 range,
      but we allow shorter to avoid losing real content from publishers with brief meta descriptions.
    - The 80-char minimum means we keep summaries down to ~1.5 lines, and the display logic
      will show whatever is available consistently.
    """
    text = htmllib.unescape(strip_tags(raw or ''))
    text = ' '.join(text.split())
    if not text:
        return ''
    # Keep text if it's at least 40 chars (minimum readable content)
    # If shorter, return empty to avoid displaying noise
    if len(text) < 40:
        return ''
    # If below min_chars but above 40, still return it - preserves short publisher content
    if len(text) > max_chars:
        text = text[:max_chars].rsplit(' ', 1)[0] + '…'
    return text


_ai_tried = {}  # story id -> time we last tried to write an AI overview
_summary_tried = {}  # article id -> time we last tried to fetch its summary


_bg_lock = threading.Lock()
_bg_last = 0.0


def ai_material(story, timeout=6):
    """What the AI may use: the article's opening paragraphs if readable, plus publisher excerpts."""
    arts = sorted(story.articles.all(), key=lambda a: a.published)
    excerpts = [e for e in (clean_summary(a.summary, a.title) for a in arts) if e][:2]
    texts = []
    for a in arts[:6]:
        text = fetch_article_text(a.link, timeout)
        if len(text) >= 120:
            texts.append(text[:1800])
        if sum(len(t) for t in texts) >= 1800 or len(texts) >= 2:
            break
    if texts and sum(len(t) for t in texts) >= 250:
        return texts + excerpts
    return excerpts


def _write_overviews(ids):
    """Background job: write AI overviews for these stories (the ones people are looking at)."""
    try:
        for story in story_qs().filter(pk__in=ids, overview=''):
            excerpts = ai_material(story)
            try:
                text = ai.make_overview(story.title, excerpts, timeout=15, labels=ai.story_labels(story))
            except ai.RateLimited:
                break
            except Exception:
                continue
            if text:
                Story.objects.filter(pk=story.pk).update(overview=text)
            time.sleep(2)
    finally:
        _bg_lock.release()


def _fill_visible(stories):
    """Start writing summaries for shown stories that have none. At most once a minute."""
    global _bg_last
    if not ai.enabled() or time.time() - _bg_last < 60:
        return
    ids = [s.id for s in stories if not s.overview and s.blurb_basic][:15]
    if ids and _bg_lock.acquire(blocking=False):
        _bg_last = time.time()
        threading.Thread(target=_write_overviews, args=(ids,), daemon=True).start()


_page_lock = threading.Lock()


def _prepare_story(story_id, article_ids, want_ai):
    """Background job for one opened story: fetch missing publisher summaries, then the AI overview."""
    try:
        for a in Article.objects.filter(pk__in=article_ids):
            text = fetch_description(a.link, timeout=5)
            if text:
                a.summary = text
                a.save(update_fields=['summary'])
        if want_ai:
            story = story_qs().get(pk=story_id)
            if not story.overview:
                excerpts = ai_material(story, timeout=4)
                try:
                    text = ai.make_overview(story.title, excerpts, timeout=8, labels=ai.story_labels(story))
                except Exception:
                    text = ''
                if text:
                    Story.objects.filter(pk=story_id).update(overview=text)
    except Exception:
        pass
    finally:
        _page_lock.release()
        connection.close()


def story_page(request, pk):
    article = get_object_or_404(Article.objects.select_related('story'), pk=pk)
    if not article.story_id:
        # The story was cleaned up or regrouped after this page was cached. Group the article again
        # so the summary page still opens; go to the publisher only if that is not possible.
        try:
            process_article(article, load_context())
            article.refresh_from_db()
        except Exception:
            pass
        if not article.story_id:
            # Last resort: make a story for this one article, so the page always opens here.
            title, publisher = tidy(article.title, article.source.name)
            st = Story.objects.create(title=title[:300], link=article.link, publisher=publisher[:100],
                                      category=article.category, published=article.published)
            article.story = st
            article.save(update_fields=['story'])
    return _story_response(request, article.story_id)


def story_by_id(request, pk):
    get_object_or_404(Story, pk=pk)
    return _story_response(request, pk)


def _story_response(request, story_id):
    story = decorate([story_qs().get(pk=story_id)])[0]
    arts = sorted(story.articles.all(), key=lambda a: a.published)
    # Missing summaries are fetched in the background, so opening a story never waits on
    # publisher websites or the AI. They appear the next time the story is opened.
    now_t = time.time()
    todo = [a.pk for a in arts[:3]
            if not clean_summary(a.summary, a.title) and now_t - _summary_tried.get(a.pk, 0) >= 6 * 3600]
    want_ai = bool(not story.overview and ai.enabled() and now_t - _ai_tried.get(story.pk, 0) > 600)
    ua = request.META.get('HTTP_USER_AGENT', '').lower()
    is_bot = (not ua) or any(x in ua for x in ('bot', 'crawler', 'spider', 'slurp', 'python-requests', 'curl'))
    if want_ai and not is_bot and now_t - _ai_tried.get(story.pk, 0) > 600:
        # Write the summary right now, so the person sees the full text on the first visit.
        _ai_tried[story.pk] = now_t
        try:
            text = ai.make_overview(story.title, ai_material(story, timeout=5), timeout=15,
                                    labels=ai.story_labels(story))
            if text:
                Story.objects.filter(pk=story.pk).update(overview=text)
                story.overview = text
                want_ai = False
        except Exception:
            pass
    if todo and _page_lock.acquire(blocking=False):
        for pk in todo:
            _summary_tried[pk] = now_t
        threading.Thread(target=_prepare_story, args=(story.pk, todo, False), daemon=True).start()
    notes = []
    for a in arts:
        title, pub = tidy(a.title, a.source.name)
        notes.append({'publisher': pub, 'link': a.link, 'title': title,
                      'published': a.published, 'text': clean_summary(a.summary, title)})
    # One line for each real publisher (sections of the same outlet count as one)
    kept = []
    for n in notes:
        if not seen_pub(n['publisher'], [k['publisher'] for k in kept]):
            kept.append(n)
    notes = kept
    # A story with one publisher may have a twin: another story about the same event from another
    # site (the grouping can miss it). Show that site's report under Coverage as well.
    if len(notes) < 2:
        try:
            from .services import find_story, story_index
            index = [x for x in cached('story_index', lambda: story_index({})) if x['id'] != story.pk]
            twin = find_story(story.title, story.published, {f.pk for f in story.firms.all()},
                              story.amount_usd, index)
            if twin:
                have = [n['publisher'] for n in notes]
                for a in Article.objects.filter(story_id=twin['id']).select_related('source').order_by('published'):
                    title, pub = tidy(a.title, a.source.name)
                    if not seen_pub(pub, have):
                        have.append(pub)
                        notes.append({'publisher': pub, 'link': a.link, 'title': title,
                                      'published': a.published, 'text': clean_summary(a.summary, title)})
                notes.sort(key=lambda n: n['published'])
        except Exception:
            pass
    first = notes[0] if notes else {'publisher': story.publisher, 'link': story.link, 'published': story.published}
    texts = [n for n in notes if n['text']]
    # Every publisher, each named once, apart from the first one
    others = {x['publisher']: x for x in notes if not same_pub(x['publisher'], first['publisher'])}
    story.also = list(others.values())
    now = timezone.now()
    latest = [x for x in cached('recent', recent_stories) if x.pk != story.pk][:10]
    return render(request, 'news/story.html', base_ctx(
        request, story=story, first=first, notes=notes, texts=texts[:3],
        latest=latest, heading=story.title))


TOPIC_ORDER = ['Fundraising', 'LPs', 'Deals', 'Regulation', 'Service providers', 'People']
MARKET_ORDER = ['Private equity', 'Private credit', 'Real estate', 'Infrastructure', 'Hedge funds', 'Secondaries', 'Venture capital']


def _ordered(items, wanted):
    """Put the names in 'wanted' first, in that order. The rest follow in their usual order."""
    rank = {n.lower(): i for i, n in enumerate(wanted)}
    return sorted(items, key=lambda x: rank.get(x.name.lower(), len(wanted)))


def base_ctx(request, section='news', **extra):
    ctx = {
        'section': section,
        'categories': cached('categories', lambda: _ordered(Category.objects.annotate(n=Count('story')), TOPIC_ORDER)),
        'markets': cached('markets', lambda: _ordered(Market.objects.annotate(n=Count('story')), MARKET_ORDER)),
        'total': cached('total', Story.objects.count),
        'q': request.GET.get('q', '').strip(),
        'subscribed': request.GET.get('subscribed'),
        'daily_top': cached('daily_top', daily_top),
        'daily_sources': cached('daily_sources', lambda: Source.objects.count()),
        'current': None,
        'current_market': None,
    }
    ctx.update(extra)
    return ctx


def daily_top(limit=3):
    """The three biggest amounts reported in the last 48 hours, for the daily-email card."""
    since = timezone.now() - timedelta(hours=48)
    rows = [s for s in cached('recent', recent_stories)
            if s.amount_usd and s.amount_usd <= MAX_CLOSE_USD and s.published >= since]
    rows.sort(key=lambda s: s.amount_usd, reverse=True)
    out, seen = [], set()
    for s in rows:
        if s.id in seen or any(is_same_event(s, o) for o in out):
            continue
        seen.add(s.id)
        out.append(s)
        if len(out) >= limit:
            break
    return out


def score(story, now):
    """Rank stories: more publishers, bigger money and newer all score higher."""
    age_hours = max((now - story.published).total_seconds() / 3600, 0)
    big = 5 if story.amount_usd and story.amount_usd >= 1e9 else 0
    startup_round = -15 if ROUND_RE.search(story.title) else 0  # keep fund news on top
    return story.article_count * 10 + big + startup_round - age_hours * 4.0


# ---------- news pages ----------

def top_closes(limit=3):
    """The largest final fund closes of the past 30 days, for the home page box."""
    since = timezone.now() - timedelta(days=30)
    qs = story_qs().filter(published__gte=since, category__name__iexact='Fundraising', amount_usd__isnull=False, amount_usd__lte=MAX_CLOSE_USD)
    rows = dedupe_closes([s for s in qs if is_fund_close(s.title) and is_final_close(s.title)])
    rows.sort(key=lambda s: s.amount_usd, reverse=True)
    return [{'name': close_fund_name(s.title) or close_manager(s) or tidy(s.title, '')[0][:40],
             'amount': format_usd(s.amount_usd), 'url': s.url if hasattr(s, 'url') else '/closes/'}
            for s in rows[:limit]]


def is_same_event(a, b):
    """True when two stories report the same event (headlines worded differently)."""
    if a.amount_usd and b.amount_usd and abs(a.amount_usd - b.amount_usd) <= 0.02 * max(a.amount_usd, b.amount_usd):
        fa = {f.id for f in a.firms.all()}
        if fa and fa == {f.id for f in b.firms.all()} and abs((a.published - b.published).days) <= 10:
            return True
    ta, tb = tokens(a.title) - GENERIC, tokens(b.title) - GENERIC
    common = ta & tb
    return len(common) >= 3 and len(common) / len(ta | tb) >= 0.6


def dedupe(stories):
    """Each event once. Of two stories about the same event the one with more publishers is kept."""
    kept = []
    for s in stories:
        for i, k in enumerate(kept):
            # Same headline word for word is always the same news, whatever the publisher
            same = re.sub(r'\W+', ' ', s.title).strip().lower() == re.sub(r'\W+', ' ', k.title).strip().lower()
            if same or is_same_event(s, k):
                newest = max(s.published, k.published)
                if s.article_count > k.article_count:
                    kept[i] = s
                    k = s
                k.published = newest  # the event counts as new as its newest report
                break
        else:
            kept.append(s)
    return kept


def dedupe_closes(rows):
    """Each fund close once: same manager, fund and size is one close, however often it was reported."""
    best = {}
    for s in rows:
        key = ((close_manager(s) or s.publisher).lower(), (close_fund_name(s.title) or '').lower(),
               round(s.amount_usd / 1e6))
        if key not in best or s.article_count > best[key].article_count:
            best[key] = s
    rows = sorted(best.values(), key=lambda x: x.amount_usd)
    # The same manager reporting the same kind of fund within ten days is one close. One report may give
    # the fund (e.g. $8.1bn) and another the whole strategy with leverage ($13.4bn): keep the lower one.
    kept = []
    for s in rows:
        mgr = (close_manager(s) or s.publisher).lower()
        kind = _kind_word(s.title)
        for k in kept:
            if (kind and kind == _kind_word(k.title) and (close_manager(k) or k.publisher).lower() == mgr
                    and abs((s.published - k.published).days) <= 10):
                break
        else:
            kept.append(s)
    return dedupe(kept)


def _kind_word(title):
    """The strategy a close is about (infrastructure debt, secondaries ...), so two different funds of one manager stay apart."""
    t = title.lower()
    for word in ('infra', 'secondar', 'real estate', 'private credit', 'credit', 'venture', 'growth', 'buyout', 'energy', 'lending', 'debt'):
        if word in t:
            return word
    return ''


def recent_stories():
    return dedupe(decorate([s for s in story_qs()[:300] if is_relevant(s)][:200]))


PER_SECTION = 5


def build_sections(recent):
    """Up to five stories under each topic. When the newest stories are not enough, older ones
    of that topic are added, then stories whose headline uses the topic's words."""
    cats = _ordered(Category.objects.all(), TOPIC_ORDER)
    picked = {c.id: [s for s in recent if s.category_id == c.id][:PER_SECTION] for c in cats}
    used = {s.id for stories in picked.values() for s in stories}
    for c in cats:
        stories = picked[c.id]
        if len(stories) < PER_SECTION:
            older = story_qs().filter(category=c).exclude(pk__in=used)[:40]
            extra = decorate([s for s in older if is_relevant(s)][:PER_SECTION - len(stories)])
            stories += extra
            used.update(s.id for s in extra)
        for s in recent:
            if len(stories) >= PER_SECTION:
                break
            if s.id not in used and keyword_match(s.title.lower(), c.keywords):
                stories.append(s)
                used.add(s.id)
    shown = []
    out = []
    for c in cats:  # an event already shown in one section is not repeated in another
        keep = []
        for s in picked[c.id]:
            if not any(is_same_event(s, k) for k in shown):
                keep.append(s)
                shown.append(s)
        if keep:
            out.append({'name': c.name, 'stories': keep})
    return out


TOP_WINDOWS = (1, 2, 3, 6, 12, 24, 48)  # hours, tried from the newest window outwards


def top_pool(recent, now):
    """The stories the top spots are chosen from: the newest window that holds enough stories.
    The top therefore changes as newer stories arrive, instead of one big story staying on top
    for two days."""
    for hours in TOP_WINDOWS:
        pool = [s for s in recent if now - s.published <= timedelta(hours=hours)]
        if len(pool) >= 6:
            return pool
    return recent


TOP_MIX = (('Fundraising', 3), ('LPs', 1), ('Deals', 1))  # the five Top headlines: 3 + 1 + 1


def top_headlines(pool, recent, now, lead):
    """Top headlines: three Fundraising stories, one LPs story and one Deals story. Each is the
    best of its topic in the newest window, then from older stories if that is not enough.
    Any spot still empty is filled by the best remaining story."""
    def key(s):
        return score(s, now) + (0 if s.blurb_basic else 8)

    taken = {lead.id} if lead else set()
    chosen = []
    # Stories that state an amount ($4.0B, $162M...) come first; the rest only fill what is left.
    two_days = [s for s in recent if now - s.published <= timedelta(hours=48)]
    with_amount = [s for s in pool if s.amount_usd]
    with_amount_48 = [s for s in two_days if s.amount_usd]
    for name, n in TOP_MIX:
        got = 0
        for source in (with_amount, with_amount_48, pool, recent):
            for s in sorted(source, key=key, reverse=True):
                if got >= n:
                    break
                if s.id not in taken and s.category_id and s.category and s.category.name == name:
                    chosen.append(s)
                    taken.add(s.id)
                    got += 1
    total = sum(n for _, n in TOP_MIX)
    for s in sorted(with_amount + with_amount_48 + pool, key=key, reverse=True):
        if len(chosen) >= total:
            break
        if s.id not in taken:
            chosen.append(s)
            taken.add(s.id)
    return sorted(chosen, key=lambda s: (0 if s.amount_usd else 1, -key(s)))


FUND_TOPICS = ('Fundraising', 'LPs', 'Deals')


def story_rank(s):
    """More publishers and bigger money rank higher: 10 points per publisher, plus 30 / 20 / 10 / 5 points
    for an amount of $10B+, $1B+, $100M+ or any amount."""
    amount = s.amount_usd or 0
    size = 30 if amount >= 10e9 else 20 if amount >= 1e9 else 10 if amount >= 1e8 else 5 if amount > 0 else 0
    return s.article_count * 10 + size


TOP_QUOTA = (('Fundraising', 2), ('LPs', 1), ('Deals', 1), ('Regulation', 1))  # the five Top headlines


def choose_top(recent, now):
    """Top story and the five Top headlines.
    Top headlines: 2 Fundraising, 1 LPs, 1 Deals, 1 Regulation, each with a money amount ($5M, $1.2B ...),
    from today and yesterday only (the site's dates), ranked by number of publishers and amount.
    Top story: the best story of today (most publishers, biggest amount); of yesterday only when today
    has none."""
    if not recent:
        return None, []
    today = timezone.localdate(now)
    fresh_days = {today, today - timedelta(days=1)}

    def day_of(s):
        return timezone.localtime(s.published).date()

    fresh = [s for s in recent if day_of(s) in fresh_days]
    names = [n for n, _ in TOP_QUOTA]
    topic = lambda s: s.category.name if s.category_id and s.category else None
    rank = lambda s: (day_of(s) == today, story_rank(s), s.published)

    # The top story: a Fundraising, LPs or Deals story of today with an amount; then today's best of anything
    todays = [s for s in fresh if day_of(s) == today and not (topic(s) in ('Regulation', 'Service providers'))]
    lead_pool = ([s for s in todays if s.amount_usd and topic(s) in FUND_TOPICS] or [s for s in todays if s.amount_usd]
                 or todays or [s for s in fresh if s.amount_usd and topic(s) in FUND_TOPICS] or fresh or recent)
    lead = max(lead_pool, key=lambda s: (story_rank(s), s.published))
    taken = {lead.id}

    cands = [s for s in fresh if topic(s) in names and s.amount_usd and s.id not in taken]
    cands.sort(key=rank, reverse=True)
    chosen = []
    for name, n in TOP_QUOTA:
        for x in [c for c in cands if topic(c) == name and c.id not in taken][:n]:
            chosen.append(x)
            taken.add(x.id)
    # A quota that cannot be filled, and quiet days: the box is never left short. Next best, in order:
    # today's/yesterday's stories with an amount, then three days with an amount, then Fundraising, LPs
    # or Deals stories without one.
    three_days = [s for s in recent if now - s.published <= timedelta(hours=72)]
    pools = [
        [s for s in fresh if s.amount_usd and topic(s) != 'Service providers'],
        [s for s in three_days if s.amount_usd and topic(s) != 'Service providers'],
        [s for s in fresh if topic(s) in FUND_TOPICS],
        [s for s in three_days if topic(s) in FUND_TOPICS],
        three_days,
    ]
    for pool in pools:
        for x in sorted(pool, key=rank, reverse=True):
            if len(chosen) >= 5:
                break
            if x.id not in taken:
                chosen.append(x)
                taken.add(x.id)
    chosen.sort(key=rank, reverse=True)
    return lead, chosen[:5]


def latest_feed(recent):
    """The Latest list: real news, newest first. A story needs an amount ($10M, $1.5B ...), two or more
    publishers, or an action word (raises, closes, buys ...). Section pages and cut-off headlines are left out.
    If fewer than 20 qualify, the rest of the news fills the list."""
    ordered = sorted(recent, key=lambda s: s.published, reverse=True)
    good = [s for s in ordered if looks_like_news(s.title, s.amount_usd, s.article_count)]
    if len(good) < 20:
        rest = [s for s in ordered if s not in good
                and not SECTION_PAGE_RE.search(s.title) and not CUT_HEADLINE_RE.search(s.title)]
        good = sorted(good + rest[:20 - len(good)], key=lambda s: s.published, reverse=True)
    return good[:30]


def home(request):
    q = request.GET.get('q', '').strip()
    if q:
        q = q[:80]
        items = cached('search:' + hashlib.md5(q.lower().encode()).hexdigest(), lambda: decorate(list(story_qs().filter(title__icontains=q)[:60])))
        return render(request, 'news/home.html', base_ctx(
            request, mode='list', items=items,
            heading=f"{len(items)} result{'s' if len(items) != 1 else ''} for “{q}”"))

    now = timezone.now()
    recent = cached('recent', recent_stories)
    lead, top = choose_top(recent, now)
    if lead:
        lead.title_html = lead_title_html(lead)
    ranked = ([lead] if lead else []) + top
    shown = {s.id for s in ranked}
    feed = latest_feed(recent)

    sections = cached('sections', lambda: build_sections(recent))

    _fill_visible(ranked + [x for sec in sections for x in sec['stories']] + feed)
    quiet_date = None
    if lead and timezone.localtime(lead.published).date() < timezone.localdate(now):
        quiet_date = timezone.localtime(lead.published).date()
    return render(request, 'news/home.html', base_ctx(
        request, mode='home', lead=lead, top=top, items=feed, sections=sections, quiet_date=quiet_date,
        closes_box=cached('closes_box', top_closes)))


def visible_stories(recent, now):
    """Every story the home page shows (top story, Top headlines, topic lists, latest feed), in order."""
    lead, top = choose_top(recent, now)
    first = ([lead] if lead else []) + top
    shown = {s.id for s in first}
    feed = latest_feed(recent)
    sections = build_sections(recent)
    out, seen = [], set()
    for st in first + [x for sec in sections for x in sec['stories']] + feed:
        if st.id not in seen:
            seen.add(st.id)
            out.append(st)
    return out


def category_page(request, category):
    cat = get_object_or_404(Category, name__iexact=category)
    items = cached(f'category:{cat.pk}', lambda: decorate(
        [s for s in story_qs().filter(category=cat)[:200] if is_relevant(s)][:80]))
    return render(request, 'news/home.html', base_ctx(
        request, mode='list', items=items, heading=cat.name, current=cat.name,
        sub=f"Latest {cat.name.lower()} stories from every source we follow."))


def market_page(request, slug):
    market = get_object_or_404(Market, slug=slug)
    items = cached(f'market:{market.pk}', lambda: decorate(
        [s for s in story_qs().filter(market=market)[:200] if is_relevant(s)][:80]))
    return render(request, 'news/home.html', base_ctx(
        request, mode='list', items=items, heading=market.name, current_market=market.slug,
        sub=f"Private markets news for {market.name.lower()}."))


# ---------- firms ----------

def firm_list(request):
    firms = Firm.objects.annotate(n=Count('story'))
    groups = {}
    for f in firms:
        groups.setdefault(f.name[0].upper(), []).append(f)
    letters = sorted(groups.items())
    return render(request, 'news/firms.html', base_ctx(
        request, section='firms', letters=letters, heading='Firms A to Z',
        sub='Every firm we track, with the number of stories that mention it.'))


def firm_page(request, slug):
    firm = get_object_or_404(Firm, slug=slug)
    items = cached(f'firm:{firm.pk}', lambda: decorate(list(story_qs().filter(firms=firm)[:80])))
    return render(request, 'news/home.html', base_ctx(
        request, section='firms', mode='list', items=items, heading=firm.name,
        sub=f"{len(items)} stor{'y' if len(items) == 1 else 'ies'} mentioning {firm.name}."))


# ---------- events ----------

def events(request):
    today = timezone.localdate()
    past = request.GET.get('past') == '1'
    qs = Event.objects.filter(start_date__lt=today).order_by('-start_date') if past \
        else Event.objects.filter(start_date__gte=today)
    return render(request, 'news/events.html', base_ctx(
        request, section='events', events=qs, past=past,
        heading='Events', sub='Conferences, roundtables and webinars across private markets.'))


# ---------- largest closes ----------

def closes_chart():
    """Capital closed by market for 7, 30 and 90 days, with the biggest closes in each bar."""
    now = timezone.now()
    qs = story_qs().filter(published__gte=now - timedelta(days=90), category__name__iexact='Fundraising',
                           amount_usd__isnull=False, amount_usd__lte=MAX_CLOSE_USD)
    rows = dedupe_closes([s for s in qs if is_fund_close(s.title) and is_final_close(s.title)])
    decorate(rows)
    out = {}
    for days in (7, 30, 90):
        cut = now - timedelta(days=days)
        groups = {}
        for s in rows:
            if s.published >= cut:
                groups.setdefault(s.market.name if s.market_id else 'Other', []).append(s)
        bars = []
        for name, items in groups.items():
            items.sort(key=lambda x: x.amount_usd, reverse=True)
            bars.append({
                'market': name, 'total': sum(x.amount_usd for x in items), 'count': len(items),
                'closes': [{'name': close_fund_name(x.title) or 'Fund not named',
                            'manager': close_manager(x) or x.publisher, 'amount': format_usd(x.amount_usd),
                            'date': x.published.strftime('%b %-d'), 'url': x.url} for x in items[:6]],
            })
        bars.sort(key=lambda b: b['total'], reverse=True)
        top = bars[0]['total'] if bars else 1
        bars.sort(key=lambda b: MARKET_ORDER.index(b['market']) if b['market'] in MARKET_ORDER else len(MARKET_ORDER))  # same order as the Market list; "Other" last
        for b in bars:
            b['pct'] = max(round(b['total'] / top * 100), 2)
            b['total_text'] = format_usd(b['total'])
        out[str(days)] = {'bars': bars, 'total_text': format_usd(sum(b['total'] for b in bars)) or '$0',
                          'count': sum(b['count'] for b in bars)}
    return out


def closes(request):
    now = timezone.now()
    days = request.GET.get('days', '30')
    if days == 'ytd':
        since, period = now.replace(month=1, day=1, hour=0, minute=0, second=0, microsecond=0), 'ytd'
    else:
        try:
            n = int(days)
        except ValueError:
            n = 30
        n = n if n in (7, 30, 90) else 30
        since, period = now - timedelta(days=n), str(n)
    stage = 'all' if request.GET.get('stage') == 'all' else 'final'
    market_slug = request.GET.get('market', '')

    all_markets = cached('closes_markets', lambda: list(_ordered(Market.objects.all(), MARKET_ORDER)))
    if market_slug not in {m.slug for m in all_markets}:
        market_slug = ''

    def build_table():
        qs = story_qs().filter(published__gte=since, category__name__iexact='Fundraising',
                               amount_usd__isnull=False, amount_usd__lte=MAX_CLOSE_USD)
        if market_slug:
            qs = qs.filter(market__slug=market_slug)
        rows = [s for s in qs if is_fund_close(s.title)]
        if stage == 'final':
            rows = [s for s in rows if is_final_close(s.title)]
        rows = dedupe_closes(rows)
        decorate(rows)
        rows.sort(key=lambda s: s.amount_usd, reverse=True)
        table = []
        for s in rows[:50]:
            table.append({
                's': s, 'manager': close_manager(s) or s.publisher, 'fund': close_fund_name(s.title) or 'Not named',
                'sources': s.article_count,
            })
        return {'table': table, 'count': len(rows), 'total': sum(s.amount_usd for s in rows)}

    # Read from the database once per half hour for each filter (this page used to read a whole
    # year of stories on every visit, which used most of the database transfer).
    built = cached(f'closes:{period}:{stage}:{market_slug}', build_table)
    table, total = built['table'], built['total']

    def link(**kw):
        q = {'days': period, 'stage': stage, 'market': market_slug}
        q.update(kw)
        return '/closes/?' + '&'.join(f"{k}={v}" for k, v in q.items() if v)

    periods = [('7', 'Past 7 days'), ('30', 'Past 30 days'), ('90', 'Past 90 days'), ('ytd', 'Year to date')]
    return render(request, 'news/closes.html', base_ctx(
        request, section='closes', table=table, count=built['count'], total_text=format_usd(total) or '$0',
        period_links=[{'label': l, 'url': link(days=v), 'on': v == period} for v, l in periods],
        market_links=[{'label': 'All', 'url': link(market=''), 'on': not market_slug}] +
                     [{'label': m.name, 'url': link(market=m.slug), 'on': m.slug == market_slug} for m in all_markets],
        stage_links=[{'label': 'Final closes', 'url': link(stage='final'), 'on': stage == 'final'},
                     {'label': 'All closes', 'url': link(stage='all'), 'on': stage == 'all'}],
        period_label=dict(periods)[period].lower(),
        chart_data=cached('closes_chart', closes_chart),
        heading='Largest fund closes'))


# ---------- newsletter, about, feed ----------

@require_POST
def subscribe(request):
    email = request.POST.get('email', '').strip().lower()
    try:
        validate_email(email)
    except ValidationError:
        return redirect(_back(request) + '?subscribed=invalid')
    Subscriber.objects.get_or_create(email=email)
    return redirect(_back(request) + '?subscribed=ok')


def _back(request):
    """Where to return after subscribing: the home page or the story the person was reading."""
    nxt = request.POST.get('next', '')
    if nxt.startswith('/story/') and '//' not in nxt and '?' not in nxt:
        return nxt
    return '/'


def daily(request):
    return render(request, 'news/daily.html', base_ctx(request, no_popup=True))


def about(request):
    return render(request, 'news/about.html', base_ctx(
        request, section='about', heading='About Private Markets Monitor',
        source_count=Source.objects.count(), story_count=Story.objects.count(),
        firm_count=Firm.objects.count()))


def privacy(request):
    return render(request, 'news/privacy.html', base_ctx(
        request, heading='Privacy policy', contact_email=getattr(settings, 'CONTACT_EMAIL', '')))


def terms(request):
    return render(request, 'news/terms.html', base_ctx(
        request, heading='Terms of use', contact_email=getattr(settings, 'CONTACT_EMAIL', '')))


def robots(request):
    site = request.build_absolute_uri('/').rstrip('/')
    text = ("User-agent: ExaBot\nDisallow: /\n\n"
            "User-agent: AhrefsBot\nDisallow: /\n\n"
            "User-agent: SemrushBot\nDisallow: /\n\n"
            "User-agent: MJ12bot\nDisallow: /\n\n"
            "User-agent: *\n"
            "Disallow: /admin/\n"
            "Disallow: /refresh/\n"
            "Disallow: /send-digest/\n"
            "Disallow: /unsubscribe/\n"
            "Disallow: /subscribe/\n"
            "Disallow: /test-\n"
            f"Sitemap: {site}/sitemap.xml\n")
    return HttpResponse(text, content_type='text/plain')


def sitemap(request):
    """List of pages for search engines. Built at most once an hour."""
    site = request.build_absolute_uri('/').rstrip('/')

    def build():
        paths = ['/', '/closes/', '/events/', '/firms/', '/about/', '/privacy/', '/terms/']
        paths += [f'/category/{c}/' for c in Category.objects.values_list('name', flat=True)]
        paths += [f'/markets/{m}/' for m in Market.objects.values_list('slug', flat=True)]
        since = timezone.now() - timedelta(days=14)
        stories = (Article.objects.filter(story__isnull=False, published__gte=since)
                   .values('story_id').annotate(first=Min('id')).order_by('-first')[:1000])
        paths += [f'/story/{x["first"]}/' for x in stories]
        return paths

    paths = cached('sitemap', build)
    body = ['<?xml version="1.0" encoding="UTF-8"?>',
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    body += [f'<url><loc>{escape(site + p)}</loc></url>' for p in paths]
    body.append('</urlset>')
    return HttpResponse('\n'.join(body), content_type='application/xml')


class LatestStories(Feed):
    title = "Private Markets Monitor"
    link = "/"
    description = "Latest private markets and fund stories."

    def items(self):
        return Story.objects.order_by('-published')[:40]

    def item_title(self, item):
        return item.title

    def item_link(self, item):
        return item.link

    def item_description(self, item):
        return f"{item.publisher}"

    def item_pubdate(self, item):
        return item.published


# ---------- hourly refresh (called by a scheduled job) ----------

_refresh_lock = threading.Lock()
_last_refresh = 0.0
_last_summaries = 0.0
MIN_GAP = 25 * 60  # seconds between real fetches; the ping itself keeps the site awake


def _run_refresh():
    try:
        call_command('prune_old')
        call_command('fetch_news')
        call_command('organize')
        call_command('fill_summaries', limit=100)
        call_command('ai_overviews', limit=70)
    finally:
        _refresh_lock.release()


def _run_summaries_only():
    try:
        call_command('ai_overviews', limit=40)
    finally:
        _refresh_lock.release()


def refresh(request, token):
    """Starts a news fetch in the background. Needs the secret token."""
    if not settings.REFRESH_TOKEN or token != settings.REFRESH_TOKEN:
        return HttpResponseForbidden('Wrong token')
    global _last_refresh
    if time.time() - _last_refresh < MIN_GAP:
        # No new fetch yet, but keep writing the summaries that are still missing (at most every 20 minutes).
        global _last_summaries
        if time.time() - _last_summaries >= 20 * 60 and _refresh_lock.acquire(blocking=False):
            _last_summaries = time.time()
            threading.Thread(target=_run_summaries_only, daemon=True).start()
        return HttpResponse('Fetched recently; writing summaries', status=200)
    if not _refresh_lock.acquire(blocking=False):
        return HttpResponse('A refresh is already running', status=202)
    _last_refresh = time.time()
    threading.Thread(target=_run_refresh, daemon=True).start()
    return HttpResponse('Refresh started', status=202)


# ---------- daily newsletter (called by a scheduled job) ----------

_digest_lock = threading.Lock()
_last_digest = 0.0
DIGEST_GAP = 20 * 3600  # never send the digest twice within 20 hours


def _run_digest(site):
    try:
        call_command('send_digest', site=site)
    finally:
        _digest_lock.release()


def send_digest_hook(request, token):
    """Starts sending the daily email in the background. Needs the secret token."""
    global _last_digest
    if not settings.REFRESH_TOKEN or token != settings.REFRESH_TOKEN:
        return HttpResponseForbidden('Wrong token')
    if time.time() - _last_digest < DIGEST_GAP:
        return HttpResponse('Already sent recently, nothing to do', status=200)
    if not _digest_lock.acquire(blocking=False):
        return HttpResponse('A send is already running', status=202)
    _last_digest = time.time()
    site = request.build_absolute_uri('/').rstrip('/')
    threading.Thread(target=_run_digest, args=(site,), daemon=True).start()
    return HttpResponse('Digest started', status=202)


def unsubscribe(request, token):
    """Removes a subscriber. The link in each email carries a signed address."""
    try:
        email = signing.loads(token, salt='unsubscribe')
    except signing.BadSignature:
        return HttpResponse('This unsubscribe link is not valid.', status=400)
    Subscriber.objects.filter(email=email).delete()
    return HttpResponse(
        '<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
        '<title>Unsubscribed</title>'
        '<body style="font-family:Georgia,serif;background:#FBF4E4;color:#3B2C1E;max-width:30rem;margin:4rem auto;padding:0 1rem">'
        '<h1>You are unsubscribed</h1><p>We will not send you any more emails.</p>'
        '<p><a href="/" style="color:#8F4F12">Back to Private Markets Monitor</a></p></body>')


# ---------- email test page (editors only) ----------

@staff_member_required
def test_email(request):
    """Sends one test email and shows the result or the exact error. Editors only."""
    to = request.GET.get('to', '').strip()
    backend = settings.MAILERS['default']['BACKEND'].rsplit('.', 1)[-1]
    api_key = settings.BREVO_API_KEY
    info = [
        f"Sending method: {backend}",
        f"Brevo API key set: {bool(api_key)}, length {len(api_key)}, starts with xkeysib-: {api_key.startswith('xkeysib-')}",
        f"From: {settings.DEFAULT_FROM_EMAIL}",
    ]
    if not to:
        info.append("")
        info.append("Add ?to=your@email.com to the address to send a test email.")
        return HttpResponse("\n".join(info), content_type='text/plain')
    try:
        send_mail('Private Markets Monitor test email', 'If you can read this, sending works.', None, [to])
        info.append(f"\nRESULT: sent to {to}. Check the inbox and the spam folder.")
    except Exception as exc:
        info.append(f"\nRESULT: FAILED\n{type(exc).__name__}: {exc}")
    return HttpResponse("\n".join(info), content_type='text/plain')


@staff_member_required
def test_summaries(request):
    """Staff-only page: shows what happens when we fetch summaries from publishers."""
    from concurrent.futures import ThreadPoolExecutor
    arts = [a for a in Article.objects.select_related('source').order_by('-published')[:200]
            if not clean_summary(a.summary, a.title)][:10]
    with ThreadPoolExecutor(max_workers=5) as pool:
        notes = list(pool.map(lambda a: probe(a.link), arts))
    total = Article.objects.count()
    have = sum(1 for a in Article.objects.order_by('-published')[:200] if clean_summary(a.summary, a.title))
    lines = [f"Of the newest 200 articles, {have} have a summary. Articles in total: {total}.", ""]
    for a, n in zip(arts, notes):
        lines.append(f"{a.source.name} | {a.link[:70]}\n    -> {n}")
    return HttpResponse("\n".join(lines), content_type='text/plain; charset=utf-8')


@staff_member_required
def test_ai(request):
    """Staff-only page: checks that the AI key works and shows a sample overview."""
    from django.http import HttpResponse
    if not ai.enabled():
        return HttpResponse("GROQ_API_KEY is not set in Render > Environment.", content_type='text/plain')
    out = []
    for name, excerpts in (
            ("headline only", []),
            ("with article text", ["Example Partners has closed its latest buyout fund at its $2bn hard cap, "
                                   "after commitments from pension funds and endowments across North America "
                                   "and Europe. The fund will invest in mid-sized industrial and software firms."])):
        try:
            text = ai.make_overview("Example Partners closes fund at $2bn hard cap", excerpts,
                                    labels="publisher: Example News; topic: Fundraising; amount mentioned: $2,000 million")
            out.append(f"[{name}]\n{text or '(no text) reason: ' + ai.last_reason}")
        except ai.RateLimited:
            out.append(f"[{name}]\nRATE LIMITED: Groq's free limit is used up for now ({ai.last_reason}).")
        except Exception as e:
            out.append(f"[{name}]\nAI call failed: {e}")
    return HttpResponse("AI test\n\n" + "\n\n".join(out), content_type='text/plain')


@staff_member_required
def test_feeds(request):
    """Staff-only page: which news feeds load, and how many items each gives."""
    import feedparser
    from concurrent.futures import ThreadPoolExecutor
    from .services import FEED_AGENT

    def check(src):
        try:
            f = feedparser.parse(src.feed_url, agent=FEED_AGENT)
            status = getattr(f, 'status', None)
            n = len(f.entries)
            return f"{'OK     ' if n else 'BROKEN '} {src.name}: {n} items (HTTP {status or 'none'})"
        except Exception as exc:
            return f"BROKEN  {src.name}: {type(exc).__name__}"

    sources = list(Source.objects.order_by('name'))
    with ThreadPoolExecutor(max_workers=6) as pool:
        lines = list(pool.map(check, sources))
    ok = sum(1 for l in lines if l.startswith('OK'))
    head = f"{ok} of {len(lines)} feeds work. Broken ones can be removed in /admin under Sources.\n"
    return HttpResponse(head + "\n".join(sorted(lines)), content_type='text/plain; charset=utf-8')


def ai_page(request):
    return render(request, 'news/ai.html', base_ctx(request, section='ai', heading='For AI assistants: MCP and search API'))
