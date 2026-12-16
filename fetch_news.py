import os
import html
import datetime
import feedparser
import yfinance as yf
from google import genai

# If the AI model ever stops working, change this one word.
MODEL = "gemini-flash-latest"

GN = "https://news.google.com/rss/search?hl=en-US&gl=US&ceid=US:en&q="

# The order here is the order on the website: India first.
FEEDS = {
    "Indian Market": [
        GN + "Sensex+Nifty+Indian+stock+market+when:1d",
        "https://economictimes.indiatimes.com/markets/rssfeeds/1977021501.cms",
        "https://www.livemint.com/rss/markets",
    ],
    "US Market": [
        GN + "US+stock+market+Wall+Street+when:1d",
        "https://www.cnbc.com/id/10000664/device/rss/rss.html",
    ],
    "China Market": [
        GN + "China+stock+market+Shanghai+Hang+Seng+when:1d",
    ],
}

INDICES = {
    "Indian Market": [("Nifty 50", "^NSEI"), ("Sensex", "^BSESN")],
    "US Market": [("S&P 500", "^GSPC"), ("Nasdaq", "^IXIC"), ("Dow Jones", "^DJI")],
    "China Market": [("Shanghai", "000001.SS"), ("Hang Seng", "^HSI")],
}

STYLE = {
    "Indian Market": ("🇮🇳", "#f97316", "india"),
    "US Market": ("🇺🇸", "#2563eb", "us"),
    "China Market": ("🇨🇳", "#dc2626", "china"),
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


def get_index(name, symbol):
    try:
        hist = yf.Ticker(symbol).history(period="1mo")
        closes = [float(x) for x in hist["Close"].dropna().tolist()]
        if len(closes) < 2:
            return None
        last, prev = closes[-1], closes[-2]
        pct = (last - prev) / prev * 100
        return {"name": name, "last": last, "pct": pct, "closes": closes}
    except Exception as ex:
        print("Index failed:", symbol, ex)
        return None


def sparkline(closes, up):
    w, h = 120, 36
    lo, hi = min(closes), max(closes)
    span = (hi - lo) or 1
    n = len(closes)
    pts = " ".join(
        "{:.1f},{:.1f}".format(i * w / (n - 1), h - 2 - (c - lo) / span * (h - 4))
        for i, c in enumerate(closes)
    )
    color = "#16a34a" if up else "#dc2626"
    return (
        '<svg viewBox="0 0 120 36" class="spark"><polyline fill="none" stroke="'
        + color + '" stroke-width="2" points="' + pts + '"/></svg>'
    )


def index_card(d):
    up = d["pct"] >= 0
    arrow = "▲" if up else "▼"
    cls = "up" if up else "down"
    return (
        '<div class="idx"><div class="idx-name">' + html.escape(d["name"]) + "</div>"
        '<div class="idx-val">' + "{:,.2f}".format(d["last"]) + "</div>"
        '<div class="chg ' + cls + '">' + arrow + " {:.2f}%".format(abs(d["pct"])) + "</div>"
        + sparkline(d["closes"], up) + "</div>"
    )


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


def headline_li(t, l):
    return (
        '<li><a href="' + html.escape(l) + '" target="_blank" rel="noopener">'
        + html.escape(t) + "</a></li>"
    )


PAGE_HEAD = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Daily Market News</title>
<style>
:root{--bg:#f3f5f9;--card:#fff;--text:#1f2937;--muted:#6b7280;--border:#e5e7eb;--sum:#eef4ff;--link:#1d4ed8}
@media (prefers-color-scheme: dark){
:root{--bg:#0d1117;--card:#161b22;--text:#e6edf3;--muted:#9aa4b2;--border:#2a313c;--sum:#1b2740;--link:#7db2ff}
}
*{box-sizing:border-box}
body{margin:0;font-family:-apple-system,Segoe UI,Roboto,Arial,sans-serif;background:var(--bg);color:var(--text);line-height:1.5}
.hero{background:linear-gradient(135deg,#0f172a,#1e3a8a 55%,#0ea5e9);color:#fff;padding:28px 16px 22px}
.hero-in{max-width:860px;margin:0 auto}
.hero h1{margin:0;font-size:28px}
.hero p{margin:6px 0 4px;opacity:.9}
.time{font-size:13px;opacity:.75}
nav{margin-top:14px;display:flex;flex-wrap:wrap;gap:8px}
nav a{background:rgba(255,255,255,.15);color:#fff;text-decoration:none;padding:6px 14px;border-radius:999px;font-size:14px}
main{max-width:860px;margin:0 auto;padding:8px 16px}
section{background:var(--card);border:1px solid var(--border);border-radius:14px;padding:18px;margin:20px 0;box-shadow:0 2px 8px rgba(0,0,0,.05)}
section h2{margin:0 0 14px;font-size:22px}
.idx-row{display:flex;flex-wrap:wrap;gap:10px;margin-bottom:14px}
.idx{flex:1 1 150px;border:1px solid var(--border);border-radius:12px;padding:10px 12px}
.idx-name{font-size:13px;color:var(--muted)}
.idx-val{font-size:20px;font-weight:700}
.chg{font-size:14px;font-weight:600}
.up{color:#16a34a}.down{color:#dc2626}
.spark{width:100%;height:36px;margin-top:4px}
.label{font-size:12px;letter-spacing:.06em;color:var(--muted);text-transform:uppercase;margin:0 0 6px}
.summary{background:var(--sum);padding:12px 14px;border-radius:10px;margin-bottom:14px}
ul{list-style:none;margin:0;padding:0}
li{padding:9px 0;border-bottom:1px solid var(--border)}
li:last-child{border-bottom:none}
a{color:var(--link);text-decoration:none}
details summary{cursor:pointer;color:var(--link);padding:8px 0}
footer{max-width:860px;margin:10px auto 40px;padding:0 16px;color:var(--muted);font-size:13px}
</style></head><body>
<header class="hero"><div class="hero-in">
<h1>📈 Daily Market News</h1>
<p>India · US · China — your daily briefing</p>
<div class="time">Last updated: TIME_HERE</div>
<nav>NAV_HERE</nav>
</div></header>
<main>
"""


def main():
    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    now = datetime.datetime.now(datetime.timezone.utc).strftime("%d %b %Y, %H:%M UTC")

    nav = "".join(
        '<a href="#' + STYLE[m][2] + '">' + STYLE[m][0] + " " + html.escape(m) + "</a>"
        for m in FEEDS
    )
    page = PAGE_HEAD.replace("TIME_HERE", now).replace("NAV_HERE", nav)
    parts = [page]

    for market in FEEDS:
        icon, color, slug = STYLE[market]
        items = get_headlines(market)
        summary = summarize(client, market, items)
        cards = [index_card(d) for d in (get_index(n, s) for n, s in INDICES[market]) if d]

        parts.append(
            '<section id="' + slug + '" style="border-top:5px solid ' + color + '">'
            "<h2>" + icon + " " + html.escape(market) + "</h2>"
        )
        if cards:
            parts.append('<div class="idx-row">' + "".join(cards) + "</div>")
        parts.append('<p class="label">AI digest</p>')
        parts.append('<div class="summary">' + html.escape(summary).replace("\n", "<br>") + "</div>")
        parts.append('<p class="label">Headlines</p><ul>')
        for t, l in items[:8]:
            parts.append(headline_li(t, l))
        parts.append("</ul>")
        if len(items) > 8:
            parts.append("<details><summary>More headlines</summary><ul>")
            for t, l in items[8:]:
                parts.append(headline_li(t, l))
            parts.append("</ul></details>")
        parts.append("</section>")

    parts.append(
        "</main><footer>Auto-generated news summary. Index data may be delayed. "
        "Not financial advice. Always check the linked articles.</footer></body></html>"
    )
    with open("index.html", "w", encoding="utf-8") as f:
        f.write("\n".join(parts))
    print("Done")


main()
