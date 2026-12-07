from django.core.management.base import BaseCommand
from news.models import Source
from news.more_sources import GENERAL, INDIA_SITES, STOCK_SITES, JDSUPRA, MANAGERS, MANAGERS_BROAD, NICHE
from news.services import gnews_url, upgrade_google_urls

# Direct feeds. Some come from the client's source tracker (listed or confirmed there),
# the others from the rss.feedspot.com directory. Not all are tested: the staff page
# /test-feeds/ (or "python manage.py check_feeds") shows which ones work.
DIRECT = [
    ('AltAssets', 'https://www.altassets.net/feed'),
    ('Private Equity Wire', 'https://www.privateequitywire.co.uk/dailynews.xml'),
    ('Private Equity Wire (feed)', 'https://privateequitywire.co.uk/feed/'),
    ('Unquote', 'https://www.unquote.com/feeds/rss'),
    ('DailyAlts', 'https://dailyalts.com/feed/'),
    ('Financial Times Private Equity', 'https://www.ft.com/indepth/investmentbanking/privateequity?format=rss'),
    ('TechCrunch Private Equity', 'https://techcrunch.com/tag/private-equity/feed/'),
    ('Growth Business VC Funding', 'https://growthbusiness.co.uk/funding/venture-capital-funding/feed/'),
]

# Sites with no feed address we could confirm. Google News lists their recent
# headlines instead (last 7 days only). All are global or Western/Asian trade titles.
# (name, domain) or (name, domain, days). Quiet sites use a longer window so the list is not empty.
SITE_SEARCH = [
    ('PE Hub', 'pehub.com'),
    ('Buyouts', 'buyoutsinsider.com'),
    ('Institutional Investor', 'institutionalinvestor.com'),
    ('Infrastructure Investor', 'infrastructureinvestor.com'),
    ('Private Debt Investor', 'privatedebtinvestor.com'),
    ('Real Deals', 'realdeals.eu.com'),
    ('Alternative Credit Investor', 'alternativecreditinvestor.com'),
    ('Venture Capital Journal', 'venturecapitaljournal.com', 30),
    ('VC News Daily', 'vcnewsdaily.com'),
    ('Crunchbase News', 'news.crunchbase.com'),
    ('Financial News London', 'fnlondon.com'),
    ('The Deal', 'thedeal.com'),
    ('DealStreetAsia', 'dealstreetasia.com'),
    ('Sifted', 'sifted.eu'),
    ('Tech.eu', 'tech.eu'),
    ('EU-Startups', 'eu-startups.com'),
    ('Hedgeweek', 'hedgeweek.com'),
    ('FundFire', 'fundfire.com'),
    ('With Intelligence', 'withintelligence.com'),
    ('ImpactAlpha', 'impactalpha.com'),
    ('Pensions & Investments', 'pionline.com'),
    ('PE Professional', 'peprofessional.com'),
    ('FinSMEs', 'finsmes.com'),
    ('Private Equity International', 'privateequityinternational.com', 30),
    ('Private Equity News', 'penews.com', 30),
    ('PitchBook News', 'pitchbook.com', 30),
    ('Private Equity Info', 'privateequityinfo.com', 30),
]

# Big general outlets: only their private markets stories (keywords keep the noise out).
KEYWORDS = ('("private equity" OR "private credit" OR buyout OR "fund close" OR "final close" OR '
            '"infrastructure fund" OR "venture capital" OR "VC fund")')
BIG_OUTLETS = [
    ('Reuters', 'reuters.com'),
    ('Bloomberg', 'bloomberg.com'),
    ('Wall Street Journal', 'wsj.com'),
    ('Financial Times', 'ft.com'),
    ('CNBC', 'cnbc.com'),
    ('Axios', 'axios.com'),
    ('Forbes', 'forbes.com'),
    ('Business Insider', 'businessinsider.com'),
    ('The Economist', 'economist.com'),
    ('NYT DealBook', 'nytimes.com'),
    ('VentureBeat', 'venturebeat.com'),
    ('GeekWire', 'geekwire.com'),
    ('SiliconANGLE', 'siliconangle.com'),
    ('The Information', 'theinformation.com'),
]

# StrictlyVC is a newsletter, so it also gets the longer window.
BIG_OUTLETS_30D = {'strictlyvc.com'}

# Google News returned nothing at all for these sites (tested on the live site), so they are dropped.
EMPTY = ['AVCJ', 'FINalternatives', 'Mergermarket', 'Private Equity Insights', 'Private Equity Real Estate', 'StrictlyVC']

# India-focused sources the site no longer uses (it is a global site).
REMOVE = ['Inc42', 'Entrackr', 'YourStory', 'VCCircle', 'Moneycontrol', 'Cafemutual', 'Indian Startup',
          'EquityBulls', 'Kalkine', 'KNN India', 'Business Standard', 'The Economic Times', 'The Financial Express',
          'Fortune India', 'CNBC TV18', 'Livemint', 'Mint', 'The Hindu', 'NDTV', 'Times of India', 'Hindustan Times']
# Any feed address that mentions one of these is removed too.
INDIA_ADDRESS_WORDS = sorted(INDIA_SITES) + sorted(STOCK_SITES) + ['tradingview', 'seekingalpha', 'fool.com',
                                                                   'zacks.com', 'marketbeat'] + ['livemint', 'thehindu', 'ndtv', 'inc42', 'entrackr', 'yourstory',
                                              'timesofindia', 'hindustantimes', 'indiatimes', 'economictimes']

# Feeds that tested as empty or blocked on the live site. Removed by exact address.
OLD_ADDRESSES = [
    'https://www.privateequityinternational.com/feed/', 'https://www.penews.com/rss/?x=1',
    'https://pitchbook.com/news.rss',
] + [gnews_url(f'site:{d} when:7d') for d in (
    'avcj.com', 'finalternatives.com', 'perenews.com', 'venturecapitaljournal.com', 'mergermarket.com',
    'privateequityinfo.com', 'pe-insights.com', 'buyouts.com')] + [
    gnews_url(f'site:strictlyvc.com {KEYWORDS} when:7d')]


def batches(items, size):
    for i in range(0, len(items), size):
        yield items[i:i + size]


class Command(BaseCommand):
    help = "Add specialist publication feeds and remove India-only ones (safe to run again)"

    def handle(self, *args, **kwargs):
        upgrade_google_urls()
        for name in REMOVE:
            Source.objects.filter(name__istartswith=name).delete()
        for word in INDIA_ADDRESS_WORDS:
            Source.objects.filter(feed_url__icontains=word).delete()
        Source.objects.filter(feed_url__in=OLD_ADDRESSES).delete()
        for name in EMPTY:
            Source.objects.filter(name__startswith=name + ' (via Google News)').delete()
        added = 0
        for name, url in DIRECT:
            _, new = Source.objects.get_or_create(feed_url=url, defaults={'name': name})
            added += new
        for name, domain, *rest in SITE_SEARCH:
            days = rest[0] if rest else 7
            url = gnews_url(f'site:{domain} when:{days}d')
            _, new = Source.objects.get_or_create(feed_url=url, defaults={'name': f'{name} (via Google News)'})
            added += new
        for name, domain in BIG_OUTLETS:
            days = 30 if domain in BIG_OUTLETS_30D else 7
            url = gnews_url(f'site:{domain} {KEYWORDS} when:{days}d')
            _, new = Source.objects.get_or_create(feed_url=url, defaults={'name': f'{name} (via Google News)'})
            added += new
        added += self.add_more_sources()
        self.stdout.write(f"Added {added} feeds. Now run: python manage.py check_feeds")

    def add_more_sources(self):
        """Extra publishers: several sites per Google News search, so there are few requests."""
        Source.objects.filter(name__startswith='More sources').delete()
        added = 0
        groups = [('finance', NICHE, '', 5, '1d'), ('general', GENERAL, ' ' + KEYWORDS, 6, '1d'),
                  ('managers', MANAGERS, '', 5, '7d'), ('managers (broad sites)', MANAGERS_BROAD, ' ' + KEYWORDS, 6, '7d')]
        for label, items, extra, size, window in groups:
            chunks = list(batches(items, size))
            for i, chunk in enumerate(chunks, 1):
                sites = ' OR '.join(f'site:{d}' for _, d in chunk)
                url = gnews_url(f'({sites}){extra} when:{window}')
                _, new = Source.objects.get_or_create(
                    feed_url=url, defaults={'name': f'More sources, {label} {i} of {len(chunks)} (via Google News)'})
                added += new
        url = gnews_url(f'site:{JDSUPRA} {KEYWORDS} when:7d')
        _, new = Source.objects.get_or_create(
            feed_url=url, defaults={'name': 'More sources, law firm alerts via JD Supra (via Google News)'})
        return added + new
