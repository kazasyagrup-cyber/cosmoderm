#!/usr/bin/env node
// 01.01.2027 (Almatı) sonrası: index/delivery/offer içindeki sabit yeni yıl metinlerini günceller, sonra feed + ürün sayfalarını
// yeni kodla üretir. Tarihten önce hiçbir şey yapmaz; tekrar çalıştırmak zararsız. İş akışı: .github/workflows/kampanya-gecis.yml
const fs = require("fs");
const path = require("path");
const { execFileSync } = require("child_process");
const ROOT = path.join(__dirname, "..");
if (Date.now() < Date.parse("2027-01-01T00:00:00+05:00")) { console.log("Tarih gelmedi, değişiklik yok."); process.exit(0); }
global.window = {};
require(path.join(ROOT, "assets/i18n.js"));
const ru = window.UI_I18N.ru;
const yaz = (f, fn) => { const p = path.join(ROOT, f); const a = fs.readFileSync(p, "utf8"); const b = fn(a); if (a !== b) { fs.writeFileSync(p, b, "utf8"); console.log("güncellendi:", f); } };
yaz("index.html", (h) => {
  for (const k of ["trust.promoNY", "ny.title", "ny.delivery", "ny.until", "marketplace.siteOffer"])
    h = h.replace(new RegExp(`(data-i18n="${k.replace(".", "\\.")}"[^>]*>)[^<]*`), (_, a) => a + ru[k]);
  return h.replace('<span class="ny-pill-big">−20%</span>', '<span class="ny-pill-big">−15%</span>')
    .replace(/(id="ny-code"[^>]*>)НОВЫЙГОД/, "$1КРАСОТА")
    .replace('class="ny-banner" id="ny-banner" aria-label="Новогодняя акция"', 'class="ny-banner ny-genel" id="ny-banner" aria-label="Специальное предложение"');
});
const par = (re) => (h) => h.replace(/[ \t]*<p>(?:(?!<\/p>)[\s\S])*<\/p>\r?\n/g, (p) => (re.test(p) ? "" : p));
yaz("delivery.html", par(/Новогодняя акция:|Жаңа жылдық акция:/));
yaz("offer.html", par(/В период новогодней акции|жаңа жылдық акция кезеңінде/));
execFileSync(process.execPath, [path.join(__dirname, "generate-seo-feed.js")], { stdio: "inherit" });
