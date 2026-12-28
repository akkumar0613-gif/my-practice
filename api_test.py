#!/usr/bin/env python3
"""Option A: Pick 5 useful APIs from public-apis, test them live, print sample data.

Usage:
  python3 api_test.py          # test all 5
  python3 api_test.py jokes    # test just jokes
"""
import json
import sys
import urllib.request

APIS = {
    "jokes": {
        "url": "https://official-joke-api.appspot.com/random_joke",
        "desc": "Random joke (official-joke-api) — abhi 503 down hai, baad me retry",
        "skip": True,
    },
    "cat": {
        "url": "https://api.thecatapi.com/v1/images/search",
        "desc": "Random cat photo (thecatapi)",
    },
    "dog": {
        "url": "https://dog.ceo/api/breeds/image/random",
        "desc": "Random dog photo (dog.ceo)",
    },
    "crypto": {
        "url": "https://api.coingecko.com/api/v3/simple/price?ids=bitcoin,ethereum&vs_currencies=usd&include_24hr_change=true",
        "desc": "BTC/ETH price + 24h change (coingecko)",
    },
    "quotes": {
        "url": "https://api.api-ninjas.com/v1/quotes?apiKey=live_abcdefghijklmnopqrstuvwxyz",
        "desc": "Random quote (api-ninjas, key needed)",
        "needs_key": True,
    },
}


def fetch(url):
    import ssl
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    req = urllib.request.Request(url, headers={"User-Agent": "ReelMaker/1.0"})
    with urllib.request.urlopen(req, timeout=20, context=ctx) as r:
        return json.loads(r.read().decode("utf-8"))


def show(name):
    entry = APIS[name]
    print(f"\n=== {name.upper()} — {entry['desc']} ===")
    print(f"URL: {entry['url']}")
    if entry.get("skip"):
        print("SKIP (down hai)")
        return False
    if entry.get("needs_key"):
        print("SKIP — free key required (API key lagana hoga)")
        return False
    try:
        data = fetch(entry["url"])
        print("OK ✅")
        print(json.dumps(data, indent=2, ensure_ascii=False)[:600])
        return True
    except Exception as e:
        print(f"FAIL ❌  {e}")
        return False


if __name__ == "__main__":
    which = [a for a in sys.argv[1:]] or list(APIS)
    ok = 0
    for n in which:
        if n in APIS:
            if show(n):
                ok += 1
    print(f"\n{ok}/{len(which)} APIs working")
