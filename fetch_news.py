import os
import html
import datetime
import feedparser
from google import genai

# If the AI model ever stops working, change this one word (see the note below).
MODEL = "gemini-flash-latest"

GN = "https://news.google.com/rss/search?hl=en-US&gl=US&ceid=US:en&q="

FEEDS = {
    "US Market": [
        GN + "US+stock+market+Wall+Street+when:1d",
        "https://www.cnbc.com/id/10000664/device/rss/rss.html",
    ],
    "China Market": [
        GN + "China+stock+market+Shanghai+Hang+Seng+when:1d",
    ],
    "Indian Market": [
        GN + "Sensex+Nifty+Indian+stock+market+when:1d",
        "https://economictimes.indiatimes.com/markets/rssfeeds/1977021501.cms",
        "https://www.livemint.com/rss/markets",
    ],
}


def get_headlines(market):
    seen, items = set(), []
    for url in FEEDS[market]:
        try:
            feed = feedparser.parse(url)
            for e in feed.entries[:10]:
                title = e.get("title", "").strip()
                link = e.get("link", "")
                if title and title not in seen:
                    seen.add(title)
                    items.append((title, link))
        except Exception as ex:
            print("Feed failed:", url, ex)
    return items[:20]


def summarize(client, market, items):
    if not items:
        return "No headlines could be fetched today."
    headlines = "\n".join("- " + t for t, _ in items)
    prompt = (
        f"You are a stock market news analyst. Below are today's headlines for the {market}.\n"
        "Write a short digest in plain text (no markdown, no asterisks) with:\n"
        "MOOD: one sentence on the overall market mood.\n"
        "TOP STORIES: 4 to 5 lines, each starting with '- '.\n"
        "WATCH: one line on sectors or stocks mentioned that deserve attention.\n"
        "Use ONLY information in the headlines. Do not invent numbers or facts.\n\n"
        f"Headlines:\n{headlines}"
    )
    try:
        r = client.models.generate_content(model=MODEL, contents=prompt)
        return r.text.strip()
    except Exception as ex:
        print("AI summary failed:", ex)
        return "AI summary unavailable today. The headlines are listed below."


PAGE_HEAD = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Daily Market News</title>
<style>
body{font-family:Arial,sans-serif;max-width:800px;margin:0 auto;padding:16px;line-height:1.5;background:#fafafa;color:#222}
h1{margin-bottom:0}
.time{color:#666;font-size:14px;margin-top:4px}
section{background:#fff;border:1px solid #ddd;border-radius:10px;padding:16px;margin:20px 0}
.summary{background:#f1f5ff;padding:12px;border-radius:8px}
a{color:#0b5bd3;text-decoration:none}
li{margin:6px 0}
footer{color:#777;font-size:13px;margin:30px 0}
@media (prefers-color-scheme: dark){
body{background:#111;color:#eee}
section{background:#1b1b1b;border-color:#333}
.summary{background:#1d2740}
.time{color:#aaa}
a{color:#7db2ff}
}
</style></head><body>
<h1>Daily Market News</h1>
<div class="time">Last updated: TIME_HERE</div>
"""


def main():
    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    now = datetime.datetime.now(datetime.timezone.utc).strftime("%d %b %Y, %H:%M UTC")
    parts = [PAGE_HEAD.replace("TIME_HERE", now)]
    for market in FEEDS:
        items = get_headlines(market)
        summary = summarize(client, market, items)
        parts.append("<section><h2>" + html.escape(market) + "</h2>")
        parts.append('<div class="summary">' + html.escape(summary).replace("\n", "<br>") + "</div>")
        parts.append("<h3>Headlines</h3><ul>")
        for t, l in items:
            parts.append('<li><a href="' + html.escape(l) + '" target="_blank" rel="noopener">' + html.escape(t) + "</a></li>")
        parts.append("</ul></section>")
    parts.append("<footer>Auto-generated news summary. Not financial advice. Always check the linked articles.</footer></body></html>")
    with open("index.html", "w", encoding="utf-8") as f:
        f.write("\n".join(parts))
    print("Done")


main()
