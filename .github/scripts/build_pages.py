"""4AUTO — генерує окремі сторінки для Google з index.html.

Для кожної сторінки сайту (/katalog/, /poslugy/... ) і для кожного авто з бази
(/avto/<id>-<назва>/) створюється папка з index.html — копією сайту зі своїм
заголовком, описом, картинкою для соцмереж і розміткою schema.org.
Також оновлює sitemap.xml і 404.html.

Запускається GitHub Actions щогодини та після кожної зміни сайту.
"""
import json, os, re, shutil, sys, html, urllib.request, datetime

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
SITE = "https://4our-auto.com"
SUPABASE_URL = "https://oejzgogyycjrghvtgbjq.supabase.co"
SUPABASE_KEY = "sb_publishable_oDq2Xvg7M79GNUgYuDKTtQ_TkVj4e3D"  # публічний ключ (лише читання авто)

PAGES = {
    # шлях: (заголовок, опис, пріоритет у sitemap)
    "/katalog/": ("Каталог авто з Європи в наявності — 4AUTO",
                  "Авто з Європи в наявності та в дорозі: фото, VIN, пробіг, комплектація і ціна під ключ. Перевірена історія, огляд наживо, оформлення документів.", "0.9"),
    "/poslugy/": ("Послуги з пригону авто з Європи та Канади — 4AUTO",
                  "Пригін авто під ключ, купівля авто в ЄС, авто з Канади, огляд авто в Україні. Пошук, перевірка, доставка, розмитнення та реєстрація.", "0.8"),
    "/poslugy/avto-pid-kliuch/": ("Пригін авто з Європи під ключ — ціни та умови | 4AUTO",
                  "Пригін авто з Європи під ключ від $600: підбір, перевірка VIN та історії, огляд наживо, доставка, розмитнення і реєстрація. Умови та вартість у договорі.", "0.8"),
    "/poslugy/kupivlia-avto-v-yes/": ("Купівля авто в Європі для тих, хто живе в ЄС — 4AUTO",
                  "Допоможемо купити авто в Швеції, Нідерландах чи Німеччині: пошук, перевірка документів і VIN, огляд, переговори з продавцем, реєстрація на вас.", "0.7"),
    "/poslugy/avto-z-kanady/": ("Авто з Канади під замовлення — 4AUTO",
                  "Підбір авто на канадських аукціонах і у дилерів, перевірка історії, викуп, морська доставка, розмитнення та реєстрація в Україні.", "0.7"),
    "/poslugy/ohliad-avto-v-ukraini/": ("Огляд авто перед купівлею в Україні — 4AUTO",
                  "Перевірка вживаного авто перед купівлею: VIN та історія, товщиномір, комп'ютерна діагностика, тест-драйв, звіт із фото та відео.", "0.7"),
    "/pro-nas/": ("Про нас — 4AUTO, пригін авто з Європи 15+ років",
                  "4AUTO — понад 15 років пригону авто з Європи, 1000+ задоволених клієнтів по всій Україні. Прозорі умови, перевірені авто, договір.", "0.6"),
    "/vidguky/": ("Відгуки клієнтів — 4AUTO",
                  "Реальні відгуки покупців 4AUTO з AUTO.RIA, Google Maps та Instagram. Оцінка 5.0.", "0.6"),
    "/pytannia/": ("Питання та відповіді про пригін авто — 4AUTO",
                  "Скільки коштує пригін авто з Європи, скільки часу займає доставка, як перевіряємо авто, як відбувається оплата — відповіді на часті питання.", "0.6"),
    "/blog/": ("Блог про пригін авто з Європи — поради, ціни, перевірка | 4AUTO",
                  "Корисні статті про пригін авто з Європи та Канади: скільки коштує, як перевірити авто перед купівлею, звідки краще везти, етапи пригону під ключ.", "0.7"),
    "/kontakty/": ("Контакти — 4AUTO, Радивилів",
                  "Телефони, Telegram, Instagram і адреса 4AUTO в Радивилові (Рівненська обл.). Пн–Сб 9:00–20:00. Залиште заявку — передзвонимо за 15 хвилин.", "0.6"),
}
NOINDEX = {"/admin/": ("Адмін-панель — 4AUTO", "Вхід для менеджера"),
           "/obrane/": ("Обране авто — 4AUTO", "Ваші збережені авто та порівняння")}

TL = dict(zip("абвгґдеєжзиіїйклмнопрстуфхцчшщьюяыэёъ",
              ["a","b","v","h","g","d","e","ie","zh","z","y","i","i","i","k","l","m","n","o","p","r","s","t","u","f","kh","ts","ch","sh","shch","","iu","ia","y","e","io",""]))


def slugify(t):
    t = str(t or "").lower()
    t = "".join(TL.get(ch, ch) for ch in t)
    t = re.sub(r"[^a-z0-9]+", "-", t).strip("-")
    return t[:60].strip("-")


def car_path(c):
    return "/avto/%s-%s/" % (c["id"], slugify("%s %s %s" % (c.get("mk", ""), c.get("md", ""), c.get("y") or "")))


def esc(s):
    return html.escape(str(s or ""), quote=True)


def absolutize(doc):
    """Сторінки лежать у підпапках — робимо шляхи до файлів абсолютними."""
    doc = re.sub(r'(href|src|poster)="(?!https?:|/|#|data:|mailto:|tel:|viber:|javascript:|\$)([^"]+)"', r'\1="/\2"', doc)
    doc = re.sub(r"""(['"`(])(media/|rates\.json)""", r"\1/\2", doc)
    return doc


def set_head(doc, path, title, desc, image=None, jsonld=None, noindex=False):
    url = SITE + path
    doc = re.sub(r"<title>.*?</title>", "<title>%s</title>" % esc(title), doc, count=1, flags=re.S)
    doc = re.sub(r'<meta name="description" content="[^"]*">', '<meta name="description" content="%s">' % esc(desc), doc, count=1)
    doc = re.sub(r'<link rel="canonical" href="[^"]*">', '<link rel="canonical" href="%s">' % esc(url), doc, count=1)
    doc = re.sub(r'<meta property="og:url" content="[^"]*">', '<meta property="og:url" content="%s">' % esc(url), doc, count=1)
    doc = re.sub(r'<meta property="og:title" content="[^"]*">', '<meta property="og:title" content="%s">' % esc(title), doc, count=1)
    doc = re.sub(r'<meta property="og:description" content="[^"]*">', '<meta property="og:description" content="%s">' % esc(desc), doc, count=1)
    if image:
        doc = re.sub(r'<meta property="og:image" content="[^"]*">', '<meta property="og:image" content="%s">' % esc(image), doc, count=1)
    if jsonld:
        block = '<!--SEO-JSONLD--><script type="application/ld+json">%s</script><!--/SEO-JSONLD-->' % json.dumps(jsonld, ensure_ascii=False).replace("</", "<\\/")
        doc = re.sub(r"<!--SEO-JSONLD-->.*?<!--/SEO-JSONLD-->", lambda m: block, doc, count=1, flags=re.S)
    if noindex:
        doc = doc.replace("<head>", '<head>\n<meta name="robots" content="noindex, nofollow">', 1)
    return doc


def write(path, doc):
    d = os.path.join(ROOT, path.strip("/"))
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "index.html"), "w", encoding="utf-8") as f:
        f.write(doc)


def fetch_cars():
    req = urllib.request.Request(SUPABASE_URL + "/rest/v1/cars?select=*&order=id.desc",
                                 headers={"apikey": SUPABASE_KEY, "Authorization": "Bearer " + SUPABASE_KEY})
    return json.loads(urllib.request.urlopen(req, timeout=30).read().decode("utf-8"))


def fmt_km(n):
    try:
        return "{:,}".format(int(re.sub(r"\D", "", str(n)) or 0)).replace(",", " ")
    except Exception:
        return ""


def car_meta(c):
    name = " ".join(str(x) for x in [c.get("mk"), c.get("md"), c.get("y")] if x)
    price = int(float(c.get("p") or 0))
    status = c.get("status") or "available"
    bits = []
    if c.get("km") not in (None, ""): bits.append("%s км" % fmt_km(c["km"]))
    if c.get("fuel"): bits.append(str(c["fuel"]).lower())
    if c.get("eng"): bits.append("%s л" % str(c["eng"]).replace(",", "."))
    if c.get("gb"): bits.append(str(c["gb"]).lower())
    if c.get("dr"): bits.append({"4x4": "повний привід", "FWD": "передній привід", "RWD": "задній привід"}.get(c["dr"], c["dr"]))
    st = {"sold": "Продано", "transit": "В дорозі"}.get(status, "В наявності")
    title = "%s — $%s | %s | 4AUTO" % (name, "{:,}".format(price).replace(",", " "), st) if price else "%s | 4AUTO" % name
    desc = "%s: %s. %s. Перевірена історія, огляд наживо, оформлення документів. Пригін авто з Європи під ключ — 4AUTO." % (name, ", ".join(bits), st)
    photos = [p for p in (c.get("photos") or []) if p and str(p).startswith("http")]
    path = car_path(c)
    ld = {
        "@context": "https://schema.org", "@type": "Car", "name": name, "url": SITE + path,
        "brand": {"@type": "Brand", "name": c.get("mk") or ""}, "model": c.get("md") or "",
        "description": desc,
    }
    if c.get("y"): ld["vehicleModelDate"] = str(c["y"])
    if c.get("km") not in (None, ""): ld["mileageFromOdometer"] = {"@type": "QuantitativeValue", "value": int(re.sub(r"\D", "", str(c["km"])) or 0), "unitCode": "KMT"}
    if c.get("fuel"): ld["fuelType"] = c["fuel"]
    if c.get("gb"): ld["vehicleTransmission"] = c["gb"]
    if c.get("dr"): ld["driveWheelConfiguration"] = c["dr"]
    if c.get("body"): ld["bodyType"] = c["body"]
    if c.get("vin"): ld["vehicleIdentificationNumber"] = c["vin"]
    if c.get("eng"): ld["vehicleEngine"] = {"@type": "EngineSpecification", "engineDisplacement": {"@type": "QuantitativeValue", "value": str(c["eng"]).replace(",", "."), "unitCode": "LTR"}}
    if photos: ld["image"] = photos[:10]
    if price:
        ld["offers"] = {"@type": "Offer", "price": price, "priceCurrency": "USD", "url": SITE + path,
                        "availability": {"sold": "https://schema.org/SoldOut", "transit": "https://schema.org/PreOrder"}.get(status, "https://schema.org/InStock"),
                        "itemCondition": "https://schema.org/UsedCondition",
                        "seller": {"@id": SITE + "/#dealer"}}
    return path, title, desc[:300], (photos[0] if photos else None), ld, status


def blog_posts(tpl):
    m = re.search(r"/\*BLOG-START\*/const BLOG=(.*?);/\*BLOG-END\*/", tpl, re.S)
    return json.loads(m.group(1).replace("<\\/", "</")) if m else []


def fetch_posts():
    req = urllib.request.Request(SUPABASE_URL + "/rest/v1/posts?select=*",
                                 headers={"apikey": SUPABASE_KEY, "Authorization": "Bearer " + SUPABASE_KEY})
    return json.loads(urllib.request.urlopen(req, timeout=30).read().decode("utf-8"))


def merge_posts(base, rows):
    """Вбудовані статті + статті з адмінки (стаття з бази замінює вбудовану з тим самим slug)."""
    m = {p["slug"]: dict(p) for p in base}
    for r in rows or []:
        if not r.get("slug"):
            continue
        if r.get("published") is False:
            m.pop(r["slug"], None)
            continue
        m[r["slug"]] = {"slug": r["slug"], "title": r.get("title") or "", "desc": r.get("descr") or "",
                        "cat": r.get("cat") or "Поради", "date": str(r.get("date") or r.get("created_at") or "")[:10],
                        "img": r.get("img") or "", "html": r.get("html") or "",
                        "mod": str(r.get("updated_at") or r.get("date") or "")[:10]}
    return sorted(m.values(), key=lambda p: p["date"], reverse=True)


def img_url(img):
    if not img:
        return None
    return img if img.startswith("http") else SITE + "/" + img.lstrip("/")


def grev_link(tpl):
    m = re.search(r"const GREV='([^']+)'", tpl)
    return m.group(1) if m else "https://maps.app.goo.gl/ynfHCqCxbbo2m8ND9"


def faq_items(tpl):
    m = re.search(r"const FAQ=\[(.*?)\n\];", tpl, re.S)
    if not m:
        return []
    return [(q, a) for q, a in re.findall(r"\['((?:[^'\\]|\\.)*)','((?:[^'\\]|\\.)*)'\]", m.group(1))]


def strip_tags(h):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", h)).strip()


def main():
    tpl = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
    base = absolutize(tpl)
    today = datetime.date.today().isoformat()
    urls = [(SITE + "/", "1.0", today)]

    faq = faq_items(tpl)
    for path, (title, desc, prio) in PAGES.items():
        ld = None
        if path == "/pytannia/" and faq:
            ld = {"@context": "https://schema.org", "@type": "FAQPage",
                  "mainEntity": [{"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in faq]}
        write(path, set_head(base, path, title, desc, jsonld=ld))
        urls.append((SITE + path, prio, today))

    # статті блогу: свій заголовок, опис, розмітка Article і готовий текст у HTML
    try:
        rows, pok = fetch_posts(), True
    except Exception as e:
        print("Не вдалося отримати статті з бази:", e)
        rows, pok = [], False
    posts = merge_posts(blog_posts(tpl), rows)
    bkeep = set()
    for p in posts:
        path = "/blog/%s/" % p["slug"]
        ld = {"@context": "https://schema.org", "@type": "BlogPosting", "headline": p["title"], "description": p["desc"],
              "datePublished": p["date"], "dateModified": p.get("mod") or p["date"], "inLanguage": "uk", "url": SITE + path,
              "mainEntityOfPage": SITE + path, "image": SITE + "/media/car-poster.jpg",
              "author": {"@type": "Organization", "name": "4AUTO", "url": SITE + "/"},
              "publisher": {"@type": "Organization", "name": "4AUTO", "logo": {"@type": "ImageObject", "url": SITE + "/icon-512.png"}}}
        img = img_url(p.get("img"))
        if img:
            ld["image"] = img
        doc = set_head(base, path, p["title"] + " — 4AUTO", p["desc"], image=img, jsonld=ld)
        cover = '<figure class="postCover"><img src="%s" alt="%s"></figure>' % (img, esc(p["title"])) if img else ""
        doc = doc.replace("<!--POST-->", cover + p["html"], 1)
        doc = doc.replace('<h1 id="postTitle"></h1>', '<h1 id="postTitle">%s</h1>' % esc(p["title"]), 1)
        doc = doc.replace('<meta property="og:type" content="website">', '<meta property="og:type" content="article">', 1)
        write(path, doc)
        bkeep.add(p["slug"])
        urls.append((SITE + path, "0.7", p.get("mod") or p["date"]))
    bdir = os.path.join(ROOT, "blog")
    if pok and os.path.isdir(bdir):
        for d in os.listdir(bdir):
            if os.path.isdir(os.path.join(bdir, d)) and d not in bkeep:
                shutil.rmtree(os.path.join(bdir, d), ignore_errors=True)
    for path, (t, d) in NOINDEX.items():
        write(path, set_head(base, path, t, d, noindex=True))

    # /vidguk/ — коротке посилання для клієнтів: одразу відкриває відгук у Google
    g = esc(grev_link(tpl))
    write("/vidguk/", '<!doctype html><html lang="uk"><head><meta charset="utf-8"><meta name="robots" content="noindex">'
          '<meta name="viewport" content="width=device-width,initial-scale=1"><title>Відгук про 4AUTO</title>'
          '<meta http-equiv="refresh" content="0;url=%s"><link rel="icon" href="/favicon.svg"></head>'
          '<body style="background:#111214;color:#eee;font-family:sans-serif;text-align:center;padding:60px 20px">'
          '<p>Відкриваємо Google…</p><p><a style="color:#e0c28a" href="%s">Натисніть тут, якщо сторінка не відкрилась</a></p>'
          '<script>location.replace("%s")</script></body></html>' % (g, g, g))

    # 404: та сама сторінка — відкриє нове авто ще до наступного оновлення
    with open(os.path.join(ROOT, "404.html"), "w", encoding="utf-8") as f:
        f.write(set_head(base, "/", "4AUTO — Пригін авто з Європи під ключ", "Пригін авто з Європи під ключ — 4AUTO", noindex=True))

    try:
        cars = fetch_cars()
        ok = True
    except Exception as e:
        print("Не вдалося отримати авто з бази:", e)
        cars, ok = [], False

    keep = set()
    for c in cars:
        if not c.get("id"):
            continue
        path, title, desc, img, ld, status = car_meta(c)
        write(path, set_head(base, path, title, desc, image=img, jsonld=ld))
        keep.add(path.strip("/").split("/")[1])
        lm = str(c.get("updated_at") or c.get("created_at") or today)[:10]
        urls.append((SITE + path, "0.5" if status == "sold" else "0.8", lm))

    # прибираємо сторінки видалених авто (лише якщо базу прочитали успішно)
    avto = os.path.join(ROOT, "avto")
    if ok and os.path.isdir(avto):
        for d in os.listdir(avto):
            if d not in keep:
                shutil.rmtree(os.path.join(avto, d), ignore_errors=True)

    sm = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for u, p, lm in urls:
        sm.append("  <url><loc>%s</loc><lastmod>%s</lastmod><priority>%s</priority></url>" % (esc(u), lm, p))
    sm.append("</urlset>")
    open(os.path.join(ROOT, "sitemap.xml"), "w", encoding="utf-8").write("\n".join(sm) + "\n")
    print("Сторінок: %d (авто: %d)" % (len(urls), len(cars)))


if __name__ == "__main__":
    main()
