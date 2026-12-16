import os
import html
import json
import datetime
import feedparser
import yfinance as yf
from google import genai

# If the AI model ever stops working, change this one word.
MODEL = "gemini-flash-latest"

GN = "https://news.google.com/rss/search?hl=en-US&gl=US&ceid=US:en&q="
TV = "https://s3.tradingview.com/external-embedding/"

# Order here = order on the home page: India first.
MARKETS = {
    "india": {
        "title": "Indian Market",
        "icon": "🇮🇳",
        "color": "#f97316",
        "file": "india.html",
        "blurb": "Nifty 50, Sensex, banking and IT stocks",
        "feeds": [
            GN + "Sensex+Nifty+Indian+stock+market+when:1d",
            "https://economictimes.indiatimes.com/markets/rssfeeds/1977021501.cms",
            "https://www.livemint.com/rss/markets",
        ],
        "indices": [("Nifty 50", "^NSEI"), ("Sensex", "^BSESN")],
        "quotes": [
            ("Indices", [("NSE:NIFTY", "Nifty 50"), ("BSE:SENSEX", "Sensex"), ("NSE:BANKNIFTY", "Bank Nifty")]),
            ("Top stocks", [("NSE:RELIANCE", "Reliance"), ("NSE:TCS", "TCS"), ("NSE:HDFCBANK", "HDFC Bank"),
                            ("NSE:INFY", "Infosys"), ("NSE:ICICIBANK", "ICICI Bank")]),
        ],
        "news": {"feedMode": "symbol", "symbol": "NSE:NIFTY"},
    },
    "us": {
        "title": "US Market",
        "icon": "🇺🇸",
        "color": "#2563eb",
        "file": "us.html",
        "blurb": "S&P 500, Nasdaq, Dow Jones and big tech",
        "feeds": [
            GN + "US+stock+market+Wall+Street+when:1d",
            "https://www.cnbc.com/id/10000664/device/rss/rss.html",
        ],
        "indices": [("S&P 500", "^GSPC"), ("Nasdaq", "^IXIC"), ("Dow Jones", "^DJI")],
        "quotes": [
            ("Indices", [("FOREXCOM:SPXUSD", "S&P 500"), ("FOREXCOM:NSXUSD", "Nasdaq 100"), ("FOREXCOM:DJI", "Dow Jones")]),
            ("Top stocks", [("NASDAQ:AAPL", "Apple"), ("NASDAQ:NVDA", "Nvidia"), ("NASDAQ:MSFT", "Microsoft"),
                            ("NASDAQ:TSLA", "Tesla"), ("NASDAQ:AMZN", "Amazon")]),
        ],
        "news": {"feedMode": "symbol", "symbol": "SP:SPX"},
    },
    "china": {
        "title": "China Market",
        "icon": "🇨🇳",
        "color": "#dc2626",
        "file": "china.html",
        "blurb": "Shanghai Composite, Hang Seng and Chinese tech",
        "feeds": [
            GN + "China+stock+market+Shanghai+Hang+Seng+when:1d",
            GN + "Hong+Kong+stocks+China+economy+when:1d",
        ],
        "indices": [("Shanghai", "000001.SS"), ("Hang Seng", "^HSI")],
        "quotes": [
            ("Indices", [("SSE:000001", "Shanghai Composite"), ("SZSE:399001", "Shenzhen Component"), ("HSI:HSI", "Hang Seng")]),
            ("Top stocks", [("HKEX:700", "Tencent"), ("HKEX:9988", "Alibaba"), ("HKEX:1211", "BYD"),
                            ("HKEX:3690", "Meituan"), ("HKEX:1810", "Xiaomi")]),
        ],
        "news": {"feedMode": "symbol", "symbol": "HSI:HSI"},
    },
}

HOME_QUOTES = [
    ("India", [("NSE:NIFTY", "Nifty 50"), ("BSE:SENSEX", "Sensex")]),
    ("US", [("FOREXCOM:SPXUSD", "S&P 500"), ("FOREXCOM:NSXUSD", "Nasdaq 100"), ("FOREXCOM:DJI", "Dow Jones")]),
    ("China", [("SSE:000001", "Shanghai Composite"), ("HSI:HSI", "Hang Seng")]),
]
HOME_NEWS = {"feedMode": "market", "market": "stock"}


def get_headlines(feeds):
    seen, items = set(), []
    for url in feeds:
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


def quotes_widget(groups):
    return {
        "id": "w-left",
        "src": TV + "embed-widget-market-quotes.js",
        "config": {
            "width": "100%",
            "height": 640,
            "symbolsGroups": [
                {"name": g, "symbols": [{"name": s, "displayName": d} for s, d in syms]}
                for g, syms in groups
            ],
            "showSymbolLogo": True,
            "isTransparent": True,
            "locale": "en",
        },
    }


def news_widget(feed):
    cfg = {"displayMode": "regular", "width": "100%", "height": 640, "isTransparent": True, "locale": "en"}
    cfg.update(feed)
    return {"id": "w-right", "src": TV + "embed-widget-timeline.js", "config": cfg}


PAGE = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>TITLE_HERE</title>
<style>
:root{--bg:#f3f5f9;--card:#fff;--text:#1f2937;--muted:#6b7280;--border:#e5e7eb;--sum:#eef4ff;--link:#1d4ed8}
@media (prefers-color-scheme: dark){
:root{--bg:#0d1117;--card:#161b22;--text:#e6edf3;--muted:#9aa4b2;--border:#2a313c;--sum:#1b2740;--link:#7db2ff}
}
*{box-sizing:border-box}
body{margin:0;font-family:-apple-system,Segoe UI,Roboto,Arial,sans-serif;background:var(--bg);color:var(--text);line-height:1.5}
.hero{background:linear-gradient(135deg,#0f172a,#1e3a8a 55%,#0ea5e9);color:#fff;padding:26px 16px 20px}
.hero-in{max-width:1400px;margin:0 auto}
.hero h1{margin:0;font-size:28px}
.hero p{margin:6px 0 4px;opacity:.9}
.time{font-size:13px;opacity:.75}
nav{margin-top:14px;display:flex;flex-wrap:wrap;gap:8px}
nav a{background:rgba(255,255,255,.15);color:#fff;text-decoration:none;padding:6px 14px;border-radius:999px;font-size:14px}
nav a:hover{background:rgba(255,255,255,.3)}
.layout{display:grid;grid-template-columns:290px minmax(0,1fr) 310px;gap:16px;max-width:1400px;margin:0 auto;padding:16px}
.side{background:var(--card);border:1px solid var(--border);border-radius:14px;padding:12px;align-self:start}
.center{min-width:0}
@media (max-width:1050px){
.layout{grid-template-columns:1fr}
.left{order:2}.right{order:3}.center{order:1}
}
section{background:var(--card);border:1px solid var(--border);border-radius:14px;padding:18px;margin:0 0 16px;box-shadow:0 2px 8px rgba(0,0,0,.05)}
h2{margin:0 0 14px;font-size:22px}
.cards{display:grid;grid-template-columns:1fr;gap:16px}
.mcard{display:block;background:var(--card);border:1px solid var(--border);border-top:6px solid var(--c);border-radius:14px;padding:18px;color:inherit;text-decoration:none;box-shadow:0 2px 8px rgba(0,0,0,.05);transition:transform .15s}
.mcard:hover{transform:translateY(-3px)}
.mcard h2{margin:4px 0 4px;font-size:26px}
.mcard p{margin:0 0 12px;color:var(--muted)}
.flag{font-size:38px}
.go{display:inline-block;margin-top:6px;color:var(--c);font-weight:700}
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
footer{max-width:1400px;margin:0 auto 40px;padding:0 16px;color:var(--muted);font-size:13px}
</style></head><body>
<header class="hero"><div class="hero-in">
<h1>HEADING_HERE</h1>
<p>SUB_HERE</p>
<div class="time">Last updated: TIME_HERE</div>
<nav>NAV_HERE</nav>
</div></header>
<div class="layout">
<aside class="side left"><p class="label">📊 Live prices</p><div id="w-left" class="tradingview-widget-container"></div></aside>
<main class="center">CENTER_HERE</main>
<aside class="side right"><p class="label">📰 Live market news</p><div id="w-right" class="tradingview-widget-container"></div></aside>
</div>
<footer>Headlines and digest are auto-generated once a day. Live panels are by TradingView and may be delayed. Not financial advice.</footer>
<script>
(function () {
  var dark = window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches;
  var widgets = WIDGETS_JSON;
  widgets.forEach(function (w) {
    var box = document.getElementById(w.id);
    if (!box) { return; }
    var inner = document.createElement("div");
    inner.className = "tradingview-widget-container__widget";
    box.appendChild(inner);
    w.config.colorTheme = dark ? "dark" : "light";
    var s = document.createElement("script");
    s.src = w.src;
    s.async = true;
    s.innerHTML = JSON.stringify(w.config);
    box.appendChild(s);
  });
})();
</script>
</body></html>
"""


def nav_html():
    parts = ['<a href="index.html">🏠 Home</a>']
    for m in MARKETS.values():
        parts.append('<a href="' + m["file"] + '">' + m["icon"] + " " + html.escape(m["title"]) + "</a>")
    return "".join(parts)


def build_page(title, heading, sub, now, center, left, right):
    page = PAGE
    page = page.replace("WIDGETS_JSON", json.dumps([left, right]))
    page = page.replace("TITLE_HERE", html.escape(title))
    page = page.replace("HEADING_HERE", heading)
    page = page.replace("SUB_HERE", sub)
    page = page.replace("TIME_HERE", now)
    page = page.replace("NAV_HERE", nav_html())
    page = page.replace("CENTER_HERE", center)
    return page


def write(name, content):
    with open(name, "w", encoding="utf-8") as f:
        f.write(content)


def main():
    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    now = datetime.datetime.now(datetime.timezone.utc).strftime("%d %b %Y, %H:%M UTC")

    data = {}
    for key, m in MARKETS.items():
        items = get_headlines(m["feeds"])
        summary = summarize(client, m["title"], items)
        cards = [d for d in (get_index(n, s) for n, s in m["indices"]) if d]
        data[key] = {"items": items, "summary": summary, "cards": cards}

    # ----- Home page -----
    tiles = []
    for key, m in MARKETS.items():
        d = data[key]
        idx = '<div class="idx-row">' + "".join(index_card(c) for c in d["cards"]) + "</div>" if d["cards"] else ""
        tiles.append(
            '<a class="mcard" href="' + m["file"] + '" style="--c:' + m["color"] + '">'
            '<div class="flag">' + m["icon"] + "</div>"
            "<h2>" + html.escape(m["title"]) + "</h2>"
            "<p>" + html.escape(m["blurb"]) + "</p>"
            + idx + '<span class="go">Open ' + html.escape(m["title"]) + " →</span></a>"
        )
    home_center = '<div class="cards">' + "".join(tiles) + "</div>"
    write("index.html", build_page(
        "Daily Market News", "📈 Daily Market News",
        "Choose a market to see today's news and numbers", now,
        home_center, quotes_widget(HOME_QUOTES), news_widget(HOME_NEWS),
    ))

    # ----- One page per country -----
    for key, m in MARKETS.items():
        d = data[key]
        items = d["items"]
        c = []
        c.append('<section style="border-top:5px solid ' + m["color"] + '">')
        c.append("<h2>" + m["icon"] + " " + html.escape(m["title"]) + "</h2>")
        if d["cards"]:
            c.append('<div class="idx-row">' + "".join(index_card(x) for x in d["cards"]) + "</div>")
        c.append('<p class="label">AI digest</p>')
        c.append('<div class="summary">' + html.escape(d["summary"]).replace("\n", "<br>") + "</div>")
        c.append('<p class="label">Headlines</p><ul>')
        for t, l in items[:8]:
            c.append(headline_li(t, l))
        c.append("</ul>")
        if len(items) > 8:
            c.append("<details><summary>More headlines</summary><ul>")
            for t, l in items[8:]:
                c.append(headline_li(t, l))
            c.append("</ul></details>")
        c.append("</section>")
        write(m["file"], build_page(
            m["title"] + " - Daily Market News", m["icon"] + " " + html.escape(m["title"]),
            html.escape(m["blurb"]), now,
            "".join(c), quotes_widget(m["quotes"]), news_widget(m["news"]),
        ))
    print("Done")


main()
