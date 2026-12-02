"""Short AI-written overviews of a story, using Groq's free API (https://console.groq.com).

The key is read from the GROQ_API_KEY environment variable. The model can be changed with
GROQ_MODEL. If there is no key, everything here quietly does nothing.
"""
import json
import os
import urllib.error
import urllib.request

API_URL = 'https://api.groq.com/openai/v1/chat/completions'
DEFAULT_MODEL = 'openai/gpt-oss-20b'

SYSTEM = (
    "You write one short overview for a private-markets news website. "
    "Use ONLY the headline and publisher excerpts you are given. Do not add facts, names, "
    "numbers, dates, causes or opinions that are not in that text. "
    "Write 2 or 3 plain sentences (under 60 words in total), neutral tone, in your own words. "
    "If the text is too thin to say anything beyond repeating the headline, answer exactly: SKIP"
)


class RateLimited(Exception):
    pass


def enabled():
    return bool(os.environ.get('GROQ_API_KEY', '').strip())


def make_overview(headline, excerpts, timeout=20):
    """Return an overview string, '' if the model says to skip. Raises RateLimited on HTTP 429."""
    key = os.environ.get('GROQ_API_KEY', '').strip()
    if not key:
        return ''
    material = f"Headline: {headline}\n" + '\n'.join(f"Excerpt: {e}" for e in excerpts[:3])
    body = json.dumps({
        'model': os.environ.get('GROQ_MODEL', DEFAULT_MODEL).strip() or DEFAULT_MODEL,
        'messages': [{'role': 'system', 'content': SYSTEM}, {'role': 'user', 'content': material}],
        'temperature': 0.2,
        'max_tokens': 400,
    }).encode()
    req = urllib.request.Request(API_URL, data=body, headers={
        'Authorization': f'Bearer {key}', 'Content-Type': 'application/json',
        'User-Agent': 'FundNews/1.0'})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = json.load(r)
    except urllib.error.HTTPError as e:
        if e.code == 429:
            raise RateLimited()
        raise
    text = (data['choices'][0]['message'].get('content') or '').strip()
    text = ' '.join(text.split())
    if not text or text.upper().startswith('SKIP') or len(text) < 40:
        return ''
    return text[:600]
