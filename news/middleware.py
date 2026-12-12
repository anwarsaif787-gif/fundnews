"""If the database stops answering (for example the free monthly data limit is used up),
show the last good copy of the page, or a friendly notice, instead of an error page."""
from django.db.utils import DatabaseError, InterfaceError, OperationalError
from django.http import HttpResponse

_last_good = {}  # path -> html of the last good page
MAX_PAGES = 150
NOTICE = ("<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'>"
          "<title>Private Markets Monitor</title>"
          "<body style='font-family:Georgia,serif;background:#EBE3CE;color:#111;max-width:560px;margin:15vh auto;"
          "padding:0 20px;line-height:1.6'><h1>Private Markets Monitor</h1>"
          "<p>The news is being updated and will be back shortly. Please try again in a little while.</p></body>")


class KeepSiteUp:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        try:
            response = self.get_response(request)
        except (OperationalError, InterfaceError, DatabaseError):
            return self.fallback(request)
        if (request.method == 'GET' and response.status_code == 200 and not response.streaming
                and 'text/html' in response.get('Content-Type', '') and len(response.content) < 600_000):
            if len(_last_good) >= MAX_PAGES and request.path not in _last_good:
                _last_good.pop(next(iter(_last_good)))
            _last_good[request.path] = response.content
        return response

    def process_exception(self, request, exception):
        if isinstance(exception, (OperationalError, InterfaceError, DatabaseError)):
            return self.fallback(request)
        return None

    def fallback(self, request):
        body = _last_good.get(request.path)
        if request.method == 'GET' and body:
            return HttpResponse(body, content_type='text/html; charset=utf-8')
        status = 503 if request.method == 'GET' else 503
        resp = HttpResponse(NOTICE, status=status, content_type='text/html; charset=utf-8')
        resp['Retry-After'] = '1800'
        return resp
