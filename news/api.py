"""Free, read-only search API and MCP server for Private Markets Monitor."""
import hashlib
import json
from datetime import timedelta

from django.core.cache import cache
from django.db.models import Q
from django.http import HttpResponse, JsonResponse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods

from .models import Story
from .services import format_usd, is_fund_close, is_final_close

SITE = 'https://privatemarketsmonitor.com'
CREDIT = 'Source: Private Markets Monitor, privatemarketsmonitor.com'


def _cors(resp):
    resp['Access-Control-Allow-Origin'] = '*'
    resp['Access-Control-Allow-Headers'] = 'content-type, mcp-session-id, accept'
    resp['Access-Control-Allow-Methods'] = 'GET, POST, OPTIONS'
    return resp


def _qs():
    return Story.objects.select_related('category', 'market').prefetch_related('firms', 'articles__source')


def _row(s, full=False):
    d = {
        'id': s.pk, 'headline': s.title, 'published': s.published.isoformat(),
        'section': s.category.name if s.category_id else None,
        'asset_class': s.market.name if s.market_id else None,
        'firms': [f.name for f in s.firms.all()][:6],
        'amount_usd': s.amount_usd, 'amount': format_usd(s.amount_usd) if s.amount_usd else None,
        'first_reported_by': s.publisher, 'summary': s.overview or None,
        'page': f'{SITE}/s/{s.pk}/', 'original_report': s.link,
    }
    if full:
        d['coverage'] = [{'publisher': a.source.name, 'headline': a.title, 'link': a.link}
                         for a in s.articles.all()][:12]
    return d


def _memo(fn):
    """Keep each answer for 15 minutes, so repeated or automated calls do not read the database every time."""
    def wrapper(*args, **kw):
        raw = json.dumps([args, kw], sort_keys=True, default=str)
        key = 'api:%s:%s' % (fn.__name__, hashlib.md5(raw.encode()).hexdigest())
        value = cache.get(key)
        if value is None:
            value = fn(*args, **kw)
            cache.set(key, value, 900)
        return value
    wrapper.__name__ = fn.__name__
    return wrapper


@_memo
def search_stories(q='', section='', asset_class='', days=30, limit=20):
    days = max(1, min(int(days or 30), 14))
    limit = max(1, min(int(limit or 20), 50))
    qs = _qs().filter(published__gte=timezone.now() - timedelta(days=days))
    for w in (q or '').split()[:6]:
        qs = qs.filter(Q(title__icontains=w) | Q(firms__name__icontains=w))
    if section:
        qs = qs.filter(category__name__iexact=section)
    if asset_class:
        qs = qs.filter(market__name__iexact=asset_class)
    return [_row(s) for s in qs.distinct().order_by('-published')[:limit * 2]
            if len(s.title.strip(' -–—|').split()) >= 3][:limit]


@_memo
def fund_closes(asset_class='', days=30, min_usd_million=0, final_only=False, limit=20):
    days = max(1, min(int(days or 30), 14))
    limit = max(1, min(int(limit or 20), 50))
    qs = _qs().filter(published__gte=timezone.now() - timedelta(days=days), category__name__iexact='Fundraising')
    if asset_class:
        qs = qs.filter(market__name__iexact=asset_class)
    if min_usd_million:
        qs = qs.filter(amount_usd__gte=float(min_usd_million) * 1e6)
    rows = [s for s in qs.order_by('-published')[:400] if is_fund_close(s.title)]
    if final_only:
        rows = [s for s in rows if is_final_close(s.title)]
    return [_row(s) for s in rows[:limit]]


def get_story(id):
    s = _qs().filter(pk=int(id)).first()
    return _row(s, full=True) if s else {'error': 'No story with that id (stories are kept for 14 days).'}


@_memo
def this_week():
    since = timezone.now() - timedelta(days=7)
    qs = _qs().filter(published__gte=since)
    return {'stories_in_7_days': qs.count(),
            'fund_closes': len(fund_closes(days=7, limit=50)),
            'latest': [_row(s) for s in qs.order_by('-published')[:15]]}


# ---- plain JSON search ----
def search_news_json(request):
    g = request.GET
    try:
        data = search_stories(g.get('q', ''), g.get('section', ''), g.get('asset_class', ''),
                              g.get('days', 14), g.get('limit', 20))
    except ValueError:
        data = []
    resp = JsonResponse({'source': CREDIT, 'count': len(data), 'results': data},
                        json_dumps_params={'ensure_ascii': False})
    return _cors(resp)


# ---- MCP over Streamable HTTP (JSON-RPC) ----
TOOLS = {
    'search_stories': (
        'Search private-markets news from the last 14 days by words (firm, fund, topic). Optional section '
        '(Fundraising, LPs, Deals, Regulation, Service providers, People) and asset_class.',
        {'q': 'string', 'section': 'string', 'asset_class': 'string', 'days': 'integer', 'limit': 'integer'},
        lambda a: search_stories(a.get('q', ''), a.get('section', ''), a.get('asset_class', ''),
                                 a.get('days', 14), a.get('limit', 20))),
    'fund_closes': (
        'Fund closes (first, interim, final) reported in the news in the last 14 days, newest first.',
        {'asset_class': 'string', 'days': 'integer', 'min_usd_million': 'number', 'final_only': 'boolean',
         'limit': 'integer'},
        lambda a: fund_closes(a.get('asset_class', ''), a.get('days', 14), a.get('min_usd_million', 0),
                              a.get('final_only', False), a.get('limit', 20))),
    'get_story': (
        'One story by id: headline, summary, firms, size, the original report and other outlets covering it.',
        {'id': 'integer'}, lambda a: get_story(a['id'])),
    'this_week': ('What was added in the last 7 days: counts and the newest stories.', {}, lambda a: this_week()),
}


def _tool_list():
    out = []
    for name, (desc, props, _f) in TOOLS.items():
        out.append({'name': name, 'description': desc, 'inputSchema': {
            'type': 'object', 'properties': {k: {'type': v} for k, v in props.items()},
            'required': ['id'] if name == 'get_story' else []}})
    return out


def _handle(msg):
    method, mid, params = msg.get('method'), msg.get('id'), msg.get('params') or {}
    if mid is None:
        return None  # notification
    def ok(result):
        return {'jsonrpc': '2.0', 'id': mid, 'result': result}
    def err(code, text):
        return {'jsonrpc': '2.0', 'id': mid, 'error': {'code': code, 'message': text}}
    if method == 'initialize':
        return ok({'protocolVersion': params.get('protocolVersion') or '2025-03-26',
                   'capabilities': {'tools': {}},
                   'serverInfo': {'name': 'privatemarketsmonitor', 'version': '1.0'},
                   'instructions': 'Read-only private-markets news. Cite the page link of each story.'})
    if method == 'ping':
        return ok({})
    if method == 'tools/list':
        return ok({'tools': _tool_list()})
    if method == 'tools/call':
        name = params.get('name')
        if name not in TOOLS:
            return err(-32602, 'Unknown tool')
        try:
            data = TOOLS[name][2](params.get('arguments') or {})
            text = CREDIT + '\n' + json.dumps(data, ensure_ascii=False, indent=1)
            return ok({'content': [{'type': 'text', 'text': text}]})
        except Exception:
            return ok({'content': [{'type': 'text', 'text': 'Could not run that search.'}], 'isError': True})
    return err(-32601, 'Method not found')


@csrf_exempt
@require_http_methods(['GET', 'POST', 'OPTIONS'])
def mcp(request):
    if request.method == 'OPTIONS':
        return _cors(HttpResponse(status=204))
    if request.method == 'GET':
        return _cors(HttpResponse(status=405))
    try:
        body = json.loads(request.body.decode() or 'null')
    except ValueError:
        return _cors(JsonResponse({'jsonrpc': '2.0', 'id': None,
                                   'error': {'code': -32700, 'message': 'Parse error'}}))
    batch = body if isinstance(body, list) else [body]
    out = [r for r in (_handle(m) for m in batch if isinstance(m, dict)) if r]
    if not out:
        return _cors(HttpResponse(status=202))
    return _cors(JsonResponse(out if isinstance(body, list) else out[0], safe=False,
                              json_dumps_params={'ensure_ascii': False}))


def openapi(request):
    spec = {'openapi': '3.1.0',
            'info': {'title': 'Private Markets Monitor search', 'version': '1.0',
                     'description': 'Free read-only search of the last 14 days of private-markets news.'},
            'servers': [{'url': SITE}],
            'paths': {'/search/news.json': {'get': {
                'summary': 'Search stories',
                'parameters': [{'name': n, 'in': 'query', 'schema': {'type': t}} for n, t in
                               [('q', 'string'), ('section', 'string'), ('asset_class', 'string'),
                                ('days', 'integer'), ('limit', 'integer')]],
                'responses': {'200': {'description': 'JSON list of stories'}}}}}}
    return _cors(JsonResponse(spec))
