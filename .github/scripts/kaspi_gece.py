# -*- coding: utf-8 -*-
"""19.10.2026 — Kaspi GECE FİYATI günlük yenileme, BULUT sürümü (GitHub Actions `kaspi-gece`, her gün 17:00 Almatı).
Yerel naos-kz-rapor/kaspi_gece_guncelle.py ile AYNI kural (kullanıcı 12.10):
  gece fiyatı = o kartın EN UCUZ RESMİ satıcısının (isBrandOfficialPartner, biz hariç) 50 ₸ ALTI
  - en az %10 net kâr tabanı (21.11: ölçülen maliyet — komisyon %12,2 + vergi %3 + teslimat kademesi + paket 200 + iade 5; eskiden alış/0,6); rakip tabanın altındaysa taban
  - asla gündüz fiyatından yüksek olmaz; resmi rakip yoksa / zaten en ucuzsak gece = gündüz
  - gündüz fiyatı (day) DEĞİŞMEZ
  - feed.json'da "sabit_gece": true olan ilanın gece fiyatına dokunulmaz (21.10)
  - 23.10 TESLİMAT EŞİĞİ (kullanıcı): Kaspi'nin satıcıdan kestiği teslimat sipariş TUTARINA göre kademeli (<3.000 173 · <5.000 231 ·
    <10.000 927 · ≥10.000 1.507). Gece fiyatı 9.990 / 4.990'ın hemen üstündeyse ve eşiğe inmek net kârı ARTIRIYORSA (ve kâr ≥%10) → eşiğe iner.
  - 24.10 BOT FRENİ (kullanıcı): BOT_RAKIP'teki satıcı (DERMA COSMETOLOGY) bir kartta mevcut gece/gündüz fiyatımızın 1–5 ₸ ALTINDAYSA
    (bizi 1 ₸ altından takip eden bot) o kartta rakip hesabına KATILMAZ → kovalama durur, fiyat diğer resmi rakiplere göre belirlenir.
Alış fiyatları secret KASPI_ALIS'ta ({sku: alış}; yerelde kaspiapi/kaspi_alis_secret.json'dan yüklenir).
Repo PUBLIC: loga fiyat/alış YAZILMAZ, sadece sayılar. feed.json'u yazar; commit/push workflow'da.
  python .github/scripts/kaspi_gece.py            hesapla + feed.json yaz
  python .github/scripts/kaspi_gece.py --kuru     yalnız hesapla (deneme)"""
import datetime, hashlib, http.cookiejar, json, math, os, sys, time, urllib.request

MID = '15383076'; EXP = 0.30; MIN_KAR = 0.10; INDIRIM = 50
RESMI_ID = '30234404'   # 10.11: Bioderma - Institut Esthederm Official (set_resmi ilanları bu satıcının fiyatını takip eder)
KOM, VERGI = 0.122, 0.03; ESIKLER = (9990, 4990)   # 23.10: teslimat eşiği kuralı · 21.11 A2: KOM banka ekstresinden ÖLÇÜLDÜ (обработка данных %11,2 + процессинг %0,94)
PAKET, IADE = 200, 5   # 21.11 A2 (kullanıcı «direk uygula»): paketleme 200 ₸/adet + iade maliyeti 5 ₸/satış (iade %0,4, ölçülen) — naos-kz-rapor/maliyet_ortak.py ile aynı
BOT_RAKIP, BOT_FARK = {'30348533'}, 5   # 24.10: DERMA COSMETOLOGY — fiyatımızın 1 ₸ altına inen bot; 1..BOT_FARK ₸ altımızdaysa yok sayılır
# 16.12 kullanıcı: «gündüzde yılbaşı gecesi dahil gece fiyatı mantığıyla rekabet et; tek şart BEEV ve Цветная аптека'dan UCUZ OLMA, en fazla onlarla
# aynı fiyat». feed.json gunduz_rekabet_bit tarihine kadar her ilana it['gunduz'] yazılır (gece kuralı: resmi rakip −50 / %10 kâr tabanı / teslimat
# eşiği; ama ≥ BEEV ve ≥ Цветная fiyatı; ≤ gündüz РРЦ 'day'). 'day' DEĞİŞMEZ (РРЦ kalır, bitişte kendiliğinden ona döner). Sunan: cosmoderm-api kaspiFeed.
GUNDUZ_ZEMIN = {'30234404', '15749337'}   # BEEV (Bioderma - Institut Esthederm Official) · Cvetnaya (Цветная аптека)

# 25.10 kullanıcı: DERMA COSMETOLOGY ile ortak kartlarda gece indirimi YOK (gece = gündüz = indirimsiz fiyat; rakip −50 ve teslimat eşiği uygulanmaz).
# 1 haftalık deneme: derma_ortak.json 'bit' tarihinden sonra kendiliğinden eski kurala döner. Günlük rapor: derma_rapor.py
_DO = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'derma_ortak.json'), encoding='utf-8'))
DERMA_ORTAK = set(_DO['kartlar']) if datetime.datetime.now(datetime.timezone.utc) < datetime.datetime.fromisoformat(_DO['bit']) else set()

def teslimat(p): return 173 if p < 3000 else 231 if p < 5000 else 927 if p < 10000 else 1507
def net(p, c): return p * (1 - KOM - VERGI) - teslimat(p) - PAKET - IADE - c
def kar_tabani(c):   # 21.11 A2: net kâr ≥ %10 olan en düşük fiyat (teslimat kademesi fiyata bağlı → kademe kademe); eski: alış/0,6 (%30 ölçümsüz gider)
    pay = 1 - KOM - VERGI - MIN_KAR
    for lo, hi in ((0, 3000), (3000, 5000), (5000, 10000), (10000, 10 ** 9)):
        p = (c + teslimat(lo) + PAKET + IADE) / pay
        if p < hi: return math.ceil(max(p, lo) / 10) * 10
    return math.ceil(p / 10) * 10
KURU = '--kuru' in sys.argv
FEED = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'api', '_kaspi', 'feed.json')

ALIS = json.loads(os.environ.get('KASPI_ALIS') or '{}')
if len(ALIS) < 50:
    sys.exit('KASPI_ALIS secret boş/eksik — feed.json yazılmadı')

UA = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36', 'Accept-Language': 'ru-RU,ru;q=0.9'}
OP = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
# çerez al: yoksa Kaspi isBrandOfficialPartner alanını GÖNDERMİYOR.
# 15.11: Kaspi bu ilk istekte ara sıra 429/503 veriyor (08–15.11 arası ~150 çalışmada 5 kez) → iş 10 sn'de düşüp o saatin fiyatı yazılmıyordu.
# Geçici hata → 10/20/40/60 sn bekleyip toplam 5 deneme; hepsi başarısızsa eskisi gibi hata verir.
# 22.11 (kullanıcı «ok»): 15–22.11 arası 38 çalışmada 9 kez 5 denemenin HEPSİ 429 (yalnız kaspi.kz/shop/ isteği) → kaynak döndürülür:
# /shop/ ve feed'deki ürün sayfaları (/shop/p/-<pid>/ aynı çerezleri verir — 22.11 yerelde ölçüldü), bekleme 15/30/45/60/75/90 sn (~5 dk).
_FEED0 = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'api', '_kaspi', 'feed.json'), encoding='utf-8'))
_PIDS = [i['sku'].split('_')[0] for i in _FEED0['items'] if i['sku'].split('_')[0].isdigit()][:6]
_KAYNAK = ['https://kaspi.kz/shop/'] + [f'https://kaspi.kz/shop/p/-{p}/' for p in _PIDS]
for _d, _bekle in enumerate((15, 30, 45, 60, 75, 90, None)):
    _url = _KAYNAK[_d % len(_KAYNAK)]
    try:
        OP.open(urllib.request.Request(_url, headers=UA), timeout=30).read()
        if _d: print(f'çerez alındı ({_d + 1}. deneme, kaynak {"ana sayfa" if _d % len(_KAYNAK) == 0 else "ürün sayfası"})', flush=True)
        break
    except Exception as _e:
        if _bekle is None: raise
        print(f'çerez isteği hata ({getattr(_e, "code", type(_e).__name__)}), {_bekle} sn sonra başka kaynakla tekrar ({_d + 1}/7)', flush=True)
        time.sleep(_bekle)

def offers(pid):
    out = []
    for page in range(5):
        body = json.dumps({'cityId': '750000000', 'id': pid, 'merchantUID': [], 'limit': 50, 'page': page, 'sortOption': 'PRICE', 'highRating': None,
                           'searchText': None, 'isExcellentMerchant': False, 'zoneId': ['Magnum_ZONE1'], 'installationId': '-1'}).encode()
        req = urllib.request.Request('https://kaspi.kz/yml/offer-view/offers/' + pid, data=body, headers={
            **UA, 'Content-Type': 'application/json; charset=UTF-8', 'Accept': 'application/json, text/*', 'X-KS-City': '750000000',
            'Referer': f'https://kaspi.kz/shop/p/-{pid}/'})
        j = None
        for deneme in range(3):
            try: j = json.load(OP.open(req, timeout=30)); break
            except Exception:
                if deneme == 2: raise
                time.sleep(2 * (deneme + 1))
        if page == 0 and j.get('offers') and 'isBrandOfficialPartner' not in j['offers'][0]:
            raise RuntimeError('resmi satıcı alanı gelmedi (çerez/oturum)')
        out += j.get('offers', [])
        if not j.get('offers') or len(out) >= (j.get('total') or 0): break
    return out

SKU_PID = {'182626': '112596890', '186622': '109450800', '3461020017831': '186695590'}   # standart dışı SKU → gerçek Kaspi kartı (kaspi_rakip.py ile aynı)

feed_txt = open(FEED, encoding='utf-8').read()
feed = json.loads(feed_txt)
items = feed['items']
_GB = feed.get('gunduz_rekabet_bit')
GUNDUZ_AKTIF = bool(_GB) and datetime.datetime.now(datetime.timezone.utc) < datetime.datetime.fromisoformat(_GB)
_ED = feed.get('est_deneme_bit')   # 18.12: Esthederm %10 kâr denemesi (bitince day_once geri yüklenir)
EST_DENEME_AKTIF = bool(_ED) and datetime.datetime.now(datetime.timezone.utc) < datetime.datetime.fromisoformat(_ED)

def gunduz_hesap(day, ham, offs, cost):
    """16.12: gündüz rekabet fiyatı — gece kuralının eşik öncesi fiyatı (ham), BEEV/Цветная'nın altına inmez, РРЦ'yi (day) geçmez, sonra teslimat eşiği."""
    zemin = 0
    for m in GUNDUZ_ZEMIN:
        fp = [o['price'] for o in offs if str(o.get('merchantId')) == m and o.get('price')]
        if fp: zemin = max(zemin, int(math.ceil(min(fp))))
    g = min(day, max(int(ham), zemin))
    for e in ESIKLER:
        if zemin <= e < g and teslimat(e) < teslimat(g) and net(e, cost) >= net(g, cost) and net(e, cost) >= MIN_KAR * e:
            g = e; break
    return int(g), zemin

cache, hata, degisen, nedenler, fren = {}, 0, 0, {}, 0
gdegisen, gnedenler = 0, {}
for it in items:
    sku = it['sku']; day = it['day']; old = it['night']
    gold = it.pop('gunduz', None)   # yalnız aşağıdaki normal kuraldan geçen ilan yeniden alır; diğerleri gündüz = РРЦ (day)
    offs = None
    pid = SKU_PID.get(sku, sku.split('_')[0])
    cost = ALIS.get(sku)
    yeni, neden = day, ''
    if it.get('set_resmi'):   # 10.11 kullanıcı: resmi satıcılı İKİLİ SET ilanları — gündüz = gece = resmi satıcı fiyatı; resmi fiyat zarar ettirirse SATIŞ DIŞI
        if pid not in cache:
            try: cache[pid] = offers(pid)
            except Exception as e: cache[pid] = None; hata += 1; print('HATA kart', pid, type(e).__name__)
            time.sleep(0.3)
        offs = cache[pid]
        rp = [o['price'] for o in (offs or []) if str(o.get('merchantId')) == RESMI_ID and o.get('price')]
        if offs is None or not rp or not cost:
            nedenler['set: resmi yok/okunamadı — dokunulmadı'] = nedenler.get('set: resmi yok/okunamadı — dokunulmadı', 0) + 1
            continue
        p = int(round(min(rp)))
        if net(p, cost) < 0:
            if not it.get('satis_disi'): degisen += 1
            it['satis_disi'] = True; nedenler['set: resmi fiyatta ZARAR → satış dışı'] = nedenler.get('set: resmi fiyatta ZARAR → satış dışı', 0) + 1
            continue
        g = p   # 10.11 kullanıcı (2. karar): setlerde gece = gündüz = resmi fiyat, −50 YOK
        if it.get('satis_disi') or it['day'] != p or it['night'] != g: degisen += 1
        it.pop('satis_disi', None); it['day'] = p; it['night'] = g
        nedenler['set: resmi fiyat (gece=gündüz)'] = nedenler.get('set: resmi fiyat (gece=gündüz)', 0) + 1
        continue
    if it.get('sabit_gece'):   # 21.10 kullanıcı: elle sabitlenen gece fiyatı (Node A/G/P gündüz −%10, Atoderm Baume 45 2950) — görev DOKUNMAZ
        nedenler['elle sabit'] = nedenler.get('elle sabit', 0) + 1
        continue
    if EST_DENEME_AKTIF and 'esthederm' in it.get('brand', '').lower() and pid.isdigit() and cost:
        # 18.12 kullanıcı (1 haftalık deneme, feed.json est_deneme_bit): «%10 kâra in, BEEV ve Цветная altına inme, onlarla aynı olabilirsin;
        # satış gelmezse eskiye dön». gündüz = gece = max(%10 kâr tabanı, BEEV, Цветная), ama denemeden önceki SATIŞ fiyatını (tavan_once =
        # o anki gündüz rekabet fiyatı ya da day) ASLA geçmez — deneme yalnız indirir (Цветная BEEV'den pahalıysa fiyat yükselmesin).
        # Denemeden önceki 'day' → 'day_once'; bitince aşağıda geri yüklenir. MonAmie/diğerleri zemin DEĞİL.
        if pid not in cache:
            try: cache[pid] = offers(pid)
            except Exception as e: cache[pid] = None; hata += 1; print('HATA kart', pid, type(e).__name__)
            time.sleep(0.3)
        if cache[pid] is not None:
            it.setdefault('day_once', it['day']); it.setdefault('tavan_once', int(gold or it['day']))
            zemin = 0
            for m in GUNDUZ_ZEMIN:
                fp = [o['price'] for o in cache[pid] if str(o.get('merchantId')) == m and o.get('price')]
                if fp: zemin = max(zemin, int(math.ceil(min(fp))))
            tb = kar_tabani(cost)
            p = min(max(tb, zemin), it['tavan_once'])
            if it['day'] != p or it['night'] != p: degisen += 1
            it['day'] = p; it['night'] = p
            k = ('Esthederm deneme: BEEV/Цветная fiyatı' if zemin and p == zemin else
                 'Esthederm deneme: %10 kâr' if p == tb else 'Esthederm deneme: önceki fiyat (taban üstte)')
            nedenler[k] = nedenler.get(k, 0) + 1
            continue
    if not EST_DENEME_AKTIF and 'day_once' in it:   # deneme bitti → denemeden önceki gündüz fiyatına dön, sonra eski kural
        it['day'] = it.pop('day_once'); it.pop('tavan_once', None); day = it['day']; degisen += 1
        nedenler['Esthederm deneme bitti → önceki fiyat'] = nedenler.get('Esthederm deneme bitti → önceki fiyat', 0) + 1
    if 'esthederm' in it.get('brand', '').lower() and pid.isdigit() and cost:
        # 22.11 kullanıcı: «Esthederm'de Kaspi'de BEEV ile aynı fiyatta olalım; bizim indirim onunkinden fazla olmasın» (BEEV ay sonuna kadar
        # indirimde; 01–02.12 dönüş fiyatına bakılıp strateji yeniden kararlaştırılacak). gündüz = gece = BEEV (RESMI_ID) canlı fiyatı;
        # −50 ve teslimat eşiği YOK; BEEV %10 kâr tabanının altındaysa taban. BEEV yok/okunamadı → aşağıdaki eski kural.
        if pid not in cache:
            try: cache[pid] = offers(pid)
            except Exception as e: cache[pid] = None; hata += 1; print('HATA kart', pid, type(e).__name__)
            time.sleep(0.3)
        bp = [o['price'] for o in (cache[pid] or []) if str(o.get('merchantId')) == RESMI_ID and o.get('price')]
        if bp:
            b, tb = int(round(min(bp))), kar_tabani(cost)
            p = b if b >= tb else min(tb, it['day'])   # BEEV taban altındaysa: taban, ama mevcut gündüzün ÜSTÜNE çıkmaz
            if it['day'] != p or it['night'] != p: degisen += 1
            it['day'] = p; it['night'] = p
            k = 'Esthederm: BEEV fiyatı' if p == b else 'Esthederm: BEEV taban altı → taban/gündüz'
            nedenler[k] = nedenler.get(k, 0) + 1
            continue
    if pid in DERMA_ORTAK:
        if day != old: degisen += 1
        nedenler['DERMA ortak: indirimsiz'] = nedenler.get('DERMA ortak: indirimsiz', 0) + 1
        it['night'] = day
        continue
    if not pid.isdigit() or not cost:
        yeni, neden = day, 'kart/alış bilinmiyor'
    else:
        if pid not in cache:
            try: cache[pid] = offers(pid)
            except Exception as e: cache[pid] = None; hata += 1; print('HATA kart', pid, type(e).__name__)
            time.sleep(0.3)
        offs = cache[pid]
        if offs is None:
            yeni, neden = day, 'teklifler okunamadı'
        else:
            rakip = [(str(o.get('merchantId')), o['price']) for o in offs if o.get('isBrandOfficialPartner') and str(o.get('merchantId')) != MID and o.get('price')]
            bot = [(m, p) for m, p in rakip if m in BOT_RAKIP and any(1 <= ref - p <= BOT_FARK for ref in (old, day, gold or 0))]
            if bot: fren += 1   # 24.10 bot freni: bizi 1 ₸ altından takip eden botu kovalama
            resmi = [p for m, p in rakip if (m, p) not in bot]
            if not resmi:
                yeni, neden = day, 'resmi rakip yok'
            else:
                best = min(resmi); hedef = round(best - INDIRIM)
                taban = kar_tabani(cost)
                if hedef >= day: yeni, neden = day, 'zaten en ucuz resmi'
                elif hedef >= taban: yeni, neden = hedef, 'resmi rakip − 50'
                elif taban < day: yeni, neden = taban, '%10 kâr tabanı'
                else: yeni, neden = day, 'taban ≥ gündüz'
    if GUNDUZ_AKTIF and cost and offs is not None:
        g, zemin = gunduz_hesap(day, yeni, offs, cost)
        if g < day:
            it['gunduz'] = g
            k = 'BEEV/Цветная fiyatı (zemin)' if g == zemin else 'teslimat eşiği' if g in ESIKLER else 'gece kuralı'
        else: k = 'РРЦ (inmedi)'
        gnedenler[k] = gnedenler.get(k, 0) + 1
        if it.get('gunduz') != gold: gdegisen += 1
    if cost:   # 23.10 teslimat eşiği: kademenin hemen üstündeki fiyat → eşiğe in (yalnız net kâr artıyorsa)
        for e in ESIKLER:
            if e < yeni and teslimat(e) < teslimat(yeni) and net(e, cost) >= net(yeni, cost) and net(e, cost) >= MIN_KAR * e:
                yeni, neden = e, 'teslimat eşiği'; break
    yeni = int(yeni)
    if yeni != old: degisen += 1
    nedenler[neden] = nedenler.get(neden, 0) + 1
    it['night'] = yeni

ind = [it for it in items if it['night'] < it['day']]
print(f'{len(items)} ilan, {len(cache)} kart okundu, {hata} hata, {degisen} gece fiyatı değişti')
print(f'gece inen ilan: {len(ind)} | ort. indirim %{(sum(1 - it["night"] / it["day"] for it in ind) / max(1, len(ind))) * 100:.1f}')
print('nedenler:', nedenler)
print('bot freni (DERMA yok sayıldı):', fren, 'ilan')
gi = [it for it in items if it.get('gunduz')]
print(f'GÜNDÜZ rekabet: {"AKTİF → " + _GB if GUNDUZ_AKTIF else "kapalı"} | inen ilan {len(gi)}, değişen {gdegisen} | ort. indirim %'
      f'{(sum(1 - it["gunduz"] / it["day"] for it in gi) / max(1, len(gi))) * 100:.1f} | nedenler: {gnedenler}')
print('parmak izi:', hashlib.sha256(json.dumps([[it['sku'], it['night']] for it in items]).encode()).hexdigest()[:12])

if hata > len(cache) * 0.3:
    sys.exit('ÇOK FAZLA HATA — feed.json yazılmadı')
if KURU:
    print('kuru mod: yazılmadı'); sys.exit(0)
open(FEED, 'w', encoding='utf-8').write(json.dumps(feed, ensure_ascii=False, indent=0))
print('feed.json yazıldı')
