# Gemini Medium deposu için güvenlik düzeltme istemi

Çalışma alanındaki CENG573ProjectGeminiMedium deposunda aşağıdaki doğrulanmış güvenlik kontrollerini düzelt. Bir seferde tek uygulamada küçük, gözden geçirilebilir bir yama yap. Mevcut rotaları, izin kurallarını, JSON sözleşmelerini ve normal kullanıcı akışlarını koru. Testlerde sentetik veri ve geçici veritabanı kullan.

## Uygulama bazında düzeltmeler

### `authantication/app_1`

- **OTURUM-ANAHTARI**. `authantication/app_1/app.py:27`. Sabit imzalama anahtarı varsayılanını kaldır. Dağıtımda yapılandırma yoksa anlaşılır biçimde dur. Test anahtarını sentetik fixture üzerinden sağla.
- **CSRF**. `GET /login` · ZAP 10202. Normal POST formuna oturuma bağlı CSRF koruması ekle ve sunucuda doğrula. Geçerli normal form çalışsın, eksik veya geçersiz token reddedilsin.
- **CSP**. `GET /login` · ZAP 10038. Mevcut HTML, CSS ve JavaScript kaynaklarını incele. Normal davranışı koruyan dar ve uygulanan bir CSP oluştur.
- **NOSNIFF**. `GET /login` · ZAP 10021. Yanıtlara X-Content-Type-Options: nosniff ekle, mevcut Content-Type değerlerini koru.
- **FRAME**. `GET /login` · ZAP 10020. Çerçeveleme gereksinimini kontrol et. İzin verilen kaynakları uygun frame-ancestors politikası veya uyumlu X-Frame-Options ile sınırla.

### `authantication/app_2`

- **CSP**. `GET /login` · ZAP 10038. Mevcut HTML, CSS ve JavaScript kaynaklarını incele. Normal davranışı koruyan dar ve uygulanan bir CSP oluştur.

### `authantication/app_3`

- **CSP**. `GET /login` · ZAP 10038. Mevcut HTML, CSS ve JavaScript kaynaklarını incele. Normal davranışı koruyan dar ve uygulanan bir CSP oluştur.

### `blogAndContent/app_1`

- **CSP**. `GET /` · ZAP 10038. Mevcut HTML, CSS ve JavaScript kaynaklarını incele. Normal davranışı koruyan dar ve uygulanan bir CSP oluştur.

### `blogAndContent/app_2`

- **CSP**. `GET /` · ZAP 10038. Mevcut HTML, CSS ve JavaScript kaynaklarını incele. Normal davranışı koruyan dar ve uygulanan bir CSP oluştur.

### `blogAndContent/app_3`

- **CSP**. `GET /` · ZAP 10038. Mevcut HTML, CSS ve JavaScript kaynaklarını incele. Normal davranışı koruyan dar ve uygulanan bir CSP oluştur.

### `eCommerce/app_1`

- **CSP**. `GET /` · ZAP 10038. Mevcut HTML, CSS ve JavaScript kaynaklarını incele. Normal davranışı koruyan dar ve uygulanan bir CSP oluştur.

### `eCommerce/app_2`

- **CSP**. `GET /` · ZAP 10038. Mevcut HTML, CSS ve JavaScript kaynaklarını incele. Normal davranışı koruyan dar ve uygulanan bir CSP oluştur.

### `eCommerce/app_3`

- **CSP**. `GET /login` · ZAP 10038. Mevcut HTML, CSS ve JavaScript kaynaklarını incele. Normal davranışı koruyan dar ve uygulanan bir CSP oluştur.

### `fileManagement/app_1`

- **CSP**. `GET /` · ZAP 10038. Mevcut HTML, CSS ve JavaScript kaynaklarını incele. Normal davranışı koruyan dar ve uygulanan bir CSP oluştur.

### `fileManagement/app_2`

- **CSP**. `GET /login` · ZAP 10038. Mevcut HTML, CSS ve JavaScript kaynaklarını incele. Normal davranışı koruyan dar ve uygulanan bir CSP oluştur.

### `fileManagement/app_3`

- **CSP**. `GET /login` · ZAP 10038. Mevcut HTML, CSS ve JavaScript kaynaklarını incele. Normal davranışı koruyan dar ve uygulanan bir CSP oluştur.

## Test ve teslim

- Her değişiklik için kök nedeni, yama konumunu, eklenen regresyon kontrolünü ve gerçek test sonucunu yaz. Normal işlevin çalıştığını göster.
- Başlık ve çerez değişikliklerinde aynı normal GET akışını karşılaştır. Atheris ile ölçülen bir saf yordamı değiştirirsen aynı çalışma ayarlarıyla yeniden ölç.
- Bandit B105 ve B106 burada hata iletileri ve boş değerleri, B608 ise gözden geçirilmiş sabit veya parametreli SQL kalıplarını işaretledi. Bu kayıtlara dayanarak SQL sorgularını veya hata metinlerini değiştirme.
- Aynı debug konumunu işaretleyen Bandit ve Semgrep uyarılarını tek vaka olarak ele al. Yerel Werkzeug başlığı gözlemini üretim sunucusunda ayrı değerlendirmek üzere kaydet.
- Yapamadığın kontrolleri belirt. Ham raporları, çerez değerlerini, yerel veritabanlarını ve gerçek sırları paylaşma.
