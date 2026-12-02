"""Бере курс USD та EUR з rulya-bank.com.ua і записує rates.json для сайту.
Якщо щось пішло не так — нічого не змінює (сайт показує останній вдалий курс)."""
import json, re, sys, urllib.request, datetime
from html.parser import HTMLParser

URL = "https://rulya-bank.com.ua/"

class Rows(HTMLParser):
    def __init__(self):
        super().__init__(); self.rows = []; self.row = None; self.cell = None
    def handle_starttag(self, t, a):
        if t == "tr": self.row = []
        elif t in ("td", "th") and self.row is not None: self.cell = []
    def handle_endtag(self, t):
        if t in ("td", "th") and self.row is not None and self.cell is not None:
            self.row.append(" ".join(self.cell)); self.cell = None
        elif t == "tr" and self.row is not None:
            self.rows.append(self.row); self.row = None
    def handle_data(self, d):
        if self.cell is not None and d.strip(): self.cell.append(d.strip())

def num(s):
    """Перше додатне число з крапкою/комою, не час (hh:mm) і не зміна (+/-)."""
    for m in re.finditer(r"(?<![\d:+\-])(\d{1,3}[.,]\d{2,4})(?![\d:])", s):
        return float(m.group(1).replace(",", "."))
    return None

def ok(b, s, lo, hi):
    return b and s and lo < b < hi and lo < s < hi and 0 <= s - b < 4

def pick(rows, text, code, lo, hi):
    # 1) таблиця: [валюта, купівля, продаж]
    for r in rows:
        if len(r) >= 3 and re.search(rf"\b{code}\b", r[0]) and "/" not in r[0]:
            b, s = num(r[1]), num(r[2])
            if ok(b, s, lo, hi): return [b, s]
    # 2) запасний варіант: числа після коду валюти в тексті
    for m in re.finditer(rf"\b{code}\b(?!\s*/)", text):
        seg = text[m.end(): m.end() + 200]
        vals = [float(x.replace(",", ".")) for x in re.findall(r"(?<![\d:+\-])(\d{1,3}[.,]\d{2})(?![\d:])", seg)]
        vals = [v for v in vals if lo < v < hi]
        for i, b in enumerate(vals):
            for s in vals[i + 1:]:
                if 0 < s - b < 4: return [b, s]
    return None

def main():
    req = urllib.request.Request(URL, headers={"User-Agent": "Mozilla/5.0 (4AUTO rates bot)"})
    html = urllib.request.urlopen(req, timeout=30).read().decode("utf-8", "replace")
    p = Rows(); p.feed(html)
    text = re.sub(r"<[^>]+>", " ", html); text = re.sub(r"\s+", " ", text)
    usd = pick(p.rows, text, "USD", 25, 90)
    eur = pick(p.rows, text, "EUR", 25, 100)
    print("USD", usd, "EUR", eur)
    if not (usd and eur):
        print("Не вдалося розпізнати курс — rates.json не змінюю"); sys.exit(0)
    now = datetime.datetime.utcnow() + datetime.timedelta(hours=2)
    out = {"usd": usd, "eur": eur, "time": now.strftime("%d.%m.%Y %H:%M"), "src": "rulya-bank.com.ua"}
    try:
        old = json.load(open("rates.json"))
        if old.get("usd") == usd and old.get("eur") == eur:
            print("Курс не змінився"); return
    except Exception:
        pass
    json.dump(out, open("rates.json", "w"), ensure_ascii=False)
    print("Оновлено:", out)

if __name__ == "__main__":
    main()
