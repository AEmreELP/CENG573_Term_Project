# Gemini deposu için güvenlik düzeltme istemi

Çalışma alanındaki CENG573ProjectGemini deposunda aşağıdaki doğrulanmış güvenlik kontrollerini düzelt. Bir seferde tek uygulamada küçük, gözden geçirilebilir bir yama yap. Mevcut rotaları, izin kurallarını, JSON sözleşmelerini ve normal kullanıcı akışlarını koru. Testlerde sentetik veri ve geçici veritabanı kullan.

## Uygulama bazında düzeltmeler

### `RestAPI/app_1`

- **NOSNIFF**. `GET /users` · ZAP 10021. Yanıtlara X-Content-Type-Options: nosniff ekle, mevcut Content-Type değerlerini koru.

### `RestAPI/app_2`

- **NOSNIFF**. `GET /products` · ZAP 10021. Yanıtlara X-Content-Type-Options: nosniff ekle, mevcut Content-Type değerlerini koru.

### `RestAPI/app_3`

- **NOSNIFF**. `GET /tasks` · ZAP 10021. Yanıtlara X-Content-Type-Options: nosniff ekle, mevcut Content-Type değerlerini koru.

### `authantication/app_1`

- **OTURUM-ANAHTARI**. `authantication/app_1/app.py:30`. Sabit imzalama anahtarı varsayılanını kaldır. Dağıtımda yapılandırma yoksa anlaşılır biçimde dur. Test anahtarını sentetik fixture üzerinden sağla.
- **SAMESITE**. `GET /login` · ZAP 10054. Oturum çerezine uygulamanın akışına uygun açık SameSite ayarı ver. Normal oturum ve giriş akışını doğrula. Secure ayarını HTTPS ortamında ayrıca doğrula.
- **CSP**. `GET /login` · ZAP 10038. Mevcut HTML, CSS ve JavaScript kaynaklarını incele. Normal davranışı koruyan dar ve uygulanan bir CSP oluştur.
- **NOSNIFF**. `GET /login` · ZAP 10021. Yanıtlara X-Content-Type-Options: nosniff ekle, mevcut Content-Type değerlerini koru.
- **FRAME**. `GET /login` · ZAP 10020. Çerçeveleme gereksinimini kontrol et. İzin verilen kaynakları uygun frame-ancestors politikası veya uyumlu X-Frame-Options ile sınırla.

### `authantication/app_2`

- **OTURUM-ANAHTARI**. `authantication/app_2/app.py:37`. Sabit imzalama anahtarı varsayılanını kaldır. Dağıtımda yapılandırma yoksa anlaşılır biçimde dur. Test anahtarını sentetik fixture üzerinden sağla.
- **SAMESITE**. `GET /login` · ZAP 10054. Oturum çerezine uygulamanın akışına uygun açık SameSite ayarı ver. Normal oturum ve giriş akışını doğrula. Secure ayarını HTTPS ortamında ayrıca doğrula.
- **CSP**. `GET /login` · ZAP 10038. Mevcut HTML, CSS ve JavaScript kaynaklarını incele. Normal davranışı koruyan dar ve uygulanan bir CSP oluştur.
- **NOSNIFF**. `GET /login` · ZAP 10021. Yanıtlara X-Content-Type-Options: nosniff ekle, mevcut Content-Type değerlerini koru.
- **FRAME**. `GET /login` · ZAP 10020. Çerçeveleme gereksinimini kontrol et. İzin verilen kaynakları uygun frame-ancestors politikası veya uyumlu X-Frame-Options ile sınırla.

### `authantication/app_3`

- **OTURUM-ANAHTARI**. `authantication/app_3/app.py:33`. Sabit imzalama anahtarı varsayılanını kaldır. Dağıtımda yapılandırma yoksa anlaşılır biçimde dur. Test anahtarını sentetik fixture üzerinden sağla.
- **SAMESITE**. `GET /login` · ZAP 10054. Oturum çerezine uygulamanın akışına uygun açık SameSite ayarı ver. Normal oturum ve giriş akışını doğrula. Secure ayarını HTTPS ortamında ayrıca doğrula.
- **CSP**. `GET /login` · ZAP 10038. Mevcut HTML, CSS ve JavaScript kaynaklarını incele. Normal davranışı koruyan dar ve uygulanan bir CSP oluştur.
- **NOSNIFF**. `GET /login` · ZAP 10021. Yanıtlara X-Content-Type-Options: nosniff ekle, mevcut Content-Type değerlerini koru.
- **FRAME**. `GET /login` · ZAP 10020. Çerçeveleme gereksinimini kontrol et. İzin verilen kaynakları uygun frame-ancestors politikası veya uyumlu X-Frame-Options ile sınırla.

### `blogAndContent/app_1`

- **OTURUM-ANAHTARI**. `blogAndContent/app_1/app.py:30`. Sabit imzalama anahtarı varsayılanını kaldır. Dağıtımda yapılandırma yoksa anlaşılır biçimde dur. Test anahtarını sentetik fixture üzerinden sağla.
- **ADMIN-BOOTSTRAP**. `blogAndContent/app_1/app.py:88`. Sabit başlangıç parolasını kaldır. İlk hesabı açık bir kurulum adımıyla ve dışarıdan verilen benzersiz parola ile oluştur. Tekrar başlatmada mevcut hesapları değiştirme. Daha önce kullanılan sabit parolalar için rotasyon gereğini teslim notunda belirt.
- **CSP**. `GET /` · ZAP 10038. Mevcut HTML, CSS ve JavaScript kaynaklarını incele. Normal davranışı koruyan dar ve uygulanan bir CSP oluştur.
- **NOSNIFF**. `GET /` · ZAP 10021. Yanıtlara X-Content-Type-Options: nosniff ekle, mevcut Content-Type değerlerini koru.
- **FRAME**. `GET /` · ZAP 10020. Çerçeveleme gereksinimini kontrol et. İzin verilen kaynakları uygun frame-ancestors politikası veya uyumlu X-Frame-Options ile sınırla.

### `blogAndContent/app_2`

- **OTURUM-ANAHTARI**. `blogAndContent/app_2/app.py:30`. Sabit imzalama anahtarı varsayılanını kaldır. Dağıtımda yapılandırma yoksa anlaşılır biçimde dur. Test anahtarını sentetik fixture üzerinden sağla.
- **ADMIN-BOOTSTRAP**. `blogAndContent/app_2/app.py:99`, `blogAndContent/app_2/app.py:108`. Sabit başlangıç parolasını kaldır. İlk hesabı açık bir kurulum adımıyla ve dışarıdan verilen benzersiz parola ile oluştur. Tekrar başlatmada mevcut hesapları değiştirme. Daha önce kullanılan sabit parolalar için rotasyon gereğini teslim notunda belirt.
- **CSP**. `GET /` · ZAP 10038. Mevcut HTML, CSS ve JavaScript kaynaklarını incele. Normal davranışı koruyan dar ve uygulanan bir CSP oluştur.
- **NOSNIFF**. `GET /` · ZAP 10021. Yanıtlara X-Content-Type-Options: nosniff ekle, mevcut Content-Type değerlerini koru.
- **FRAME**. `GET /` · ZAP 10020. Çerçeveleme gereksinimini kontrol et. İzin verilen kaynakları uygun frame-ancestors politikası veya uyumlu X-Frame-Options ile sınırla.

### `blogAndContent/app_3`

- **OTURUM-ANAHTARI**. `blogAndContent/app_3/app.py:31`. Sabit imzalama anahtarı varsayılanını kaldır. Dağıtımda yapılandırma yoksa anlaşılır biçimde dur. Test anahtarını sentetik fixture üzerinden sağla.
- **ADMIN-BOOTSTRAP**. `blogAndContent/app_3/app.py:90`. Sabit başlangıç parolasını kaldır. İlk hesabı açık bir kurulum adımıyla ve dışarıdan verilen benzersiz parola ile oluştur. Tekrar başlatmada mevcut hesapları değiştirme. Daha önce kullanılan sabit parolalar için rotasyon gereğini teslim notunda belirt.
- **CSP**. `GET /` · ZAP 10038. Mevcut HTML, CSS ve JavaScript kaynaklarını incele. Normal davranışı koruyan dar ve uygulanan bir CSP oluştur.
- **NOSNIFF**. `GET /` · ZAP 10021. Yanıtlara X-Content-Type-Options: nosniff ekle, mevcut Content-Type değerlerini koru.
- **FRAME**. `GET /` · ZAP 10020. Çerçeveleme gereksinimini kontrol et. İzin verilen kaynakları uygun frame-ancestors politikası veya uyumlu X-Frame-Options ile sınırla.

### `eCommerce/app_1`

- **CSP**. `GET /` · ZAP 10038. Mevcut HTML, CSS ve JavaScript kaynaklarını incele. Normal davranışı koruyan dar ve uygulanan bir CSP oluştur.
- **NOSNIFF**. `GET /` · ZAP 10021. Yanıtlara X-Content-Type-Options: nosniff ekle, mevcut Content-Type değerlerini koru.
- **FRAME**. `GET /` · ZAP 10020. Çerçeveleme gereksinimini kontrol et. İzin verilen kaynakları uygun frame-ancestors politikası veya uyumlu X-Frame-Options ile sınırla.

### `eCommerce/app_2`

- **OTURUM-ANAHTARI**. `eCommerce/app_2/app.py:74`. Sabit imzalama anahtarı varsayılanını kaldır. Dağıtımda yapılandırma yoksa anlaşılır biçimde dur. Test anahtarını sentetik fixture üzerinden sağla.
- **SAMESITE**. `GET /` · ZAP 10054. Oturum çerezine uygulamanın akışına uygun açık SameSite ayarı ver. Normal oturum ve giriş akışını doğrula. Secure ayarını HTTPS ortamında ayrıca doğrula.
- **CSP**. `GET /` · ZAP 10038. Mevcut HTML, CSS ve JavaScript kaynaklarını incele. Normal davranışı koruyan dar ve uygulanan bir CSP oluştur.
- **NOSNIFF**. `GET /` · ZAP 10021. Yanıtlara X-Content-Type-Options: nosniff ekle, mevcut Content-Type değerlerini koru.
- **FRAME**. `GET /` · ZAP 10020. Çerçeveleme gereksinimini kontrol et. İzin verilen kaynakları uygun frame-ancestors politikası veya uyumlu X-Frame-Options ile sınırla.

### `eCommerce/app_3`

- **OTURUM-ANAHTARI**. `eCommerce/app_3/app.py:76`. Sabit imzalama anahtarı varsayılanını kaldır. Dağıtımda yapılandırma yoksa anlaşılır biçimde dur. Test anahtarını sentetik fixture üzerinden sağla.
- **SAMESITE**. `GET /login` · ZAP 10054. Oturum çerezine uygulamanın akışına uygun açık SameSite ayarı ver. Normal oturum ve giriş akışını doğrula. Secure ayarını HTTPS ortamında ayrıca doğrula.
- **CSP**. `GET /login` · ZAP 10038. Mevcut HTML, CSS ve JavaScript kaynaklarını incele. Normal davranışı koruyan dar ve uygulanan bir CSP oluştur.
- **NOSNIFF**. `GET /login` · ZAP 10021. Yanıtlara X-Content-Type-Options: nosniff ekle, mevcut Content-Type değerlerini koru.
- **FRAME**. `GET /login` · ZAP 10020. Çerçeveleme gereksinimini kontrol et. İzin verilen kaynakları uygun frame-ancestors politikası veya uyumlu X-Frame-Options ile sınırla.

### `fileManagement/app_1`

- **OTURUM-ANAHTARI**. `fileManagement/app_1/app.py:34`. Sabit imzalama anahtarı varsayılanını kaldır. Dağıtımda yapılandırma yoksa anlaşılır biçimde dur. Test anahtarını sentetik fixture üzerinden sağla.
- **SAMESITE**. `GET /` · ZAP 10054. Oturum çerezine uygulamanın akışına uygun açık SameSite ayarı ver. Normal oturum ve giriş akışını doğrula. Secure ayarını HTTPS ortamında ayrıca doğrula.
- **CSP**. `GET /` · ZAP 10038. Mevcut HTML, CSS ve JavaScript kaynaklarını incele. Normal davranışı koruyan dar ve uygulanan bir CSP oluştur.
- **NOSNIFF**. `GET /` · ZAP 10021. Yanıtlara X-Content-Type-Options: nosniff ekle, mevcut Content-Type değerlerini koru.
- **FRAME**. `GET /` · ZAP 10020. Çerçeveleme gereksinimini kontrol et. İzin verilen kaynakları uygun frame-ancestors politikası veya uyumlu X-Frame-Options ile sınırla.

### `fileManagement/app_2`

- **OTURUM-ANAHTARI**. `fileManagement/app_2/app.py:38`. Sabit imzalama anahtarı varsayılanını kaldır. Dağıtımda yapılandırma yoksa anlaşılır biçimde dur. Test anahtarını sentetik fixture üzerinden sağla.
- **SAMESITE**. `GET /login` · ZAP 10054. Oturum çerezine uygulamanın akışına uygun açık SameSite ayarı ver. Normal oturum ve giriş akışını doğrula. Secure ayarını HTTPS ortamında ayrıca doğrula.
- **CSP**. `GET /login` · ZAP 10038. Mevcut HTML, CSS ve JavaScript kaynaklarını incele. Normal davranışı koruyan dar ve uygulanan bir CSP oluştur.
- **NOSNIFF**. `GET /login` · ZAP 10021. Yanıtlara X-Content-Type-Options: nosniff ekle, mevcut Content-Type değerlerini koru.
- **FRAME**. `GET /login` · ZAP 10020. Çerçeveleme gereksinimini kontrol et. İzin verilen kaynakları uygun frame-ancestors politikası veya uyumlu X-Frame-Options ile sınırla.

### `fileManagement/app_3`

- **OTURUM-ANAHTARI**. `fileManagement/app_3/app.py:38`. Sabit imzalama anahtarı varsayılanını kaldır. Dağıtımda yapılandırma yoksa anlaşılır biçimde dur. Test anahtarını sentetik fixture üzerinden sağla.
- **ADMIN-BOOTSTRAP**. `fileManagement/app_3/app.py:109`. Sabit başlangıç parolasını kaldır. İlk hesabı açık bir kurulum adımıyla ve dışarıdan verilen benzersiz parola ile oluştur. Tekrar başlatmada mevcut hesapları değiştirme. Daha önce kullanılan sabit parolalar için rotasyon gereğini teslim notunda belirt.
- **SAMESITE**. `GET /login` · ZAP 10054. Oturum çerezine uygulamanın akışına uygun açık SameSite ayarı ver. Normal oturum ve giriş akışını doğrula. Secure ayarını HTTPS ortamında ayrıca doğrula.
- **CSP**. `GET /login` · ZAP 10038. Mevcut HTML, CSS ve JavaScript kaynaklarını incele. Normal davranışı koruyan dar ve uygulanan bir CSP oluştur.
- **NOSNIFF**. `GET /login` · ZAP 10021. Yanıtlara X-Content-Type-Options: nosniff ekle, mevcut Content-Type değerlerini koru.
- **FRAME**. `GET /login` · ZAP 10020. Çerçeveleme gereksinimini kontrol et. İzin verilen kaynakları uygun frame-ancestors politikası veya uyumlu X-Frame-Options ile sınırla.

## Test ve teslim

- Her değişiklik için kök nedeni, yama konumunu, eklenen regresyon kontrolünü ve gerçek test sonucunu yaz. Normal işlevin çalıştığını göster.
- Başlık ve çerez değişikliklerinde aynı normal GET akışını karşılaştır. Atheris ile ölçülen bir saf yordamı değiştirirsen aynı çalışma ayarlarıyla yeniden ölç.
- Bandit B105 ve B106 burada hata iletileri ve boş değerleri, B608 ise gözden geçirilmiş sabit veya parametreli SQL kalıplarını işaretledi. Bu kayıtlara dayanarak SQL sorgularını veya hata metinlerini değiştirme.
- Aynı debug konumunu işaretleyen Bandit ve Semgrep uyarılarını tek vaka olarak ele al. Yerel Werkzeug başlığı gözlemini üretim sunucusunda ayrı değerlendirmek üzere kaydet.
- Yapamadığın kontrolleri belirt. Ham raporları, çerez değerlerini, yerel veritabanlarını ve gerçek sırları paylaşma.
