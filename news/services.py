"""Sorting logic: tidy headlines, pick topic and market, spot firms,
read fund sizes and group reports of the same event into one Story."""
import re
from datetime import timedelta

from django.utils import timezone

from .models import Category, Firm, Market, Story

# Some sites refuse requests that don't look like a browser or feed reader.
FEED_AGENT = 'Mozilla/5.0 (compatible; FundNews/1.0; +http://127.0.0.1:8000)'

# Approximate exchange rates used only to rank fund sizes. Edit as needed.
FX = {'$': 1.0, 'us$': 1.0, '€': 1.08, '£': 1.27}
UNIT = {'trillion': 1e12, 'tn': 1e12, 'billion': 1e9, 'bn': 1e9, 'b': 1e9,
        'million': 1e6, 'mn': 1e6, 'm': 1e6}

AMOUNT_RE = re.compile(
    r'(US\$|\$|€|£)\s?(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)\s?'
    r'(trillion|billion|million|tn|bn|mn|b|m)\b', re.I)

# Indian rupees: "Rs 192 Cr", "Rs. 500 crore", "₹1,200 crore", "INR 50 lakh".
INR_PER_USD = 88.0  # approximate; edit as needed
INR_RE = re.compile(
    r'(?:Rs\.?|₹|INR)\s?(\d{1,3}(?:,\d{2,3})+(?:\.\d+)?|\d+(?:\.\d+)?)\s?'
    r'(crores?|cr|lakhs?|lacs?|million|mn|billion|bn)\b', re.I)
INR_UNIT = {'crore': 1e7, 'crores': 1e7, 'cr': 1e7, 'lakh': 1e5, 'lakhs': 1e5, 'lac': 1e5, 'lacs': 1e5,
            'million': 1e6, 'mn': 1e6, 'billion': 1e9, 'bn': 1e9}

# "first close of a $500m fund": the amount raised is the smaller figure, not the target.
PARTIAL_RE = re.compile(r'\b(first|interim|initial)\s+close\b', re.I)

# Words that suggest a fund really closed or raised money (not just "targets").
CLOSE_RE = re.compile(
    r'\b(clos(?:e|es|ed|ing)|raise[sd]?|secures?|secured|hard cap|lands)\b', re.I)

# Startup funding rounds (a company raising money), not funds closing.
ROUND_RE = re.compile(
    r'\b(seed|pre-seed|series\s+[a-h]|funding round|in funding|equity funding|bridge round|angel round)\b',
    re.I)

# Words too common in fund news to prove two headlines are the same event.
GENERIC = set('raise raises raised raising funding fund funds round amt close closes closed '
              'launch launches launched announce announces announced invest investment investments '
              'capital partner partners group management private equity venture ventures credit '
              'debt real estate infrastructure global first final debut new series seed '
              'million billion billions firm firms deal deals buyout stake stakes acquire acquires '
              'acquisition appoint appoints appointed hire hires names named joins join '
              'target targets targeting secures secure lands says report reports'.split())

# Things that are not news stories: SEC filing notices ("Form 4 ..."), login and
# subscribe pages, and website front pages that Google News sometimes returns.
NOISE_RE = re.compile(
    r':\s*(performance|fund performance|profile|overview)\s*$|'
    r'\bbest (places?|firms?|companies|employers?) to work\b|\bgreat place to work\b|'
    r'\bawards?\s+(20\d\d|winners?|shortlist|finalists?|ceremony)\b|\b(wins?|won|named|receives?|honou?red with)\b.{0,60}\bawards?\b|'
    r'\b(sponsored content|sponsored post|advertorial|paid content|partner content)\b|'
    r'\b(fires?|fired|dismisses|sacks?)\b.{0,60}\bseasons?\b|'
    r'\b(head coach|coach|quarterback|nfl|nba|nhl|mlb|ncaa|premier league|touchdown|playoffs?|athletic director)\b|'
    r'\b(price target|stock market|s&p 500|dow jones|52-week|short interest|dividends?|earnings (call|report|beat|miss|preview)|'
    r'analyst (upgrades?|downgrades?)|(upgrades?|downgrades?)\b.{0,30}\b(buy|sell|hold|outperform|underperform|neutral)|'
    r'shares (rise|fall|jump|surge|slump|tumble|climb|drop|gain|slide|plunge)|stocks? to (buy|watch|sell)|'
    r'(top|best) stocks?|penny stocks?|stock (picks?|alert))\b|'
    r'\bstocks?\s+(soars?|jumps?|surges?|rallies|rallys|falls?|drops?|slides?|plunges?|climbs?)\b|'
    r'^\s*articles about\b|'
    r'\bstock\s+(price|prices|quotes?|charts?|data|forecast|analysis|history)\b|\bshare\s+prices?\b|\(\s*[A-Z]{1,5}\s*\)\s*(stock|shares?)\b|\bstock\s+price\b.{0,12}\b(news|history|quote)|\(\d{6}\.(ss|sz|hk)\)|\bmanagement to join\b|'
    r'\bHDB\b.*\bfor\s+(sale|rent|room)|\bm_\d{5,}|^\s*capital structure\b|\bfor\s+(rent|sale)\s*$|'
    r'^\s*(form\s+([0-9]|s-|n-)|sign[ -]?in\b|log[ -]?in\b|subscribe\b)'
    r'|stories about startups|^\s*yourstory\s*\|'
    r'|\b(daily|weekly|morning|evening)\s+(roundup|round-up|digest|briefing|wrap)\b|\bnews and updates\b'
    r'|\b(startup\s+)?ecosystem\s+profile\b|\bprofile\s+20\d\d\b'
    r'|\b(company|startup|investor)\s+profile\b|\bfunding\s*(&|and)\s*investors\b'
    r'|\bportfolio,\s*(funding\s+)?rounds\b|\brounds\s*(&|and)\s*team\b|\b(investor|fund|company)\s+portfolio\b.{0,40}\bteam\b'
    r'|^\s*investment funds,\s*credit funds\b|^\s*note\s*:|\btotals? may not (sum|add)\b|\bco-investors\s*$|^[^|]*\|[^|]*\|'
    r'|\b(fund|market|investor|vendor)\s+landscape\s*$|\bmarket\s+map\b|^[^:]{0,50}\b(round-?up|outlook|trends?)\s*:'
    r'|\b(startups?|companies|firms|founders|investors)\s+to\s+(watch|know)\b|^\s*\d+\s+.{0,50}\bto\s+(watch|know)\b'
    r'|^\s*latest\s+.{3,60}\bnews\s*\||(\|[^|]*){3,}'
    r'|^\s*(all\s+)?(the\s+)?latest\s+.{2,60}\bnews\b(\s+and\s+(analysis|updates|insights))?'
    r'|\b(news|updates)\s+and\s+analysis\s+(from|on|about)\b|^\s*all\s+(the\s+)?news\b', re.I)


GNEWS_EDITION = '&hl=en-US&gl=US&ceid=US:en'  # always ask Google for the US English edition


def gnews_url(query):
    """A Google News search feed address (query is plain text, e.g. 'site:pehub.com when:7d')."""
    from urllib.parse import quote_plus
    return 'https://news.google.com/rss/search?q=' + quote_plus(query, safe=':()') + GNEWS_EDITION


def upgrade_google_urls():
    """Older Google News feeds did not say which edition to use. Fix their addresses."""
    from .models import Source
    for src in Source.objects.filter(feed_url__startswith='https://news.google.com/rss/search'):
        if 'ceid=' in src.feed_url:
            continue
        new = src.feed_url + GNEWS_EDITION
        if Source.objects.filter(feed_url=new).exists():
            src.delete()
        else:
            src.feed_url = new
            src.save(update_fields=['feed_url'])


# Publishers that focus on India. The site is global, so their stories are left out.
INDIA_PUBLISHERS = {p.lower() for p in [
    'Entrackr', 'Inc42', 'YourStory', 'YourStory.com', 'VCCircle', 'Indian Startup News', 'Indian Startup Times',
    'Moneycontrol', 'Business Standard', 'The Economic Times', 'Economic Times', 'ET Now', 'ETCFO.com',
    'Mint', 'Livemint', 'NiftyTrader', 'The Hindu BusinessLine', 'Business Line', 'The Hindu', 'Business Today',
    'Financial Express', 'The Financial Express', 'The Times of India', 'Times of India', 'Hindustan Times',
    'NDTV Profit', 'NDTV', 'CNBC TV18', 'CNBCTV18', 'Zee Business', 'India Today', 'Deccan Herald',
    'Tribune India', 'Outlook Business', 'Fortune India', 'Telangana Today', 'The New Indian Express',
    'Storyboard18', 'MediaNama', 'Startup Talky', 'StartupTalky', 'The Print', 'ThePrint', 'Firstpost',
    'News18', 'Devdiscourse', 'The Week', 'Medial Intelligence', 'IndianWeb2', 'Lokmat Times', 'Newsd',
    'Money Crashers', 'JD Supra', 'Lexology', 'Mondaq', 'National Law Review', 'The National Law Review', 'Business Insider India', 'Techcircle', 'TechCircle', 'ET Retail', 'ETBrandEquity', 'The Tribune',
]}


from .more_sources import UNBLOCK as _UNBLOCK
INDIA_PUBLISHERS -= {p.lower() for p in _UNBLOCK}
from .more_sources import STOCK_PUBLISHERS as _STOCK
INDIA_PUBLISHERS |= {p.lower() for p in _STOCK}  # stock news sites are blocked the same way


def is_blocked_publisher(title, source_name):
    return tidy(title, source_name)[1].strip().lower() in INDIA_PUBLISHERS


# Indian news: the site does not carry it. Matches India, its big cities, regulators, rupee amounts
# and the best-known Indian companies.
INDIA_RE = re.compile(
    r'\bindia(n|ns)?\b|\b(mumbai|new delhi|delhi|bengaluru|bangalore|hyderabad|chennai|gurugram|gurgaon|noida|pune|'
    r'kolkata|ahmedabad|gift city)\b|\b(sebi|rbi|sensex|nifty|nse|bse|irdai|nclt|meity)\b|\bcrores?\b|\blakhs?\b|'
    r'₹|\bINR\b|\bRs\.?\s?\d|\b(adani|reliance industries|tata|infosys|hdfc|icici|kotak|mahindra|bajaj|zomato|'
    r'flipkart|paytm|byju\'?s|swiggy|ola electric|wipro|vedanta|jio)\b', re.I)


TICKER_RE = re.compile(r'\(\s*[A-Za-z]{2,6}\s*:\s*[A-Za-z0-9.\-]{1,10}\s*\)')


# Not private markets: hacks and breaches, company buybacks, Chinese "*ST" restructurings,
# and bare firm-name pages ("CF Private Equity", "Goldman Sachs Asset Management") that only list data.
OFFTOPIC_NEWS_RE = re.compile(
    r'\b(hack(ed|ers?)?|cyber\w*|data breach|ransomware|buybacks?|share repurchase|restructuring investment|bankruptcy|'
    r'^[\w\s.&\']{3,40}\breview\s*[\u2013\u2014-]|\bpros and cons\b|\bis it (worth|legit)\b|\bfees?\s*&\s*(slow|minimum)|'
    r'christmas|holidays?|year in review|guide to|how to|what is|explained|key takeaways|things to know|lessons|'
    r'(all|every) the (new )?\w+.{0,40}(launched|raised) in 20\d\d|predictions? for 20\d\d|'
    r'layoffs?|lawsuit|crypto\w*|bitcoin|exchange hack)\b|^\s*\*?ST\s|\bcorporate funds\b', re.I)
LIST_TITLE_RE = re.compile(r'^[^,.:;]{3,40},[^,.:;]{3,40},[^,.:;]{3,40}$')  # "Private Equity, Estate Planning, Family Businesses"
FIRM_PAGE_RE = re.compile(
    r"^\s*[\w&.,'’-]+(?:\s+[\w&.,'’-]+){0,3}\s+(asset management|private equity|capital|partners|ventures|investments?|"
    r"group|advisors|advisers|management|fund|holdings|equity)\s*$", re.I)
# A bare "funds" is a weak sign. Without a tracked firm it needs a fund action next to it.
FUND_ACTION_RE = re.compile(
    r'\b(new|first|debut|latest|next|flagship|closes?|closed|raises?|raised|launch\w*|targets?|commits?|committed|backs?|'
    r'final|hard cap|oversubscribed)\b.{0,60}\bfunds?\b|\bfunds?\b.{0,25}\b(close|closes|closed|final|target|hard cap)\b', re.I)
STRONG_PRIVATE_RE = re.compile(
    r'\b(private[- ]equity|private[- ]credit|private[- ]debt|private markets?|private capital|buyouts?|take-?privates?|lbos?|'
    r'venture capital|growth (?:equity|capital)|secondar(?:y|ies)|continuation (?:fund|vehicle)s?|gp-led|gp stakes?|co-?invest\w*|'
    r'limited partners?|general partners?|fund-?raising|fundrais\w*|fund-of-funds|dry powder|carried interest|'
    r'hedge funds?|direct lending|pension funds?|sovereign wealth|family offices?|pe firms?|pe-backed|sponsor-backed)\b', re.I)


def is_noise(title):
    head = tidy(title, '')[0]
    if OFFTOPIC_NEWS_RE.search(head) or FIRM_PAGE_RE.match(head) or LIST_TITLE_RE.match(head):
        return True
    if INDIA_RE.search(head):
        return True
    if TICKER_RE.search(head) and not FUNDWORD_RE.search(head):
        return True  # a listed company's stock news, e.g. "Stantec (TSX:STN) completes acquisition"
    if re.match(r'^\s*sources?\s*:', head, re.I):
        return True  # a list of data sources, not a story
    return bool(NOISE_RE.search(head)) or len(head.split()) < 3


# Words that show a story is about funds or investing. Stories with none of these,
# no topic, no market and no tracked firm are kept out of the home page.
FUND_RE = re.compile(
    r'\b(funds?|fundrais\w*|capital|invest\w*|equity|buyouts?|stakes?|ventures?|vc|vcs|lps?|gps?|'
    r'asset managers?|asset management|private credit|secondar\w+|limited partners?|sovereign|pension|'
    r'endowment|portfolio|commitments?|co-invest\w*|carried interest|aum|raises?|raised)\b', re.I)


# A company announcing its own spending, such as "Amazon to invest $7 bn in energy".
CORP_RE = re.compile(
    r'\b(to invest|will invest|plans to invest|invests?)\s+(rs\.?|inr|usd|[$€£₹])?\s*[\d.,]+\s*'
    r'(bn|billion|mn|million|crore|cr|lakh|m|b)?\s+(in|into)\b', re.I)
FUNDISH_RE = re.compile(
    r'\b(funds?|private equity|venture|buyouts?|lps?|start-?ups?|portfolio|asset manage\w+)\b', re.I)


# Early-stage startup funding rounds ("X raises $3M in Seed funding"). These are about the
# startup, not about funds or investors, so they stay off the home page.
STARTUP_ROUND_RE = re.compile(
    r'\b(pre-?seed|seed\s+(round|funding|investment)|angel\s+round|series\s+[a-d]\b)', re.I)
# Small company raises with no series name: "X raises $5M to ...", "X raises $18M in Funding",
# "Y to lead $1 billion round for new startup".
SMALL_RAISE_RE = re.compile(
    r'\braises?\s+(?:about\s+|over\s+)?[$€£]\s?[\d.,]+\s?(?:m|mn|million)\b'
    r'|\bin\s+(?:seed\s+)?(?:funding|financing)\b|\bround\s+(?:for|of)\b', re.I)
# Words that show the raise is a fund or investor raising money for investing.
FUNDWORD_RE = re.compile(
    r'\b(funds?|fundrais\w*|vehicles?|strategy|lps?|limited partners?|commitments?|hard cap|'
    r'pension|endowment|buyouts?|private equity|private credit|asset manag\w+|secondar\w+)\b', re.I)


# Company news that only looks like fundraising: central banks "raising" rates, a startup's
# valuation round, a company's own tender offer or IPO.
OFFTOPIC_RE = re.compile(
    r'\b(repo rate|interest rates?|rate (hike|cut)|policy rate|inflation|central bank|'
    r'tender offer|valuation of|at a? ?\$?[\d.,]+\s?(b|bn|billion)\s+valuation|valuation|'
    r'ipo|share sale|stock split|earnings|quarterly results)\b', re.I)


# Words that show a story is about private markets: private equity, private credit, venture capital,
# buyouts, infrastructure and real estate funds, secondaries, and the funds and investors behind them.
PRIVATE_RE = re.compile(
    r'\b(private[- ]equity|private[- ]credit|private[- ]debt|private markets?|private capital|buyouts?|'
    r'take-?privates?|go(?:es|ing)? private|lbos?|leveraged buyouts?|venture(?: capital| fund| firm| investor| arm)?|'
    r'vcs?|vc-backed|growth (?:equity|capital)|secondar(?:y|ies)|continuation (?:fund|vehicle)s?|gp-led|gp stakes?|'
    r'co-?invest\w*|limited partners?|general partners?|lps?|gps?|funds?|fund-?raising|fundrais\w*|'
    r'fund-of-funds|dry powder|carried interest|asset managers?|asset management|alternative (?:asset|investment)s?|'
    r'hedge funds?|direct lending|clos|sovereign wealth|pension funds?|endowments?|family offices?|'
    r'pe firms?|pe-backed|sponsor-backed|portfolio compan\w+|infrastructure (?:investors?|investments?|assets?)|'
    r'real estate (?:investors?|investments?|assets?))\b', re.I)


# A headline that reports something happening: a verb like raises, closes, buys, names ...
NEWS_ACTION_RE = re.compile(
    r'\b(rais(?:es|ed|ing)|clos(?:es|ed|ing)|launch(?:es|ed|ing)|acquir(?:es|ed|ing)|acquisition|buy(?:s|ing)?|bought|'
    r'tak(?:es|ing)|took|hir(?:es|ed|ing)|nam(?:es|ed|ing)|appoint(?:s|ed|ing)|commit(?:s|ted|ting)?|back(?:s|ed|ing)|'
    r'sell(?:s|ing)?|sold|agree(?:s|d)?|complet(?:es|ed|ing)|secur(?:es|ed|ing)|target(?:s|ed|ing)|exit(?:s|ed|ing)|'
    r'invest(?:s|ed|ing)|anchor(?:s|ed|ing)|sign(?:s|ed|ing)|land(?:s|ed)|fil(?:es|ed|ing)|beat(?:s|ing)?|hit(?:s|ting)?|'
    r'exceed(?:s|ed|ing)|top(?:s|ped)|join(?:s|ed|ing)|promot(?:es|ed)|tap(?:s|ped)|form(?:s|ed|ing)|unveil(?:s|ed|ing)|'
    r'nears?|weigh(?:s|ing)|seek(?:s|ing)|sought|plans|eyes?|wins?|won|lift(?:s|ed)|cuts?|leads?|led|bids?|offers?|'
    r'merg(?:es|ed|ing|er)|divest(?:s|ed)?|sues?|settle[sd]?|list(?:s|ed)|stake|deal|take-?private|to buy|to acquire|'
    r'steps? down|resigns?|departs?|leaves|moves?|expands?|opens?|adds?|pledges?|allocat(?:es|ed)|boosts?|upsiz(?:es|ed)|'
    r'announces?|announced|reports?|reported|says|said|sets?|gets?|reach(?:es|ed)|holds?|get|gain(?:s|ed)|grows?|jumps?|'
    r'rises?|falls?|drops?|slumps?|ease[sd]?|slows?|surges?|ramps?|doubles?|unveils?|debuts?|enters?|returns?|'
    r'oversubscribed|hard cap|final close|first close)\b', re.I)


def looks_like_news(story):
    """A headline that reports an event, not a topic or commentary: it states an amount, names a
    tracked firm, or uses an action word. Used for the Latest list."""
    return bool(story.amount_usd or story.firms.all() or NEWS_ACTION_RE.search(story.title))


def is_relevant(story):
    """True if the story is about funds or investing (used to filter the home page)."""
    if len(story.title.strip(' -–—|').split()) < 3:
        return False  # a headline with no real words (for example just "- Fund Fire")
    if is_noise(story.title) or is_blocked_publisher(story.title, story.publisher or ''):
        return False  # hidden at once, even before the clean-up run deletes it
    if not story.firms.all():
        if OFFTOPIC_RE.search(story.title) and not FUNDWORD_RE.search(story.title):
            return False
        cat = story.category.name if story.category_id else ''
        if cat == 'Fundraising' and not FUNDWORD_RE.search(story.title):
            return False
        if STARTUP_ROUND_RE.search(story.title):
            return False
        if SMALL_RAISE_RE.search(story.title) and not FUNDWORD_RE.search(story.title):
            return False
    if CORP_RE.search(story.title) and not FUNDISH_RE.search(story.title):
        return False
    # Private markets only: the story must name a tracked firm or use private-markets words.
    if story.firms.all():
        return True
    return bool(PRIVATE_RE.search(story.title))


# Loans, bonds and similar deals are not funds closing
NOT_FUND_RE = re.compile(r'\b(credit facility|facility|loan|financing|refinanc\w*|bonds?|notes offering|ipo|clos?|collateri[sz]ed loan obligations?)\b', re.I)


def is_fund_close(title):
    return bool(CLOSE_RE.search(title)) and not ROUND_RE.search(title) \
        and not NOT_FUND_RE.search(title)


STOP = set('the and for with from into over after says say new its this that '
           'has have will are was were been than also more most'.split())


def tidy(title, source_name):
    """Google News titles end with ' - Publisher'. Split that off."""
    m = re.match(r'^\s*[-\u2013\u2014]\s*(.{1,40})$', title)
    if m:
        return '', m.group(1)  # nothing but the publisher name: there is no headline at all
    if ' - ' in title:
        head, tail = title.rsplit(' - ', 1)
        if 0 < len(tail) <= 40:
            return head, tail
    return title, source_name


def parse_amount(title):
    """Money amount in the headline, in US dollars (approx), or None.

    With several amounts the largest is used, except for a first or interim
    close, where the smallest is the amount actually raised."""
    values = []
    for cur, num, unit in AMOUNT_RE.findall(title):
        values.append(float(num.replace(',', '')) * UNIT[unit.lower()] * FX[cur.lower()])
    for num, unit in INR_RE.findall(title):
        rupees = float(num.replace(',', '')) * INR_UNIT[unit.lower()]
        values.append(rupees / INR_PER_USD)
    if not values:
        return None
    return min(values) if (len(values) > 1 and PARTIAL_RE.search(title)) else max(values)


def format_usd(value):
    if not value:
        return ''
    if value >= 1e9:
        return f"${value / 1e9:.1f}B"
    if value >= 1e6:
        return f"${value / 1e6:.0f}M"
    return f"${value / 1e3:.0f}K"


def keyword_match(text, keywords):
    for word in keywords.split(','):
        word = word.strip().lower()
        if word and re.search(r'\b' + re.escape(word) + r'\b', text):
            return True
    return False


def tokens(title):
    text = INR_RE.sub(' amt ', AMOUNT_RE.sub(' amt ', title))
    text = text.lower()
    out = set()
    for w in re.findall(r'[a-z0-9]+', text):
        if len(w) > 2 and w not in STOP:
            if w.endswith('s') and len(w) > 4:
                w = w[:-1]
            out.add(w)
    return out


def load_context():
    firms = []
    for f in Firm.objects.all():
        names = [f.name] + [a for a in f.aliases.split(',')]
        pats = [re.compile(r'\b' + re.escape(n.strip()) + r'\b', re.I) for n in names if n.strip()]
        firms.append((f, pats))
    return {
        'categories': list(Category.objects.all()),
        'markets': list(Market.objects.all()),
        'firms': firms,
    }


RUPEE_RE = re.compile(r'₹|\brs\.?\s?\d|\bcrore|\blakh|\binr\b', re.I)
WEAK = set('startup startups indian india company companies global venture capital '
           'investment investments investor investors billion million acquires acquire '
           'acquisition firm firms group partners partner management private equity '
           'announces announced closes final first second third new latest climate fintech '
           'healthtech edtech saas software tech technology ai energy health real estate '
           'infrastructure credit debt growth seed series round'.split())


def story_index(ctx):
    """Recent stories, read from the database once per run (not once per article) and kept in memory."""
    if 'stories' not in ctx:
        since = timezone.now() - timedelta(days=10)
        firm_map = {}
        for sid, fid in Story.firms.through.objects.filter(story__published__gte=since).values_list('story_id', 'firm_id'):
            firm_map.setdefault(sid, set()).add(fid)
        ctx['stories'] = [
            {'id': sid, 'tok': tokens(title) - GENERIC, 'title': title, 'amount': amount, 'count': count,
             'published': published, 'firms': firm_map.get(sid, set())}
            for sid, title, amount, count, published in Story.objects.filter(published__gte=since).values_list(
                'id', 'title', 'amount_usd', 'article_count', 'published')]
    return ctx['stories']


def find_story(title, published, firm_ids, amount, index):
    """Find an existing story (an entry of story_index) about the same event, or None.

    Generic words ("raises", "funding", "fund") are ignored when comparing, and
    two headlines need at least two distinctive words in common (a firm or
    company name, a place, a product), so unrelated deals do not merge."""
    tok = tokens(title) - GENERIC
    if not tok:
        return None
    window = timedelta(days=3)
    best, best_sim = None, 0
    for s in index:
        if not (published - window <= s['published'] <= published + window):
            continue
        other = s['tok']
        if not other:
            continue
        common = tok & other
        strong = common - WEAK
        sim = len(common) / len(tok | other)
        shared_firm = bool(s['firms'] & firm_ids)
        tol = 0.06 if (RUPEE_RE.search(title) or RUPEE_RE.search(s['title'])) else 0.02
        same_size = bool(amount and s['amount'] and
                         abs(amount - s['amount']) / max(amount, s['amount']) < tol)
        if s['count'] >= 8:
            continue  # stop runaway clusters
        match = (
            (len(strong) >= 2 and sim >= 0.4)
            or (shared_firm and len(strong) >= 2 and sim >= 0.25)
            or (shared_firm and same_size)
            or (same_size and any(len(w) >= 5 and not w.isdigit() and w not in WEAK for w in common))
        )
        if match and sim > best_sim:
            best, best_sim = s, sim
    return best


FUNDRAISE_RE = re.compile(r'\bfund-?rais(?:e|es|ed|ing)\b', re.I)


def process_article(article, ctx=None):
    """Give an article its topic, market, firms and a Story. Safe to re-run."""
    if article.story_id:
        return article.story
    ctx = ctx or load_context()
    title, publisher = tidy(article.title, article.source.name)
    text = title.lower()  # headline only, without the ' - Publisher' ending

    category = article.category
    if FUNDRAISE_RE.search(text):
        category = next((c for c in ctx['categories'] if c.name == 'Fundraising'), category)
    if category is None:
        category = next((c for c in ctx['categories'] if keyword_match(text, c.keywords)), None)
    market = next((m for m in ctx['markets'] if keyword_match(text, m.keywords)), None)
    if market is None and is_fund_close(title):
        market = infer_market(title, ctx['markets'])
    firms = [f for f, pats in ctx['firms'] if any(p.search(title) for p in pats)]
    amount = parse_amount(title)
    firm_ids = {f.id for f in firms}

    index = story_index(ctx)
    entry = find_story(title, article.published, firm_ids, amount, index)
    if entry:
        story = Story.objects.get(pk=entry['id'])
        story.article_count += 1
        if article.published > story.published:
            story.published = article.published
        if story.category is None and category:
            story.category = category
        if story.market is None and market:
            story.market = market
        if amount and (story.amount_usd is None or amount < story.amount_usd):
            story.amount_usd = amount  # when reports differ, use the lower figure
        story.save()
        story.firms.add(*firms)
        entry['count'] = story.article_count
        entry['published'] = story.published
        entry['amount'] = story.amount_usd
        entry['firms'] |= firm_ids
    else:
        story = Story.objects.create(
            title=title[:300], link=article.link, publisher=publisher[:100],
            category=category, market=market, amount_usd=amount,
            published=article.published)
        story.firms.set(firms)
        index.append({'id': story.pk, 'tok': tokens(story.title) - GENERIC, 'title': story.title, 'amount': amount,
                      'count': 1, 'published': story.published, 'firms': set(firm_ids)})

    article.story = story
    article.category = category
    article.save(update_fields=['story', 'category'])
    return story


# ---------- Fund closes table: manager and fund name read from a headline ----------

FIRST_CLOSE_RE = re.compile(
    r'\b(first|interim|initial|second|third|partial)\s+close\b|\bhalfway\b|\btargets?\b|\blaunch(?:es|ed)?\b|\bseeks?\b|\beyes?\b',
    re.I)
FINAL_CLOSE_RE = re.compile(r'\b(final close|clos(?:e|es|ed|ing)|hard[- ]cap|wraps?|completes?)\b', re.I)
# "Raises / secures" also counts, but only when the headline names a fund. Otherwise a company
# raising money (not a fund closing) would be counted.
RAISE_RE = re.compile(r'\b(raises?|raised|secures?|secured|lands)\b', re.I)
FUND_WORD_RE = re.compile(r'\b(funds?|fonds|fund [ivx]+)\b', re.I)
# A manager's running total for a whole strategy or platform is not one fund closing
TOTAL_RE = re.compile(r'\b(platform|crosses|capital raised|in total|cumulative|since inception)\b', re.I)
# Plans are not closes: "to raise $1bn", "will launch"
FUTURE_RE = re.compile(r'\b(?:to|will|plans? to|set to|aims? to|looking to|expected to|in talks to|hopes? to)\s+(?:raise|close|secure|hit|reach|launch|start|build|back|open|seek)\b', re.I)
MAX_CLOSE_USD = 5e10  # no single fund closes above $50bn, so larger amounts are misread


def is_final_close(title):
    """A fund that has really closed (not a first/interim close, a target or a launch)."""
    if FIRST_CLOSE_RE.search(title) or TOTAL_RE.search(title) or FUTURE_RE.search(title):
        return False
    return bool(FINAL_CLOSE_RE.search(title) or (RAISE_RE.search(title) and FUND_WORD_RE.search(title)))

_VERBS = ('closes close closed closing raises raise raised secures secured hits lands completes announces launches '
          'reaches holds wraps tops exceeds surpasses sets nears collects gathers garners gets nets bags '
          'at with for to and its a an the new record largest biggest above after as of on in by from into over '
          'boosts lifts grows increases expands swells adds upsizes hauls brings sees seals scores nabs picks ups caps smashes million billion bn mn approximately about around over').split()
_VERB_SET = set(_VERBS)
_MANAGER_RE = re.compile(
    r"^\s*(?:exclusive|update|breaking)[:\s-]*|\s+(?:" + '|'.join(
        ['closes?', 'closed', 'raises?', 'raised', 'secures?', 'secured', 'hits', 'lands', 'completes', 'announces',
         'launches', 'reaches', 'holds', 'wraps', 'tops', 'exceeds', 'surpasses', 'sets', 'nears', 'collects',
         'gathers', 'garners', 'seals', 'scores', 'nabs', 'sees', 'smashes', 'wins']) + r")\b.*$", re.I)
_FUND_RE = re.compile(
    r"(?:\b[A-Za-z][\w&'’\-]*\s+){0,4}\b(?:fund|strategy|vehicle|partners|program|programme)\b"
    r"(?:\s+(?:[IVXL]{1,5}\b|\d{1,2}[A-Za-z]?\b|LP\b|L\.P\.))?", re.I)


# When a headline has none of a market's keywords, read the market from the kind of fund or the firm.
_PE_FIRMS = ('tjc|triton|permira|cinven|apax|advent|eqt|cvc|warburg pincus|thoma bravo|vista equity|clayton dubilier|'
             'hellman|silver lake|bain capital|tpg|reverence|hg |investcorp|charlesbank|audax|bc partners|ik partners|'
             'montagu|nordic capital|bridgepoint|partners group')
MARKET_HINTS = [
    ('Secondaries', r'secondar|continuation'),
    ('Infrastructure', r'infra|renewable|energy transition|data cent|digital assets? fund'),
    ('Real estate', r'real estate|property|hospitality|logistics|residential|reit|housing'),
    ('Private credit', r'credit|debt|lending|mezzanine|loan'),
    ('Venture capital', r'venture|\bvc\b|early[- ]stage|seed|bullhound|ai[- ]driven|tech(?:nology)? fund'),
    ('Private equity', r'buyout|mid[- ]cap|mid[- ]market|small[- ]cap|flagship|private equity|\bpe\b|growth equity|control|' + _PE_FIRMS),
]


def infer_market(title, markets):
    """The Market object that fits a headline by fund type or firm, or None. `markets` is a list of Market objects."""
    t = title.lower()
    by_name = {m.name: m for m in markets}
    for name, pattern in MARKET_HINTS:
        if name in by_name and re.search(pattern, t):
            return by_name[name]
    return None


def close_manager(story):
    """Name of the manager behind a close: a tracked firm if one is tagged, otherwise the start of the headline."""
    title = story.title
    best = None
    for f in story.firms.all():
        names = [f.name] + [x.strip() for x in f.aliases.split(',') if x.strip()]
        for n in names:
            m = re.search(r'(?<![\w])' + re.escape(n) + r'(?![\w])', title, re.I)
            if m and (best is None or m.start() < best[0]):
                best = (m.start(), f.name)
    if best:
        return best[1]
    head = _MANAGER_RE.sub('', title, count=0).strip(' :-\u2013\u2014"\'')
    if 0 < len(head.split()) <= 8 and not re.search(r'[\d$€£]', head):
        return head
    return ''


def close_fund_name(title):
    """Fund name read from a headline ('Fund XV', 'debut buyout fund'). '' when none is found."""
    m = _FUND_RE.search(title)
    # Prefer a phrase ending in fund, strategy or vehicle over one that only ends in "Partners"
    for m2 in _FUND_RE.finditer(title):
        if re.search(r'(?:fund|strategy|vehicle|program|programme)\b', m2.group(0), re.I):
            m = m2
            break
    if not m:
        return ''
    words = m.group(0).split()
    cut = 0
    for i, w in enumerate(words):
        if w.lower().strip(",.;:") in _VERB_SET:
            cut = i + 1
    words = words[cut:]
    text = ' '.join(words).strip()
    if text.lower() in ('fund', 'partners', 'strategy', 'vehicle', ''):
        return text.capitalize() if text and text.lower() != 'partners' else ''
    return text
