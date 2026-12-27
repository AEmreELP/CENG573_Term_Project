#!/usr/bin/env python3
"""Convert local tool output to a readable report; findings remain unverified."""
import html
import json
import pathlib
import sys

out = pathlib.Path(sys.argv[1])
e = lambda value: html.escape(str(value), quote=True)

def page(title, content):
    return ("<!doctype html><html lang='tr'><meta charset='utf-8'>"
            "<meta name='viewport' content='width=device-width,initial-scale=1'>"
            f"<title>{e(title)}</title><style>body{{font:16px system-ui;max-width:1000px;"
            "margin:2rem auto;padding:0 1rem;line-height:1.5;color:#192335}"
            "article{border:1px solid #d4dae4;border-radius:8px;padding:1rem;margin:1rem 0}"
            "pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#f4f6f8;padding:1rem}"
            "code{overflow-wrap:anywhere}.note{background:#fff4d6;padding:1rem}</style>"
            f"<h1>{e(title)}</h1>{content}</html>")

notes = {
    "demo-reset-token": ("Demo sıfırlama belirteci", "Yanıta demo belirteci eklenmesiyle ilgili bir kod kalıbı bulundu.", "İsteği yapan kişiye geçerli bir belirteç verilirse ilgili hesabın parolası değiştirilebilir. Ortam ve belirtecin geçerliliği kontrol edilmelidir."),
    "totp-disabled": ("İkinci faktörün kapatılması", "TOTP durumunu kapatan bir atama bulundu.", "Geçerli bir oturum ek doğrulama olmadan bu işlemi yapabiliyorsa, çalınan oturum ikinci faktörü devre dışı bırakabilir."),
    "sandbox-payment-confirm": ("Ödeme onayı", "Ödemeyi başarılıya geçirebilen bir işlev çağrısı bulundu.", "Sağlayıcı onayı ve ortam denetimi yoksa ödeme durumu yanlış kesinleşebilir. Sandbox davranışını ayrıca değerlendirin."),
    "flask-user-endpoint": ("Kullanıcı listesi", "Kullanıcıları listeleyen bir işleyici bulundu.", "Erişim kontrolü yoksa uygulamaya erişebilen kişiler kullanıcı bilgilerini görebilir; ayrı test gerekir."),
}

semgrep = out / "semgrep.json"
sections = []
if semgrep.exists():
    try:
        data = json.loads(semgrep.read_text(encoding="utf-8"))
        for item in data.get("results", []):
            rule = item.get("check_id", "").split(".")[-1]
            title, cause, impact = notes.get(rule, (rule, item.get("extra", {}).get("message", ""), "Etki ayrıca incelenmelidir."))
            loc = f"{item.get('path', '?')}:{item.get('start', {}).get('line', '?')}"
            sections.append(f"<article><h2>{e(title)}</h2><p><strong>Durum:</strong> İnceleme adayı; otomatik olarak doğrulanmadı.</p><p><strong>Yer:</strong> <code>{e(loc)}</code></p><p><strong>Ne bulundu:</strong> {e(cause)}</p><p><strong>Olası etki:</strong> {e(impact)}</p></article>")
        if not sections:
            sections.append("<p>Kural eşleşmesi bulunmadı. Bu, açık olmadığı anlamına gelmez.</p>")
    except (ValueError, OSError) as exc:
        sections.append(f"<p>Semgrep raporu okunamadı: {e(exc)}</p>")
else:
    sections.append("<p>Semgrep raporu yok; semgrep.log dosyasını inceleyin.</p>")
(out / "semgrep.html").write_text(page("Semgrep: inceleme adayları", "<p class='note'>Bu rapor Semgrep JSON çıktısından oluşturulmuştur. Eşleşmeler doğrulanmış açık değildir.</p>" + "".join(sections)), encoding="utf-8")

log = out / "atheris.log"
content = log.read_text(encoding="utf-8", errors="replace") if log.exists() else "Atheris çalıştırılmadı veya günlük oluşturulmadı."
(out / "atheris.html").write_text(page("Atheris test günlüğü", "<p>Bu HTML görünümü günlükten oluşturuldu; çalıştırılan testin kapsamı ve durumu aşağıda belirtilir.</p><pre>" + e(content) + "</pre>"), encoding="utf-8")

items = [("Bandit HTML (aracın kendi raporu)", "bandit.html"), ("Semgrep açıklamalı HTML", "semgrep.html"), ("Atheris günlük görünümü", "atheris.html"), ("Semgrep JSON (özgün rapor)", "semgrep.json"), ("Bandit JSON", "bandit.json")]
links = "".join(f"<li><a href='{e(path)}'>{e(title)}</a></li>" if (out / path).exists() else f"<li>{e(title)} — oluşturulmadı</li>" for title, path in items)
(out / "index.html").write_text(page("Güvenlik taraması raporları", "<p class='note'>Araç uyarıları tek başına güvenlik açığının doğrulandığını göstermez. ZAP raporları her uygulamanın ayrı klasöründedir.</p><ul>" + links + "</ul>"), encoding="utf-8")
