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


SYSTEM_HEADLINE = (
    "You write one short overview for a private-markets news website. You are given ONLY a headline "
    "and a few labels (publisher, topic, deal value, firms); you have not read the article. "
    "Write 1 or 2 plain sentences (under 45 words) that say what the headline reports, in your own words. "
    "You may explain a financial term in the headline in general terms (for example what a pension "
    "buyout is), but add NO facts about this particular event: no names, numbers, dates, reasons or "
    "outcomes that are not in the headline or labels. Do not speculate. "
    "If the headline is too vague to say anything, answer exactly: SKIP"
)


class RateLimited(Exception):
    pass


def enabled():
    return bool(os.environ.get('GROQ_API_KEY', '').strip())


def make_overview(headline, excerpts, timeout=20, labels=''):
    """Return an overview string, '' if the model says to skip. Raises RateLimited on HTTP 429."""
    key = os.environ.get('GROQ_API_KEY', '').strip()
    if not key or not excerpts:
        return ''  # never write a summary from a headline alone
    material = f"Headline: {headline}\n" + '\n'.join(f"Excerpt: {e}" for e in excerpts[:3])
    if labels:
        material += f"\nLabels: {labels}"
    system = SYSTEM if excerpts else SYSTEM_HEADLINE
    model = os.environ.get('GROQ_MODEL', DEFAULT_MODEL).strip() or DEFAULT_MODEL
    payload = {
        'model': model,
        'messages': [{'role': 'system', 'content': system}, {'role': 'user', 'content': material}],
        'temperature': 0.2,
        'max_tokens': 1500,
    }
    if 'gpt-oss' in model:
        payload['reasoning_effort'] = 'low'  # keeps the model from using its whole budget on thinking
    body = json.dumps(payload).encode()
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
    choice = data['choices'][0]
    if choice.get('finish_reason') == 'length':
        return ''  # the answer was cut off; better no overview than half a sentence
    text = (choice['message'].get('content') or '').strip()
    text = ' '.join(text.split())
    if not text or text.upper().startswith('SKIP') or len(text) < 30 or text[-1] not in '.!?"\'”’)':
        return ''
    return text[:600]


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
