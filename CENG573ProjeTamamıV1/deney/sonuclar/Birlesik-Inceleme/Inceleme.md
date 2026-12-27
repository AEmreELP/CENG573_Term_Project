# CENG 573 birleşik güvenlik incelemesi

Bu klasörde dört aracın tamamlanmış başlangıç ölçümleri, uyarı kararları ve model düzeltme istemleri bulunuyor. İnceleme öncesinde kaynak dosyaları, statik tarama, ZAP ve test edilen Atheris hedeflerinin manifestlerindeki SHA-256 değerleriyle karşılaştırıldı.

| Araç | Kapsam | Sonuç |
| --- | --- | --- |
| Bandit | 45 uygulama | 90 ham uyarı |
| Semgrep | 45 uygulama ve dört yerel kural | 15 ham uyarı |
| OWASP ZAP | 45 uygulamada birer normal GET | 182 uygulama ve kural kaydı |
| Atheris | 41 saf Python yordamı ve 4 ek Flask form doğrulama hedefi | 450.000 çalıştırma, gözlenen istisna veya test koşulu ihlali yok |

| Depo | Doğrulandı | Yanlış pozitif | Tekrar | Ortam | Bilgi |
| --- | ---: | ---: | ---: | ---: | ---: |
| Claude | 74 | 8 | 15 | 15 | 1 |
| Gemini | 47 | 36 | 0 | 15 | 8 |
| Gemini Medium | 15 | 31 | 0 | 15 | 7 |

287 araç uyarısından 136’sı doğrulanan kontrol eksikliği veya yapılandırma gözlemi, 75’i yanlış pozitif, 15’i tekrar, 61’i ortam veya bilgi kaydı. Buradaki sayım uygulama ve kural kaydı düzeyindedir. ZAP’in Systemic olarak etiketlediği satırlar kaynak rapordaki etiketiyle saklandı.

## Yanlış pozitifler ve tekrarlar

- **B105 ve B106, 63 kayıt.** Parola veya token için hata mesajları, yönlendirme için None varsayılanı ve boş şablon değeri.
- **B608, 12 kayıt.** Sorgulardaki dinamik parçalar kodun sabit sütun veya koşullarından, bağlama yer tutucularından ya da SQLite’ın ürettiği kayıt kimliğinden geliyor. Kullanıcı değerlerinin geçtiği SQL noktalarında bağlama parametreleri kullanılıyor.
- **B201 ve Semgrep, 15 tekrar.** Aynı satırdaki debug ayarını iki araç da bildirdi. Her uygulama bir kez sayıldı. ZAP koşusu debug kapalı Flask CLI profiliyle yapıldı.
- **ZAP 10036 ve 10112, 61 kayıt.** 45 Server başlığı gözlemi yerel Werkzeug sunucusuna ait. 16 oturum yönetimi gözlemi bilgi niteliğinde.

## Doğrulanan kontroller

| Kontrol | Araç kaydı |
| --- | ---: |
| CSP başlığı | 36 |
| X-Content-Type-Options başlığı | 31 |
| Çerçeveleme koruması | 25 |
| Doğrudan başlatmada debug varsayılanı | 15 |
| Harici Bootstrap CSS için SRI | 12 |
| Oturum çerezinde açık SameSite | 9 |
| POST formunda ve ilgili kaynakta CSRF kontrolü | 8 |

Ayrı kaynak incelemesinde 23 sabit Flask oturum anahtarı varsayılanı ve 8 sabit başlangıç parolası konumu doğrulandı. Bu 31 konum araç uyarısı toplamının dışında. Aynı uygulamada birden fazla başlangıç hesabı bulunabiliyor.

ZAP gözlemleri ölçülen GET yanıtıyla ve CSRF için incelenen ilgili kaynakla sınırlı. Atheris başlangıç koşusunda 41 saf Python yordamını ölçtü. Ek koşuda Claude `authantication/app_1` ve `app_2` için veritabanı öncesi kayıt doğrulaması, `blogAndContent/app_1` ve `app_2` için yazı ve yorum formu doğrulaması test edildi. Dört ek hedef ağ erişimi kapalı bir Flask test bağlamı kullandı. Hesap oluşturma, oturum ve veritabanı davranışı ek koşunun kapsamı dışındadır.

## Dosyalar

- [Karar kaydı](karar-kaydi.json) her araç uyarısının konumunu ve karar gerekçesini, manuel kaynak incelemesini ve Atheris kapsamını içerir.
- [Atheris ek koşu özeti](kanit/Atheris-Ek/ozet.tsv) dört form hedefinin sonucunu gösterir. Excel ilk koşu ve ek koşunun toplam kapsamını gösterir.
- [Claude](istemler/Claude.md), [Gemini](istemler/Gemini.md) ve [Gemini Medium](istemler/Gemini-Medium.md) istemleri doğrulanan vakaları uygulamaya göre listeler.
- `kanit/` klasörü yerel ham kanıtları içerir. Model oturumuna yalnızca ilgili istemi ver. Eski manifestlerin mutlak yolları orijinal koşu konumunu gösterir.

[Bandit SQL kuralı](https://bandit.readthedocs.io/en/latest/plugins/b608_hardcoded_sql_expressions.html) · [ZAP pasif kuralları](https://www.zaproxy.org/docs/desktop/addons/passive-scan-rules/)
