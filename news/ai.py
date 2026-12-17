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
# Backups, tried in this order when the main model fails or is full. (llama-3.1-8b-instant was shut down by Groq
# on 16 Aug 2026.) Each model has its own free limit.
FALLBACK_MODELS = ['openai/gpt-oss-120b', 'qwen/qwen3.8-27b']

SYSTEM = (
    "You write one short overview for a private-markets news website. "
    "Use ONLY the headline and publisher excerpts you are given. Do not add facts, names, "
    "numbers, dates, causes or opinions that are not in that text. "
    "Write exactly 5-6 plain sentences (approximately 100-130 words in total), neutral tone, in your own words. "
    "Each sentence should be substantive but concise. If the text only supports fewer sentences, write fewer; never pad. "
    "If the text is too thin to say anything beyond repeating the headline, answer exactly: SKIP. "
    "Aim for 5 sentences minimum; if 6 sentences would be repetitive, 5 is acceptable. "
    "The total should be 100-130 words; do not exceed 150 words."
)


SYSTEM_HEADLINE = (
    "You write a short overview for a private-markets news website. You are given ONLY a headline "
    "and a few labels; the article text could not be read. Write 5 plain sentences (approximately "
    "100-130 words). Sentence 1 restates what the headline reports, in your own words. "
    "Sentences 2-5 explain in general terms what this kind of news means for investors in "
    "private markets (for example what a fund close, a deal or a rule change usually involves). "
    "Do NOT state any fact about the specific company, people, numbers, dates or reasons that is not "
    "in the headline or labels, and do not guess. Neutral tone. Never answer SKIP. "
    "Aim for 5 sentences; 6th only if natural. Total 100-130 words; do not exceed 150."
)


class RateLimited(Exception):
    pass


def enabled():
    return bool(os.environ.get('GROQ_API_KEY', '').strip())


def useful_excerpts(headline, excerpts):
    """Drop excerpts that only repeat the headline (feeds often do), so the model is not told
    to skip a story that it could still explain from the headline and labels."""
    def words(t):
        return set(w for w in ''.join(c.lower() if c.isalnum() else ' ' for c in t).split() if len(w) > 2)
    h = words(headline)
    keep = []
    for e in excerpts:
        w = words(e)
        extra = w - h
        if len(e) >= 120 and len(extra) >= 12:
            keep.append(e)
    return keep


last_reason = ''  # why the last attempt gave no text (shown on the staff test page)


def _call(system, material, model, timeout):
    """One request to Groq. Returns (text, reason). Raises RateLimited on HTTP 429."""
    key = os.environ.get('GROQ_API_KEY', '').strip()
    payload = {
        'model': model,
        'messages': [{'role': 'system', 'content': system}, {'role': 'user', 'content': material}],
        'temperature': 0.2,
        'max_tokens': 3000 if 'gpt-oss' in model else 1200,
    }
    if 'gpt-oss' in model:
        payload['reasoning_effort'] = 'low'  # keeps the model from using its whole budget on thinking
    elif 'qwen' in model:
        payload['reasoning_effort'] = 'none'
    req = urllib.request.Request(API_URL, data=json.dumps(payload).encode(), headers={
        'Authorization': f'Bearer {key}', 'Content-Type': 'application/json',
        'User-Agent': 'PrivateMarketsMonitor/1.0'})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = json.load(r)
    except urllib.error.HTTPError as e:
        if e.code == 429:
            raise RateLimited()
        return '', f'HTTP {e.code}'
    choice = data['choices'][0]
    text = ' '.join((choice['message'].get('content') or '').split())
    if not text:
        return '', 'empty answer' + (' (cut off)' if choice.get('finish_reason') == 'length' else '')
    if text.upper().startswith('SKIP'):
        return '', 'model said SKIP'
    if text[-1] not in '.!?"\'”’)':
        # cut off: keep the complete sentences, if there are enough of them
        cut = max(text.rfind('. '), text.rfind('! '), text.rfind('? '))
        if cut < 80:
            return '', 'answer cut off'
        text = text[:cut + 1]
    if len(text) < 30:
        return '', 'answer too short'
    if len(text) > 900:
        cut = max(text.rfind('. ', 0, 900), text.rfind('! ', 0, 900), text.rfind('? ', 0, 900))
        text = text[:cut + 1] if cut > 200 else text[:900]
    return text, ''


def make_overview(headline, excerpts, timeout=20, labels='', model=None):
    """Return an overview. Tries the main model, then the backup model, and if the article text is too
    thin falls back to the headline-and-context prompt, so a story is not left without one.
    Raises RateLimited only when every attempt hit a rate limit."""
    global last_reason
    if not os.environ.get('GROQ_API_KEY', '').strip():
        return ''
    excerpts = useful_excerpts(headline, excerpts)
    material = f"Headline: {headline}\n" + '\n'.join(f"Excerpt: {e}" for e in excerpts[:3])
    if labels:
        material += f"\nLabels: {labels}"
    main = model or os.environ.get('GROQ_MODEL', DEFAULT_MODEL).strip() or DEFAULT_MODEL
    models = [main] + [m for m in FALLBACK_MODELS if m != main]
    systems = [SYSTEM, SYSTEM_HEADLINE] if excerpts else [SYSTEM_HEADLINE]
    limited = 0
    attempts = 0
    reasons = []
    for system in systems:
        for m in models:
            attempts += 1
            try:
                text, reason = _call(system, material, m, timeout)
            except RateLimited:
                limited += 1
                reasons.append(f'{m}: rate limit')
                continue
            except Exception as e:
                reasons.append(f'{m}: error {e}')
                continue
            if text:
                last_reason = ''
                return text
            reasons.append(f'{m}: {reason}')
    last_reason = ' | '.join(reasons)
    if limited == attempts:
        raise RateLimited()
    return ''


def story_labels(story):
    """Facts we already hold about a story, as one line for the AI."""
    bits = [f"publisher: {story.publisher}"]
    if story.category_id:
        bits.append(f"topic: {story.category.name}")
    if story.market_id:
        bits.append(f"asset class: {story.market.name}")
    if story.amount_usd:
        bits.append(f"amount mentioned: ${story.amount_usd / 1e6:,.0f} million")
    return '; '.join(bits)
