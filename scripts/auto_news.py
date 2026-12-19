#!/usr/bin/env python3
"""Moh Maya Samachar auto-news bot.

Har category ke RSS feeds padhta hai, sabse nayi khabar chunta hai jo pehle
post nahi hui, Gemini se apne shabdon mein chhota summary likhwata hai, aur
_posts/ mein Markdown file bana deta hai, Hinglish aur English dono mein. Har post ke neeche original source
ka link hota hai. Full article kabhi copy nahi hota.

Env vars:
  GEMINI_API_KEY      (required) Google AI Studio key
  GEMINI_MODEL        default: gemini-flash-latest
  MAX_PER_CATEGORY    default: 1
  DRY_RUN=1           sirf print karo, file mat likho
Stdlib only, no pip install needed.
"""
import datetime as dt
import email.utils
import html
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
POSTS = os.path.join(ROOT, "_posts")
SEEN = os.path.join(ROOT, "_data", "seen_sources.json")
FEEDS = os.path.join(ROOT, "scripts", "feeds.json")
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
UA = "Mozilla/5.0 (compatible; MohMayaSamacharBot/1.0)"
MAX_AGE_HOURS = 36



def fetch(url, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def strip_tags(s):
    s = re.sub(r"<script.*?</script>|<style.*?</style>", " ", s or "", flags=re.S | re.I)
    s = re.sub(r"<[^>]+>", " ", s)
    return re.sub(r"\s+", " ", html.unescape(s)).strip()


def parse_date(s):
    if not s:
        return None
    try:
        d = email.utils.parsedate_to_datetime(s)
    except (TypeError, ValueError):
        try:
            d = dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
        except ValueError:
            return None
    return d if d.tzinfo else d.replace(tzinfo=dt.timezone.utc)


def parse_feed(xml_bytes):
    """Return list of dicts: title, link, summary, published, source."""
    root = ET.fromstring(xml_bytes)
    items = []
    ns_atom = "{http://www.w3.org/2005/Atom}"
    for it in root.iter("item"):
        src = it.find("source")
        items.append({
            "title": strip_tags(it.findtext("title")),
            "link": (it.findtext("link") or "").strip(),
            "summary": strip_tags(it.findtext("description")),
            "published": parse_date(it.findtext("pubDate")),
            "source": strip_tags(src.text) if src is not None else "",
        })
    for it in root.iter(ns_atom + "entry"):
        link = it.find(ns_atom + "link")
        items.append({
            "title": strip_tags(it.findtext(ns_atom + "title")),
            "link": link.get("href", "") if link is not None else "",
            "summary": strip_tags(it.findtext(ns_atom + "summary") or it.findtext(ns_atom + "content")),
            "published": parse_date(it.findtext(ns_atom + "updated") or it.findtext(ns_atom + "published")),
            "source": "",
        })
    return [i for i in items if i["title"] and i["link"].startswith("http")]


def article_text(url, limit=2500):
    """Best effort: meta description + first paragraphs. Used only as facts for the summary."""
    try:
        raw = fetch(url).decode("utf-8", "ignore")
    except Exception:
        return ""
    meta = re.findall(r'<meta[^>]+(?:name|property)=["\'](?:og:)?description["\'][^>]+content=["\']([^"\']+)', raw, re.I)
    paras = [strip_tags(p) for p in re.findall(r"<p[^>]*>(.*?)</p>", raw, re.S | re.I)]
    paras = [p for p in paras if len(p) > 60]
    text = " ".join(([html.unescape(meta[0])] if meta else []) + paras)
    return text[:limit]


def source_name(item):
    if item["source"]:
        return item["source"]
    host = urllib.parse.urlparse(item["link"]).netloc.replace("www.", "")
    return {"thehindu.com": "The Hindu", "bbc.co.uk": "BBC", "bbc.com": "BBC",
            "feeds.bbci.co.uk": "BBC"}.get(host, host)


def clean_title(title, src):
    # Google News titles end with " - Publisher"
    if src and title.endswith(" - " + src):
        title = title[: -len(src) - 3]
    return title.strip()


def slugify(s, maxlen=60):
    s = re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")
    return (s[:maxlen].rstrip("-")) or "khabar"


def gemini(prompt, key, model):
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    body = json.dumps({
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.4, "responseMimeType": "application/json"},
    }).encode()
    req = urllib.request.Request(url, data=body, headers={
        "Content-Type": "application/json", "x-goog-api-key": key})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                data = json.load(r)
            text = data["candidates"][0]["content"]["parts"][0]["text"]
            return json.loads(text)
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 503) and attempt < 2:
                time.sleep(20 * (attempt + 1))
                continue
            raise
    return None


def build_prompt(cat, item, facts):
    return f"""You are a careful news editor for "Moh Maya Samachar", an Indian news blog.
Rewrite the news below as a SHORT original news brief, in TWO versions:
1. Hinglish: simple Hindi written in Roman/Latin script (like WhatsApp Hindi). Keep names and technical terms in English. No Devanagari.
2. English: simple Indian English.

Rules (both versions):
- Use ONLY facts present in SOURCE TEXT. Never add numbers, names, dates, quotes or claims that are not there.
- If the source text is too thin to write 3 factual sentences, return {{"skip": true}}.
- Your own words. Do not copy sentences from the source. No direct quotes longer than 10 words.
- Neutral tone, no opinion, no clickbait, no emojis.
- Body: 90-170 words, 2-4 short paragraphs, Markdown, no headings.
- Title: max 80 characters. Summary: one line, max 140 characters.

Return JSON only:
{{"skip": false, "title": "Hinglish title", "summary": "Hinglish summary", "body": "Hinglish body",
  "title_en": "English title", "summary_en": "English summary", "body_en": "English body"}}

CATEGORY: {cat}
HEADLINE: {item['title']}
SOURCE: {source_name(item)}
SOURCE TEXT: {facts}
"""


def yaml_str(s):
    return json.dumps(s, ensure_ascii=False)  # JSON string is valid YAML


def write_post(cat, item, out, now):
    date = now.strftime("%Y-%m-%d")
    slug = slugify(out.get("title_en") or out["title"])
    path = os.path.join(POSTS, f"{date}-{slug}.md")
    n = 2
    while os.path.exists(path):
        path = os.path.join(POSTS, f"{date}-{slug}-{n}.md"); n += 1
    front = "\n".join([
        "---",
        f"title: {yaml_str(out['title'].strip())}",
        f"title_en: {yaml_str(out['title_en'].strip())}",
        f"summary: {yaml_str(out.get('summary', '').strip())}",
        f"summary_en: {yaml_str(out.get('summary_en', '').strip())}",
        f"categories: {cat}",
        f"date: {now.strftime('%Y-%m-%d %H:%M:%S %z')}",
        "auto: true",
        f"source_name: {yaml_str(source_name(item))}",
        f"source_url: {yaml_str(item['link'])}",
        "---",
    ])
    body = (f'<div class="lang-hi" markdown="1">\n{out["body"].strip()}\n</div>\n'
            f'<div class="lang-en" markdown="1">\n{out["body_en"].strip()}\n</div>\n')
    with open(path, "w", encoding="utf-8") as f:
        f.write(front + "\n" + body)
    return path


def load_seen():
    try:
        with open(SEEN, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return []


def main():
    key = os.environ.get("GEMINI_API_KEY")
    dry = os.environ.get("DRY_RUN") == "1"
    if not key and not dry:
        sys.exit("GEMINI_API_KEY missing (repo Settings > Secrets > Actions)")
    model = os.environ.get("GEMINI_MODEL", "gemini-flash-latest")
    per_cat = int(os.environ.get("MAX_PER_CATEGORY", "1"))
    with open(FEEDS, encoding="utf-8") as f:
        feeds = json.load(f)
    seen = load_seen()
    seen_set = set(seen)
    seen_titles = {re.sub(r"\W+", "", t.lower())[:50] for t in seen}
    now = dt.datetime.now(IST)
    made = []

    for cat, urls in feeds.items():
        items = []
        for u in urls:
            try:
                items += parse_feed(fetch(u))
            except Exception as e:
                print(f"[{cat}] feed failed {u}: {e}")
        fresh = [i for i in items if i["published"] is None
                 or now - i["published"] < dt.timedelta(hours=MAX_AGE_HOURS)]
        fresh.sort(key=lambda i: i["published"] or now, reverse=True)
        done = 0
        for item in fresh:
            if done >= per_cat:
                break
            src = source_name(item)
            item["title"] = clean_title(item["title"], src)
            tkey = re.sub(r"\W+", "", item["title"].lower())[:50]
            if item["link"] in seen_set or tkey in seen_titles:
                continue
            facts = " ".join(x for x in [item["summary"], article_text(item["link"])] if x)
            if len(facts) < 200:
                continue
            if dry:
                print(f"[{cat}] would write: {item['title']} ({src})")
                done += 1
                continue
            try:
                out = gemini(build_prompt(cat, item, facts), key, model)
            except Exception as e:
                print(f"[{cat}] gemini failed: {e}")
                break
            seen.append(item["link"]); seen.append(item["title"])
            seen_set.add(item["link"]); seen_titles.add(tkey)
            if not out or out.get("skip") or not all(out.get(k) for k in ("title", "body", "title_en", "body_en")):
                print(f"[{cat}] skipped (thin source): {item['title']}")
                continue
            words = min(len(out["body"].split()), len(out["body_en"].split()))
            if words < 50 or max(len(out["body"].split()), len(out["body_en"].split())) > 300:
                print(f"[{cat}] skipped (bad length {words}): {item['title']}")
                continue
            path = write_post(cat, item, out, now)
            made.append(path)
            done += 1
            print(f"[{cat}] wrote {os.path.relpath(path, ROOT)}")
            time.sleep(5)  # free tier rate limit

    if not dry:
        os.makedirs(os.path.dirname(SEEN), exist_ok=True)
        with open(SEEN, "w", encoding="utf-8") as f:
            json.dump(seen[-2000:], f, ensure_ascii=False, indent=0)
    print(f"done: {len(made)} new posts")


if __name__ == "__main__":
    main()
