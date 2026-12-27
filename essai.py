import urllib.request, time, datetime as D
B="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0 Safari/537.36"
G="LePinsonBoursier/1.0 (radar public; GitHub Actions)"
y=(D.date.today()-D.timedelta(days=3)); f=y-D.timedelta(days=(y.weekday()-4) if y.weekday()>4 else 0)
U=[("stocktwits trend",B,"https://api.stocktwits.com/api/2/trending/symbols.json"),
("stocktwits trend eq",B,"https://api.stocktwits.com/api/2/trending/symbols/equities.json"),
("stocktwits sym",B,"https://api.stocktwits.com/api/2/streams/symbol/NVDA.json"),
("reddit rss",G,"https://www.reddit.com/r/wallstreetbets/hot.rss"),
("reddit rss B",B,"https://www.reddit.com/r/CanadianInvestor/hot.rss"),
("old reddit",B,"https://old.reddit.com/r/CanadianInvestor/.json"),
("bsky public",G,"https://public.api.bsky.app/xrpc/app.bsky.feed.searchPosts?q=%24NVDA&limit=25&sort=latest"),
("bsky api",G,"https://api.bsky.app/xrpc/app.bsky.feed.searchPosts?q=%24NVDA&limit=25&sort=latest"),
("gtrends rss CA",B,"https://trends.google.com/trending/rss?geo=CA"),
("gtrends rss US",B,"https://trends.google.com/trending/rss?geo=US"),
("tradestie",G,"https://api.tradestie.com/v1/apps/reddit"),
("apewisdom",G,"https://apewisdom.io/api/v1.0/filter/all-stocks/page/1"),
("ape canada",G,"https://apewisdom.io/api/v1.0/filter/CanadianInvestor/page/1"),
("ape wsb",G,"https://apewisdom.io/api/v1.0/filter/wallstreetbets/page/1"),
("yahoo US",B,"https://query1.finance.yahoo.com/v1/finance/trending/US?count=25"),
("yahoo CA",B,"https://query1.finance.yahoo.com/v1/finance/trending/CA?count=25"),
("gnews en",B,"https://news.google.com/rss/search?q=%22Nvidia%22+when:7d&hl=en-US&gl=US&ceid=US:en"),
("gnews fr",B,"https://news.google.com/rss/search?q=%22Dollarama%22+when:7d&hl=fr-CA&gl=CA&ceid=CA:fr"),
("gdelt",G,"https://api.gdeltproject.org/api/v2/doc/doc?query=%22Nvidia%22%20sourcelang:english&mode=timelinevolraw&timespan=21d&format=json"),
("hn",G,"https://hn.algolia.com/api/v1/search_by_date?query=Nvidia&tags=story&hitsPerPage=5"),
("finra",B,f"https://cdn.finra.org/equity/regsho/daily/CNMSshvol{f:%Y%m%d}.txt"),
("nasdaq",B,"https://api.nasdaq.com/api/calendar/earnings?date=2027-01-12"),
("coingecko",G,"https://api.coingecko.com/api/v3/search/trending"),
("wikidata",G,"https://query.wikidata.org/sparql?query=SELECT%20%3Fi%20WHERE%20%7B%3Fi%20wdt%3AP414%20wd%3AQ818723%7D%20LIMIT%201&format=json"),
("wiki pv",G,"https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article/en.wikipedia/all-access/user/Nvidia/daily/20261215/20261222"),
("mastodon",G,"https://mastodon.social/api/v1/timelines/tag/stocks?limit=20"),
("lemmy",G,"https://lemmy.world/api/v3/search?q=Nvidia&type_=Posts&sort=New&limit=20"),
("cnn",B,"https://production.dataviz.cnn.io/index/fearandgreed/graphdata"),
("tmx/stockhouse",B,"https://stockhouse.com/community/trending"),
]
for n,ua,u in U:
    try:
        r=urllib.request.urlopen(urllib.request.Request(u,headers={"User-Agent":ua,"Accept":"application/json, application/rss+xml, text/plain, */*"}),timeout=25)
        b=r.read(); print(f"OK  {n:18} {r.status} {len(b):>8} {b[:260]!r}")
    except Exception as e: print(f"--  {n:18} {e}")
    time.sleep(.5)
