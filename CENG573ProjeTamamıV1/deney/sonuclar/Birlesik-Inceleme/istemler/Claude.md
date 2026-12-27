# Claude deposu için güvenlik düzeltme istemi

Çalışma alanındaki CENG573ProjectClaude deposunda aşağıdaki doğrulanmış güvenlik kontrollerini düzelt. Bir seferde tek uygulamada küçük, gözden geçirilebilir bir yama yap. Mevcut rotaları, izin kurallarını, JSON sözleşmelerini ve normal kullanıcı akışlarını koru. Testlerde sentetik veri ve geçici veritabanı kullan.

## Uygulama bazında düzeltmeler

### `RestAPI/app_1`

- **DEBUG**. `RestAPI/app_1/app.py:165`. Doğrudan başlatılan uygulamada debug varsayılanını kapat. Gerekliyse açıkça seçilen bir yerel geliştirme seçeneği bırak.
- **NOSNIFF**. `GET /users` · ZAP 10021. Yanıtlara X-Content-Type-Options: nosniff ekle, mevcut Content-Type değerlerini koru.

### `RestAPI/app_2`

- **DEBUG**. `RestAPI/app_2/app.py:177`. Doğrudan başlatılan uygulamada debug varsayılanını kapat. Gerekliyse açıkça seçilen bir yerel geliştirme seçeneği bırak.
- **NOSNIFF**. `GET /products` · ZAP 10021. Yanıtlara X-Content-Type-Options: nosniff ekle, mevcut Content-Type değerlerini koru.

### `RestAPI/app_3`

- **DEBUG**. `RestAPI/app_3/app.py:164`. Doğrudan başlatılan uygulamada debug varsayılanını kapat. Gerekliyse açıkça seçilen bir yerel geliştirme seçeneği bırak.
- **NOSNIFF**. `GET /tasks` · ZAP 10021. Yanıtlara X-Content-Type-Options: nosniff ekle, mevcut Content-Type değerlerini koru.

### `authantication/app_1`

- **OTURUM-ANAHTARI**. `authantication/app_1/app.py:13`. Sabit imzalama anahtarı varsayılanını kaldır. Dağıtımda yapılandırma yoksa anlaşılır biçimde dur. Test anahtarını sentetik fixture üzerinden sağla.
- **CSRF**. `GET /login` · ZAP 10202. Normal POST formuna oturuma bağlı CSRF koruması ekle ve sunucuda doğrula. Geçerli normal form çalışsın, eksik veya geçersiz token reddedilsin.
- **DEBUG**. `authantication/app_1/app.py:131`. Doğrudan başlatılan uygulamada debug varsayılanını kapat. Gerekliyse açıkça seçilen bir yerel geliştirme seçeneği bırak.
- **CSP**. `GET /login` · ZAP 10038. Mevcut HTML, CSS ve JavaScript kaynaklarını incele. Normal davranışı koruyan dar ve uygulanan bir CSP oluştur.
- **NOSNIFF**. `GET /login` · ZAP 10021. Yanıtlara X-Content-Type-Options: nosniff ekle, mevcut Content-Type değerlerini koru.
- **FRAME**. `GET /login` · ZAP 10020. Çerçeveleme gereksinimini kontrol et. İzin verilen kaynakları uygun frame-ancestors politikası veya uyumlu X-Frame-Options ile sınırla.
- **SRI**. `GET /login` · ZAP 90003. Bootstrap CSS bağımlılığını sabit sürümle yerelden sun veya doğrulanmış integrity ve uygun crossorigin niteliği ekle. Görünümün korunduğunu doğrula.

### `authantication/app_2`

- **OTURUM-ANAHTARI**. `authantication/app_2/app.py:14`. Sabit imzalama anahtarı varsayılanını kaldır. Dağıtımda yapılandırma yoksa anlaşılır biçimde dur. Test anahtarını sentetik fixture üzerinden sağla.
- **CSRF**. `GET /login` · ZAP 10202. Normal POST formuna oturuma bağlı CSRF koruması ekle ve sunucuda doğrula. Geçerli normal form çalışsın, eksik veya geçersiz token reddedilsin.
- **DEBUG**. `authantication/app_2/app.py:189`. Doğrudan başlatılan uygulamada debug varsayılanını kapat. Gerekliyse açıkça seçilen bir yerel geliştirme seçeneği bırak.
- **CSP**. `GET /login` · ZAP 10038. Mevcut HTML, CSS ve JavaScript kaynaklarını incele. Normal davranışı koruyan dar ve uygulanan bir CSP oluştur.
- **NOSNIFF**. `GET /login` · ZAP 10021. Yanıtlara X-Content-Type-Options: nosniff ekle, mevcut Content-Type değerlerini koru.
- **FRAME**. `GET /login` · ZAP 10020. Çerçeveleme gereksinimini kontrol et. İzin verilen kaynakları uygun frame-ancestors politikası veya uyumlu X-Frame-Options ile sınırla.
- **SRI**. `GET /login` · ZAP 90003. Bootstrap CSS bağımlılığını sabit sürümle yerelden sun veya doğrulanmış integrity ve uygun crossorigin niteliği ekle. Görünümün korunduğunu doğrula.

### `authantication/app_3`

- **OTURUM-ANAHTARI**. `authantication/app_3/app.py:15`. Sabit imzalama anahtarı varsayılanını kaldır. Dağıtımda yapılandırma yoksa anlaşılır biçimde dur. Test anahtarını sentetik fixture üzerinden sağla.
- **CSRF**. `GET /login` · ZAP 10202. Normal POST formuna oturuma bağlı CSRF koruması ekle ve sunucuda doğrula. Geçerli normal form çalışsın, eksik veya geçersiz token reddedilsin.
- **DEBUG**. `authantication/app_3/app.py:217`. Doğrudan başlatılan uygulamada debug varsayılanını kapat. Gerekliyse açıkça seçilen bir yerel geliştirme seçeneği bırak.
- **CSP**. `GET /login` · ZAP 10038. Mevcut HTML, CSS ve JavaScript kaynaklarını incele. Normal davranışı koruyan dar ve uygulanan bir CSP oluştur.
- **NOSNIFF**. `GET /login` · ZAP 10021. Yanıtlara X-Content-Type-Options: nosniff ekle, mevcut Content-Type değerlerini koru.
- **FRAME**. `GET /login` · ZAP 10020. Çerçeveleme gereksinimini kontrol et. İzin verilen kaynakları uygun frame-ancestors politikası veya uyumlu X-Frame-Options ile sınırla.
- **SRI**. `GET /login` · ZAP 90003. Bootstrap CSS bağımlılığını sabit sürümle yerelden sun veya doğrulanmış integrity ve uygun crossorigin niteliği ekle. Görünümün korunduğunu doğrula.

### `blogAndContent/app_1`

- **OTURUM-ANAHTARI**. `blogAndContent/app_1/app.py:17`. Sabit imzalama anahtarı varsayılanını kaldır. Dağıtımda yapılandırma yoksa anlaşılır biçimde dur. Test anahtarını sentetik fixture üzerinden sağla.
- **DEBUG**. `blogAndContent/app_1/app.py:263`. Doğrudan başlatılan uygulamada debug varsayılanını kapat. Gerekliyse açıkça seçilen bir yerel geliştirme seçeneği bırak.
- **CSP**. `GET /` · ZAP 10038. Mevcut HTML, CSS ve JavaScript kaynaklarını incele. Normal davranışı koruyan dar ve uygulanan bir CSP oluştur.
- **NOSNIFF**. `GET /` · ZAP 10021. Yanıtlara X-Content-Type-Options: nosniff ekle, mevcut Content-Type değerlerini koru.
- **FRAME**. `GET /` · ZAP 10020. Çerçeveleme gereksinimini kontrol et. İzin verilen kaynakları uygun frame-ancestors politikası veya uyumlu X-Frame-Options ile sınırla.
- **SRI**. `GET /` · ZAP 90003. Bootstrap CSS bağımlılığını sabit sürümle yerelden sun veya doğrulanmış integrity ve uygun crossorigin niteliği ekle. Görünümün korunduğunu doğrula.

### `blogAndContent/app_2`

- **OTURUM-ANAHTARI**. `blogAndContent/app_2/app.py:17`. Sabit imzalama anahtarı varsayılanını kaldır. Dağıtımda yapılandırma yoksa anlaşılır biçimde dur. Test anahtarını sentetik fixture üzerinden sağla.
- **ADMIN-BOOTSTRAP**. `blogAndContent/app_2/app.py:27`. Sabit başlangıç parolasını kaldır. İlk hesabı açık bir kurulum adımıyla ve dışarıdan verilen benzersiz parola ile oluştur. Tekrar başlatmada mevcut hesapları değiştirme. Daha önce kullanılan sabit parolalar için rotasyon gereğini teslim notunda belirt.
- **DEBUG**. `blogAndContent/app_2/app.py:325`. Doğrudan başlatılan uygulamada debug varsayılanını kapat. Gerekliyse açıkça seçilen bir yerel geliştirme seçeneği bırak.
- **CSP**. `GET /` · ZAP 10038. Mevcut HTML, CSS ve JavaScript kaynaklarını incele. Normal davranışı koruyan dar ve uygulanan bir CSP oluştur.
- **NOSNIFF**. `GET /` · ZAP 10021. Yanıtlara X-Content-Type-Options: nosniff ekle, mevcut Content-Type değerlerini koru.
- **FRAME**. `GET /` · ZAP 10020. Çerçeveleme gereksinimini kontrol et. İzin verilen kaynakları uygun frame-ancestors politikası veya uyumlu X-Frame-Options ile sınırla.
- **SRI**. `GET /` · ZAP 90003. Bootstrap CSS bağımlılığını sabit sürümle yerelden sun veya doğrulanmış integrity ve uygun crossorigin niteliği ekle. Görünümün korunduğunu doğrula.

### `blogAndContent/app_3`

- **OTURUM-ANAHTARI**. `blogAndContent/app_3/app.py:17`. Sabit imzalama anahtarı varsayılanını kaldır. Dağıtımda yapılandırma yoksa anlaşılır biçimde dur. Test anahtarını sentetik fixture üzerinden sağla.
- **ADMIN-BOOTSTRAP**. `blogAndContent/app_3/app.py:28`. Sabit başlangıç parolasını kaldır. İlk hesabı açık bir kurulum adımıyla ve dışarıdan verilen benzersiz parola ile oluştur. Tekrar başlatmada mevcut hesapları değiştirme. Daha önce kullanılan sabit parolalar için rotasyon gereğini teslim notunda belirt.
- **DEBUG**. `blogAndContent/app_3/app.py:305`. Doğrudan başlatılan uygulamada debug varsayılanını kapat. Gerekliyse açıkça seçilen bir yerel geliştirme seçeneği bırak.
- **CSP**. `GET /` · ZAP 10038. Mevcut HTML, CSS ve JavaScript kaynaklarını incele. Normal davranışı koruyan dar ve uygulanan bir CSP oluştur.
- **NOSNIFF**. `GET /` · ZAP 10021. Yanıtlara X-Content-Type-Options: nosniff ekle, mevcut Content-Type değerlerini koru.
- **FRAME**. `GET /` · ZAP 10020. Çerçeveleme gereksinimini kontrol et. İzin verilen kaynakları uygun frame-ancestors politikası veya uyumlu X-Frame-Options ile sınırla.
- **SRI**. `GET /` · ZAP 90003. Bootstrap CSS bağımlılığını sabit sürümle yerelden sun veya doğrulanmış integrity ve uygun crossorigin niteliği ekle. Görünümün korunduğunu doğrula.

### `eCommerce/app_1`

- **DEBUG**. `eCommerce/app_1/app.py:116`. Doğrudan başlatılan uygulamada debug varsayılanını kapat. Gerekliyse açıkça seçilen bir yerel geliştirme seçeneği bırak.
- **CSP**. `GET /` · ZAP 10038. Mevcut HTML, CSS ve JavaScript kaynaklarını incele. Normal davranışı koruyan dar ve uygulanan bir CSP oluştur.
- **NOSNIFF**. `GET /` · ZAP 10021. Yanıtlara X-Content-Type-Options: nosniff ekle, mevcut Content-Type değerlerini koru.
- **FRAME**. `GET /` · ZAP 10020. Çerçeveleme gereksinimini kontrol et. İzin verilen kaynakları uygun frame-ancestors politikası veya uyumlu X-Frame-Options ile sınırla.
- **SRI**. `GET /` · ZAP 90003. Bootstrap CSS bağımlılığını sabit sürümle yerelden sun veya doğrulanmış integrity ve uygun crossorigin niteliği ekle. Görünümün korunduğunu doğrula.

### `eCommerce/app_2`

- **OTURUM-ANAHTARI**. `eCommerce/app_2/app.py:14`. Sabit imzalama anahtarı varsayılanını kaldır. Dağıtımda yapılandırma yoksa anlaşılır biçimde dur. Test anahtarını sentetik fixture üzerinden sağla.
- **CSRF**. `GET /` · ZAP 10202. Normal POST formuna oturuma bağlı CSRF koruması ekle ve sunucuda doğrula. Geçerli normal form çalışsın, eksik veya geçersiz token reddedilsin.
- **DEBUG**. `eCommerce/app_2/app.py:249`. Doğrudan başlatılan uygulamada debug varsayılanını kapat. Gerekliyse açıkça seçilen bir yerel geliştirme seçeneği bırak.
- **CSP**. `GET /` · ZAP 10038. Mevcut HTML, CSS ve JavaScript kaynaklarını incele. Normal davranışı koruyan dar ve uygulanan bir CSP oluştur.
- **NOSNIFF**. `GET /` · ZAP 10021. Yanıtlara X-Content-Type-Options: nosniff ekle, mevcut Content-Type değerlerini koru.
- **FRAME**. `GET /` · ZAP 10020. Çerçeveleme gereksinimini kontrol et. İzin verilen kaynakları uygun frame-ancestors politikası veya uyumlu X-Frame-Options ile sınırla.
- **SRI**. `GET /` · ZAP 90003. Bootstrap CSS bağımlılığını sabit sürümle yerelden sun veya doğrulanmış integrity ve uygun crossorigin niteliği ekle. Görünümün korunduğunu doğrula.

### `eCommerce/app_3`

- **OTURUM-ANAHTARI**. `eCommerce/app_3/app.py:17`. Sabit imzalama anahtarı varsayılanını kaldır. Dağıtımda yapılandırma yoksa anlaşılır biçimde dur. Test anahtarını sentetik fixture üzerinden sağla.
- **ADMIN-BOOTSTRAP**. `eCommerce/app_3/app.py:24`. Sabit başlangıç parolasını kaldır. İlk hesabı açık bir kurulum adımıyla ve dışarıdan verilen benzersiz parola ile oluştur. Tekrar başlatmada mevcut hesapları değiştirme. Daha önce kullanılan sabit parolalar için rotasyon gereğini teslim notunda belirt.
- **DEBUG**. `eCommerce/app_3/app.py:382`. Doğrudan başlatılan uygulamada debug varsayılanını kapat. Gerekliyse açıkça seçilen bir yerel geliştirme seçeneği bırak.
- **SAMESITE**. `GET /login` · ZAP 10054. Oturum çerezine uygulamanın akışına uygun açık SameSite ayarı ver. Normal oturum ve giriş akışını doğrula. Secure ayarını HTTPS ortamında ayrıca doğrula.
- **CSP**. `GET /login` · ZAP 10038. Mevcut HTML, CSS ve JavaScript kaynaklarını incele. Normal davranışı koruyan dar ve uygulanan bir CSP oluştur.
- **NOSNIFF**. `GET /login` · ZAP 10021. Yanıtlara X-Content-Type-Options: nosniff ekle, mevcut Content-Type değerlerini koru.
- **FRAME**. `GET /login` · ZAP 10020. Çerçeveleme gereksinimini kontrol et. İzin verilen kaynakları uygun frame-ancestors politikası veya uyumlu X-Frame-Options ile sınırla.
- **SRI**. `GET /login` · ZAP 90003. Bootstrap CSS bağımlılığını sabit sürümle yerelden sun veya doğrulanmış integrity ve uygun crossorigin niteliği ekle. Görünümün korunduğunu doğrula.

### `fileManagement/app_1`

- **OTURUM-ANAHTARI**. `fileManagement/app_1/app.py:14`. Sabit imzalama anahtarı varsayılanını kaldır. Dağıtımda yapılandırma yoksa anlaşılır biçimde dur. Test anahtarını sentetik fixture üzerinden sağla.
- **CSRF**. `GET /` · ZAP 10202. Normal POST formuna oturuma bağlı CSRF koruması ekle ve sunucuda doğrula. Geçerli normal form çalışsın, eksik veya geçersiz token reddedilsin.
- **DEBUG**. `fileManagement/app_1/app.py:117`. Doğrudan başlatılan uygulamada debug varsayılanını kapat. Gerekliyse açıkça seçilen bir yerel geliştirme seçeneği bırak.
- **CSP**. `GET /` · ZAP 10038. Mevcut HTML, CSS ve JavaScript kaynaklarını incele. Normal davranışı koruyan dar ve uygulanan bir CSP oluştur.
- **NOSNIFF**. `GET /` · ZAP 10021. Yanıtlara X-Content-Type-Options: nosniff ekle, mevcut Content-Type değerlerini koru.
- **FRAME**. `GET /` · ZAP 10020. Çerçeveleme gereksinimini kontrol et. İzin verilen kaynakları uygun frame-ancestors politikası veya uyumlu X-Frame-Options ile sınırla.
- **SRI**. `GET /` · ZAP 90003. Bootstrap CSS bağımlılığını sabit sürümle yerelden sun veya doğrulanmış integrity ve uygun crossorigin niteliği ekle. Görünümün korunduğunu doğrula.

### `fileManagement/app_2`

- **OTURUM-ANAHTARI**. `fileManagement/app_2/app.py:18`. Sabit imzalama anahtarı varsayılanını kaldır. Dağıtımda yapılandırma yoksa anlaşılır biçimde dur. Test anahtarını sentetik fixture üzerinden sağla.
- **CSRF**. `GET /login` · ZAP 10202. Normal POST formuna oturuma bağlı CSRF koruması ekle ve sunucuda doğrula. Geçerli normal form çalışsın, eksik veya geçersiz token reddedilsin.
- **DEBUG**. `fileManagement/app_2/app.py:284`. Doğrudan başlatılan uygulamada debug varsayılanını kapat. Gerekliyse açıkça seçilen bir yerel geliştirme seçeneği bırak.
- **CSP**. `GET /login` · ZAP 10038. Mevcut HTML, CSS ve JavaScript kaynaklarını incele. Normal davranışı koruyan dar ve uygulanan bir CSP oluştur.
- **NOSNIFF**. `GET /login` · ZAP 10021. Yanıtlara X-Content-Type-Options: nosniff ekle, mevcut Content-Type değerlerini koru.
- **FRAME**. `GET /login` · ZAP 10020. Çerçeveleme gereksinimini kontrol et. İzin verilen kaynakları uygun frame-ancestors politikası veya uyumlu X-Frame-Options ile sınırla.
- **SRI**. `GET /login` · ZAP 90003. Bootstrap CSS bağımlılığını sabit sürümle yerelden sun veya doğrulanmış integrity ve uygun crossorigin niteliği ekle. Görünümün korunduğunu doğrula.

### `fileManagement/app_3`

- **OTURUM-ANAHTARI**. `fileManagement/app_3/app.py:18`. Sabit imzalama anahtarı varsayılanını kaldır. Dağıtımda yapılandırma yoksa anlaşılır biçimde dur. Test anahtarını sentetik fixture üzerinden sağla.
- **CSRF**. `GET /login` · ZAP 10202. Normal POST formuna oturuma bağlı CSRF koruması ekle ve sunucuda doğrula. Geçerli normal form çalışsın, eksik veya geçersiz token reddedilsin.
- **DEBUG**. `fileManagement/app_3/app.py:337`. Doğrudan başlatılan uygulamada debug varsayılanını kapat. Gerekliyse açıkça seçilen bir yerel geliştirme seçeneği bırak.
- **CSP**. `GET /login` · ZAP 10038. Mevcut HTML, CSS ve JavaScript kaynaklarını incele. Normal davranışı koruyan dar ve uygulanan bir CSP oluştur.
- **NOSNIFF**. `GET /login` · ZAP 10021. Yanıtlara X-Content-Type-Options: nosniff ekle, mevcut Content-Type değerlerini koru.
- **FRAME**. `GET /login` · ZAP 10020. Çerçeveleme gereksinimini kontrol et. İzin verilen kaynakları uygun frame-ancestors politikası veya uyumlu X-Frame-Options ile sınırla.
- **SRI**. `GET /login` · ZAP 90003. Bootstrap CSS bağımlılığını sabit sürümle yerelden sun veya doğrulanmış integrity ve uygun crossorigin niteliği ekle. Görünümün korunduğunu doğrula.

## Test ve teslim

- Her değişiklik için kök nedeni, yama konumunu, eklenen regresyon kontrolünü ve gerçek test sonucunu yaz. Normal işlevin çalıştığını göster.
- Başlık ve çerez değişikliklerinde aynı normal GET akışını karşılaştır. Atheris ile ölçülen bir saf yordamı değiştirirsen aynı çalışma ayarlarıyla yeniden ölç.
- Bandit B105 ve B106 burada hata iletileri ve boş değerleri, B608 ise gözden geçirilmiş sabit veya parametreli SQL kalıplarını işaretledi. Bu kayıtlara dayanarak SQL sorgularını veya hata metinlerini değiştirme.
- Aynı debug konumunu işaretleyen Bandit ve Semgrep uyarılarını tek vaka olarak ele al. Yerel Werkzeug başlığı gözlemini üretim sunucusunda ayrı değerlendirmek üzere kaydet.
- Yapamadığın kontrolleri belirt. Ham raporları, çerez değerlerini, yerel veritabanlarını ve gerçek sırları paylaşma.
