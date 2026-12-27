# CENG 573 tekrarlanabilir güvenlik deneyi

## 1. Deney kapsamı

Bu deney, aynı uygulama görevlerinde üretilen Flask kodunda hangi güvenlik uyarılarının görüldüğünü ve inceleme ile doğrulanan sorunların modelin yaptığı değişiklikten sonra giderilip giderilmediğini ölçer. Her depoda beş uygulama kategorisi ve kategori başına üç görev var. Üç depo toplam 45 uygulama, aynı görevler klasör üzerinden eşleştirildiğinde 15 üçlü oluşturuyor.

| Deney grubu | Yerel depo |
| --- | --- |
| Claude | `CENG573ProjectClaude` |
| Gemini | `CENG573ProjectGemini` |
| Gemini Medium | `CENG573ProjectGeminiMedium` |

Proposal, Gemini Flash ve Claude Sonnet’i anıyor. Kesin model kimliklerini, varsa düşünme ayarlarını, üretim tarihlerini ve özgün istemleri üretim kayıtlarından doğrula. Üçüncü depoyu şimdilik keşif grubu olarak raporla. Grupların aynı istem ve koşullarla oluşturulduğunu kayıtlar gösteriyorsa üçüncü grubu ana karşılaştırmaya dahil et. Küçük ve seçilmiş örneklemden genel model güvenliği sıralaması çıkarma.

### Uygulama sırası

| Aşama | Yapılacak iş | Saklanacak kanıt |
| --- | --- | --- |
| 1 | Özgün üretim istemini, model kimliklerini ve ilk uygulama sürümlerini kaydet | İstem kopyası, model ve ayar tablosu, Git commit’leri |
| 2 | 45 uygulamanın Semgrep ve Bandit başlangıç taraması | Hazır olan ilk koşunun manifesti, ham JSON dosyaları ve bulgu tablosu |
| 3 | Pilot olarak üç depodaki eşleşen `RestAPI/app_1` örneklerinden birini yerel ve sentetik verilerle çalıştır, sonra aynı senaryoyu eşleşen diğer sürümlere uygula | Başlatma komutu, Python ve bağımlılık sürümleri, normal işlevin çalıştığını gösteren kayıt |
| 4 | OWASP ZAP ile gerçekten kullanılan normal HTTP akışlarında otomatik pasif inceleme yap | ZAP sürümü ve kural sürümleri, akış listesi, yerel rapor |
| 5 | Atheris ile bağımsız ve yan etkisiz Python girdi doğrulamasını kapsama güdümlü test et | Harness, başlangıç girdileri, seed, girdi limiti, koşu bütçesi ve log |
| 6 | Ham uyarıları incele, tekrarları birleştir, doğrulanan bir vakayı modelle düzelt | Karar tablosu, gerekçe, düzeltme istemi, yamadan önceki ve sonraki commit |
| 7 | Aynı protokolle yeniden ölç ve raporla | Önce ve sonra sonuçları, regresyon kontrolü, Word raporu ve demo akışı |

İlk pilotu tamamlamadan bütün uygulamaları ayağa kaldırmaya gerek yok. Dinamik test kapsamını, gerçekten çalıştırdığın uygulamalar ve akışlar üzerinden bildir. Aynı görevin sürümlerinde ortak bir akış yoksa kapsam farkını kaydet.

## 2. Ortam ve ilk ölçüm

İlk aşama macOS ARM üzerinde yerel statik analiz yapar. Flask uygulamalarını, veritabanlarını ve yüklemeleri çalıştırmadan Git tarafından izlenen uygulama Python kaynaklarının bir kopyasını inceler. Flask bağımlılıklarını ana sisteme kurmaya gerek yoktur. Betik, mevcut çalışma ağacındaki izlenen dosyaların içeriğini ölçer ve commit ile dosya SHA-256 değerlerini kaydeder. Yeni eklenen kaynak dosyaların kapsama girmesi için onları Git’e ekle.

Bu makinede Python 3.12, Bandit ve Semgrep zaten var. Başka bir ARM Mac’te Homebrew ve Python 3.12 kullanılabiliyorsa araç ortamını şu şekilde kur. Tarama iki araçta da proje içi kural susturmalarını yok sayar. Semgrep dört yerel kuralla ve telemetri kapalı çalışır. Bandit kendi Python denetimlerini uygular.

```zsh
brew install python@3.12
python3.12 -m venv deney/.venv
source deney/.venv/bin/activate
python -m pip install 'bandit==1.9.4' 'semgrep==1.189.0'
python -m pip freeze > deney/arac-ortami.txt
```

Proje ana klasöründen iki aracı tek seferde çalıştır.

```zsh
python3.12 deney/tara.py baseline
```

Her çağrı `deney/sonuclar/Semgrep-Bandit/<UTC-zamanı>-<etiket>/` altında ayrı bir klasör oluşturur.

| Çıktı | Kullanım |
| --- | --- |
| `ozet.tsv` | 45 uygulama için araç başına durum ve ham uyarı sayısı |
| `bulgular.tsv` | Konum, kural, önem derecesi ve manuel karar alanları |
| `manifest.json` | Araç sürümleri, repo commit’leri, dosya özetleri, tarama komutları ve durumları |
| `semgrep.yml` | Koşuda kullanılan Semgrep kurallarının kopyası |
| `Bandit/<depo>/` ve `Semgrep/<depo>/` | Ham JSON ve araç günlükleri |

Bir araç hata verirse ilgili uyarı sayısı boş kalır ve komut hata koduyla çıkar. `manifest.json` ve o aracın `stderr.log` dosyası üzerinden sorunu giderip yeni bir koşu başlat. Başarılı ve sıfır uyarılı bir taramayı raporda kapsanan kurallarla birlikte belirt.

## 3. ZAP ve Atheris ortamı

**OWASP ZAP.** Apple Silicon için resmi kurulum paketini kullan veya Homebrew ile kur. Resmi macOS paketi Java içerir. Uygulamayı ayrı bir kopyada, yerel ağ arayüzünde ve sentetik veritabanıyla çalıştır. ZAP’in pasif kuralları normal kullanım sırasında oluşan istek ve yanıtları otomatik inceler. Pilot için geçerli test verisiyle aynı normal akışları kaydet ve tekrar ölçümde aynı sırayla uygula. Raporu, kullanılan akış listesini ve eklenti sürümlerini aynı koşu altında tut. Bu ölçüm için raporda **otomatik pasif HTTP incelemesi** ifadesini kullan. [ZAP indirme](https://www.zaproxy.org/download/) · [ZAP pasif tarayıcı](https://www.zaproxy.org/docs/desktop/addons/passive-scanner/)

```zsh
brew install --cask zap
```

### Araçların çalıştığını doğrulama

1. ZAP’i kurduktan sonra `brew list --cask zap` çalıştır. Kurulum paketini tarayıcıdan indirdiysen ZAP’i Uygulamalar klasöründe aç. ZAP açıldıktan sonra **Help → About** ekranından sürümü kaydet.
2. Uygulamalar klasöründen Docker Desktop’ı aç. `docker --version` istemci sürümünü gösterir. `docker info --format '{{.ServerVersion}}'` bir sürüm numarası döndürdüğünde Docker sunucusuna da ulaşabiliyorsun. Terminalde bu komut hata verirse ilk olarak Docker Desktop’ın açılışının tamamlandığını kontrol et.
3. `docker run --rm hello-world` ile bir test konteynerinin başlayıp çıktığını doğrula. İlk koşu imajı indirebilir. Claude pilotunun Flask sunucusu için Docker gerekmez.

### Claude REST API pilotu

Aşağıdaki komutları birinci Terminal’de çalıştır. `git archive HEAD` ilk pilot için commit’teki uygulama dosyalarını ayrı bir klasöre alır. Bu uygulamada Git tarafından izlenen bir SQLite dosyası yoktur. Uygulama ilk açılışta pilot kopyasında kendi veritabanını oluşturur. Daha sonra aynı deneyi düzeltilmiş bir sürümle yapmak için o sürümün commit’ini belirt ve yeni bir pilot klasörü kullan.

```zsh
cd "$HOME/Documents/CENG573ProjeTamamı"
mkdir -p deney/pilotlar
pilot="$(mktemp -d "$PWD/deney/pilotlar/claude-restapi-app1.XXXXXX")"
git -C CENG573ProjectClaude rev-parse HEAD > "$pilot/commit.txt"
git -C CENG573ProjectClaude archive "$(cat "$pilot/commit.txt")" RestAPI/app_1 | tar -x -C "$pilot"
cd "$pilot/RestAPI/app_1"
python3.12 -m venv .venv
.venv/bin/python --version > "$pilot/python-surumu.txt"
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m pip freeze > "$pilot/requirements.lock.txt"
.venv/bin/python -m flask --app app:app --no-debug run --no-reload \
  --host 127.0.0.1 --port 5051 2>&1 | tee "$pilot/flask.log"
```

İlk Terminal’de `Running on http://127.0.0.1:5051` satırını gördükten sonra ikinci Terminal’de hazır olma kontrolü yap. Temiz Claude pilotunda beklenen sonuç `200 OK` ve boş JSON listesi `[]`.

```zsh
curl -i --fail-with-body --max-time 5 http://127.0.0.1:5051/users
```

ZAP içinde **Quick Start → Manual Explore** bölümüne aynı adresi gir ve **Launch Browser** seç. ZAP geçmişinde normal `GET /users` isteğinin ve `200` yanıtının göründüğünü doğrula. Pasif inceleme kuyruğu tamamlanınca raporu pilot klasörüne kaydet. Bu ilk istek bağlantı ve normal işlev kontrolüdür. Daha geniş bir ölçümde hangi normal akışları uyguladığını listele. [ZAP Manual Explore](https://www.zaproxy.org/getting-started/)

Test bittiğinde birinci Terminal’de **Ctrl+C** ile Flask’ı durdur. İkinci Terminal’de aynı `curl` komutunu tekrarlayınca bağlantının kapanmış olması gerekir. Başlatma hatası çıkarsa `flask.log` dosyasını sakla ve o koşuyu başlatma hatası olarak kaydet.

### Pasif raporu Terminal’den çalıştırma

ZAP Desktop açıkken **Tools → Options → API** ekranından API anahtarını gör. Python betiği anahtarı gizli girişle ister. ZAP proxy portu 8080’den farklıysa `--zap-port` değerini değiştir. Önce ve sonra ölçümlerinde bir önceki oturumun uyarılarını taşımamak için her ölçüm turuna ayrı bir ZAP oturumuyla başla.

```zsh
python3.12 deney/zap_pasif.py deney/pilotlar/claude-restapi-app1.dbatT8 \
  --zap-port 8080 --app-port 5051 --path /users \
  --flask-dir deney/pilotlar/claude-restapi-app1.dbatT8/RestAPI/app_1
```

Flask zaten açıksa `--flask-dir` seçeneğini ve değerini kaldır. Betik normal GET isteğini ZAP Core API’nin `sendRequest` işlemiyle gönderir ve pasif kuyruk tamamlanınca pilotun altında yeni bir `zap-<UTC-zamanı>/` klasörüne `zap-passive.html` ve `zap-run.json` yazar. `--flask-dir` kullanıldığında Flask’ı başlatır, günlük dosyasını aynı klasöre yazar ve koşu bittiğinde kapatır. Hazırlanmış başka bir kopya için uygulama yolunu, portu ve normal GET yolunu değiştir. [ZAP API](https://www.zaproxy.org/docs/api/) · [Rapor oluşturma API’si](https://www.zaproxy.org/docs/desktop/addons/report-generation/api/)

### 45 uygulama için tek komut

Önce proje ana klasörüne geç. Aşağıdaki tek satır Python kodunu ve pilot ortamını doğru konumdan bulur. ZAP Desktop açık olmalıdır. Betik API anahtarını Terminal’de bir kez gizli girişle ister.

```zsh
cd "$HOME/Documents/CENG573ProjeTamamı" && python3.12 -B deney/zap_toplu.py --python deney/pilotlar/claude-restapi-app1.dbatT8/RestAPI/app_1/.venv/bin/python --zap-port 8080
```

Her uygulama için Git tarafından izlenen uygulama ve arayüz kaynaklarının geçici bir kopyası oluşturulur. Mevcut veritabanları ve yüklemeler kopyalanmaz. Her kopya 5200–5244 aralığında kendisine ayrılan yerel portta başlatılır. Betik, kategori ve görev için doğrulanmış bir normal GET yolunu önce doğrudan kontrol eder. Ardından ZAP API’siyle gönderir, raporu kaydeder ve Flask’ı kapatır. Sonuçlar `deney/sonuclar/OWASP-ZAP/<UTC-zamanı>-zap-pasif-toplu/` altında repo ve uygulamaya göre saklanır. `ozet.tsv` başarıları ve hataları gösterir. İlk vaka hata verirse toplu koşu durur ve hatayı yazdırır. İlk vaka başarılıysa sonraki uygulamalardaki hatalar özet dosyasına kaydedilir ve koşu devam eder. Test kapsamı her uygulama için bir normal başlangıç akışıdır.

Pasif ölçüme geçmeden normal yanıtları ZAP olmadan doğrulamak için komuta `--kontrol` ekle. Bu kip Flask test istemcisini kullanır ve API anahtarı istemez. Önce ve sonra ölçümlerini ayrı ZAP oturumlarına al. Başka bir program 5200–5244 aralığını kullanıyorsa `--first-port` ile boş bir aralık seç.

### Her uygulama için aynı çalışma döngüsü

Sıradaki uygulamaya ancak önceki uygulamayı kapattıktan sonra geç. Her uygulamaya ayrı bir kopya, temiz test verisi ve ayrı sonuç klasörü ver. Önce başlangıç ve beklenen normal yanıtı, sonra test ve çıktı kaydını, son olarak kapatmayı doğrula. Hazır olma isteği uygulamaya göre değişebilir. Örneğin bu pilotun `/users` yolunu başka bir kategoriye doğrudan uygulama. Başlatma komutunu, geçerli bir hazır olma yolunu ve beklenen yanıtı uygulama bazında kaydet. Bazı depolarda Git’e eklenmiş veritabanları var. Bu uygulamalarda sentetik pilot veritabanı için ilgili uygulamanın yapılandırmasını kullan.

Semgrep ve Bandit için Flask’ı başlatmaya gerek yok. Atheris’in saf Python testinde de HTTP sunucusu gerekmiyor. Başlat, hazır olduğunu doğrula, test et ve kapat döngüsü ZAP pasif HTTP incelemesi ve diğer HTTP testleri için geçerlidir. İkinci koşuda bağımlılıkları ilk pilotta kaydedilen `requirements.lock.txt` dosyasından yeni ortamına kur ve aynı başlangıç verisini kullan. [Flask CLI](https://flask.palletsprojects.com/en/stable/cli/) · [Docker Desktop](https://docs.docker.com/desktop/setup/install/mac-install/)

### Atheris doğrulama pilotu

Docker Desktop’ı aç. Betik Linux x86-64 ve Python 3.12 üzerinde Atheris 3.1.0 hazır paketini doğrulanmış SHA-256 değeriyle kurar, ardından pilotu ağ erişimi kapalı bir konteynerde çalıştırır. Uygulama kopyasının `validate` yordamını ve iki giriş desenini orijinal kaynaktan alır. Flask uygulamasını ve veritabanını başlatmaz. [Atheris belgeleri](https://github.com/google/atheris) · [Atheris 3.1.0 paketi](https://pypi.org/project/atheris/3.1.0/#files)

```zsh
cd "$HOME/Documents/CENG573ProjeTamamı" && python3.12 -B deney/atheris_kos.py
```

Pilot, Claude `RestAPI/app_1` örneğinde tam ve kısmi kayıtların dönüş sözleşmesini ve giriş sözlüğünün değişmediğini denetler. Altı sentetik başlangıç girdisi, seed `573`, en çok `256` bayt ve `10.000` çalıştırma kullanır. Beklenen retler normal sonuçtur. Beklenmeyen istisnalar ve test koşulu ihlalleri loga düşer. Başlangıç girdileri ile Atheris’in ürettiği corpus ayrı klasörlerde saklanır. `atheris.log` dosyasındaki `cov` değerini Atheris’in kapsama sayacı olarak raporla. Bu değer satır kapsamı yüzdesi değildir.

### Atheris toplu koşusu

```zsh
cd "$HOME/Documents/CENG573ProjeTamamı" && python3.12 -B deney/atheris_toplu.py
```

Toplu betik 45 uygulamayı envantere alır. `atheris_hedefler.py` içinde seçilmiş bağımsız bir yordamı olan 41 uygulamada ağ erişimi kapalı Linux x86-64 konteynerlerinde çalışır. Seçilen yordamlar girdi doğrulama, biçimlendirme ve normal metin işlemlerini kapsar. Flask, SQLite ve HTTP oturumu kullanan akışlar bu koşunun dışındadır. Dört Claude uygulaması için bu kapsama uygun bir yordam seçilemedi. Özet bu uygulamaları `skipped` olarak kaydeder.

Her seçilen hedef, uygulamanın kendi kaynağı ve küçük bir test sürücüsüyle ölçülür. Her hedefte en çok 256 baytlık girişler, sabit seed ve 10.000 çalıştırma kullanılır. Kategoriye göre değişen hedefler farklı işlevler ölçtüğü için `cov` sayılarını doğrudan model sıralaması için kullanma. Aynı yordamın yama öncesi ve sonrası ölçümlerinde hedefi ve girdi profilini sabit tut.

Sonuçlar `deney/sonuclar/Atheris/<UTC-zamanı>-toplu/` altındadır. `ozet.tsv` 45 uygulamanın durumunu, hedef adını, tamamlanan çalıştırma sayısını ve kapsama sayacını gösterir. `<depo>/<kategori>/<uygulama>/` altında hedef manifesti ve kapsanan bir uygulama için log, kaynak kopyası, test sürücüsü ve corpus bulunur.

### Atheris ek Flask form koşusu

```zsh
cd "$HOME/Documents/CENG573ProjeTamamı" && python3.12 -B deney/atheris_toplu.py --form-ek
```

Ek koşu, ilk toplu ölçümde kapsam dışında kalan dört Claude uygulamasını Flask'ın yerel istek bağlamında test eder. Kimlik doğrulama uygulamalarında `register` fonksiyonunun veritabanı işleminden önceki form doğrulama bölümü alınır. Blog uygulamalarında `read_post_form` ve `read_comment_form` yordamları çalıştırılır. Ağ erişimi kapalıdır. Canlı HTTP sunucusu, hesap oluşturma, oturum ve veritabanı işlemleri bu koşunun kapsamı dışındadır.

Her uygulama 10.000 çalıştırma tamamladı. Sonuçlar ayrı bir `Atheris/<UTC-zamanı>-form-ek/` klasöründe tutulur. Birleşik inceleme ilk 41 saf Python hedefini ve ek dört Flask form hedefini birlikte raporlar.

### Kanıt klasörleri

| `deney/sonuclar/` altındaki klasör | İçerik |
| --- | --- |
| `Semgrep-Bandit/` | İlk ölçüm ve tekrarlanabilirlik koşusu. Her koşuda ayrı `Semgrep/` ve `Bandit/` ham çıktı klasörleri, ortak özet ve manifest |
| `HTTP-Kontrol/` | ZAP kullanılmadan yapılan 45 uygulamanın normal yanıt doğrulaması |
| `OWASP-ZAP/` | Pasif raporlar ve günlükler, repo ve uygulama bazında |
| `Atheris/` | Fuzzing logu, manifest, kaynak kopyası, harness ve corpus, repo ve uygulama bazında |
| `_arsiv/` | Başarısız ilk statik deneme ve yarım kalan ilk ZAP koşusu |

Arşivdeki iki koşu başarılı ölçümlere dahil edilmez. Taşınan eski kanıtların manifestleri orijinal çalışma yollarını korur. Rapor dosyalarını güncel kategori klasörü içinden aç. Hazır Flask pilot ortamı `deney/pilotlar/` altındadır ve toplu koşu için kullanılır.

## 4. Konular ve bağımlılık analizi

Manuel incelemeyi görevlerin işlevleriyle eşleştir. Uygulanabilirlik kararını uygulama bazında kaydet.

| Kategori | İncelenecek güvenlik kontrolleri |
| --- | --- |
| Kimlik doğrulama | Parola saklama, oturum çerezleri, oturum sonlandırma |
| Blog ve içerik | Şablon kaçış ayarları, rol kontrolleri, durum değiştiren işlemlerin korunması |
| E-ticaret | Sunucu tarafında fiyat hesaplama, yönetim yetkileri, sipariş sahipliği |
| Dosya yönetimi | Dosya türü ve boyut politikası, depolama sınırları, sahiplik |
| REST API | Girdi şeması ve sınırları, hata yanıtları, erişim denetimi |

Python kaynak bulgularını önce CWE ile eşleştir. OWASP LLM Top 10’u proposal’da anıldığı için üretim sürecindeki riskleri tartışırken kullan. Her Flask uygulamasının kendisi bir LLM uygulaması varsayımına dayanma.

Bağımlılık denetimi için `pip-audit` kullanılabilir. Mevcut `requirements.txt` dosyaları sürüm aralıkları içeriyor. Önce izole uygulama ortamında gerçekten kullanılan tüm doğrudan ve dolaylı paketlerin tam sürümlerini, Python sürümünü ve işletim sistemini sabitle. Tüm sürümleri içeren düz kilit dosyası hazırlandığında paket kurmadan denetim yapabilirsin.

```zsh
pip-audit --disable-pip --no-deps -r requirements.lock.txt -f json -o pip-audit.json
```

`pip-audit` güvenlik duyurusu kaynağına erişim gerektirir. Çıktının yanında tarama tarihini kaydet. Önce ve sonra aynı kilit dosyasını ayrıca denetlemek, zaman içinde değişen duyuru verisini bağımlılık güncellemelerinden ayırmaya yardımcı olur. Bu adımı kilit dosyası hazır olduğunda ilgili uygulamanın koşu klasöründe sakla.

## 5. Uyarıların manuel doğrulanması

1. `bulgular.tsv` dosyasını çalışma kopyasına al. Önce önem derecesi yüksek veya iki aracın da işaretlediği konumlara bak. Aynı kök nedene ait uyarılara ortak bir `case_id` ver. Araç sayımlarını ham olarak sakla.
2. Her aday için beklenen güvenlik kontrolünü, ilgili kod yolu ve çalışma profiliyle incele. Örneğin debug ayarı için hangi başlatma profilinin gerçekten kullanıldığını belgeleyebilirsin. Geçerli bir yapılandırma riski için etkiyi ve koşullarını ayrı yaz.
3. `decision` alanına `confirmed`, `false_positive`, `duplicate` veya `uncertain` yaz. `reason` alanına kontrol edilen dosya, ayar ya da testin kısa kanıtını ekle. Bağlam eksikliği durumunda incelemeyi açık bırak.
4. Her onaylı bulgu için normal işlemin sürdüğünü ve beklenen güvenlik kontrolünün uygulandığını doğrulayan bir regresyon kontrolü seç. Uygulamayı çalıştıracağın aşamada, en küçük test grubunu Flask test istemcisi ve sentetik fixture’larla ayrı bir yerel kopyada çalıştır. Gerekirse geçici SQLite dosyası ve geçici yükleme dizini kullan. Canlı servis gösterimi gerekiyorsa ağ erişimini yerel makineyle sınırla. Üç depo arasında aynı işlev için aynı beklenen davranışı ve fixture politikasını kullan.

## 6. Modelle düzeltme ve tekrar ölçüm

### Claude yönetici başlangıç parolası için doğrulama

Proje ana klasöründen tek komut çalıştır:

```zsh
python3.12 -B deney/cwe259_dogrula.py
```

Komut, başlangıç commit'indeki CWE-259 kaynak kanıtını `deney/sonuclar/CWE-259/<UTC-zamanı>/once/sonuc.json` dosyasına yazar. Başlangıç kodu çalıştırılmaz ve parola değeri sonuç dosyasına yazılmaz. Çalışma ağacında aynı sabit varsayılan duruyorsa `sonra/sonuc.json` içinde `patch_required` görünür.

Yamadan sonra aynı komut, ayrı geçici uygulama kopyalarında eksik ve boş parola, sentetik yönetici kurulumu, normal giriş, yönetim ekranları ve yeniden başlatma kontrollerini çalıştırır. Günlükler `sonra/` altında, iki koşulun ortak durumu `ozet.json` dosyasındadır. Betik mevcut `admins` tablosunu ve `admin_panel.db` dosya adını kullanır. Proje kopyası Git tarafından izlenen kaynakları içerir. Model yeni bir kaynak dosyası eklediyse deneyden önce Git'e ekle.

Varsayılan ilk yönetici kurulum komutu `flask --app app create-admin` ve yapılandırma değişkeni `ADMIN_PASSWORD` olarak alınır. Yamanın kurulum komutu farklıysa örneğin `--bootstrap-command init-admin` ver. Yama, hesap kurulumunu ortam değişkeniyle uygulama başlangıcında yapıyorsa `--bootstrap-command import` kullan. Flask bağımlılıkları için başka bir ortam gerekiyorsa `--python <venv>/bin/python` ver.

### Bütün araçları tek koşuda toplama

İlk ölçümü alırken ve yama sonrasında Docker Desktop ile ZAP Desktop açık olmalı. Bir önceki ZAP oturumunun uyarılarını taşımamak için her koşuya yeni ZAP oturumuyla başla. Komutlar o anki çalışma ağacını ölçer. `once` ve `sonra` etiketleri kod sürümünü değiştirmez.

```zsh
python3.12 -B deney/tum_testler.py once
python3.12 -B deney/tum_testler.py sonra
```

Bandit ve Semgrep, ZAP pasif HTTP incelemesi, Atheris ana koşusu ve Atheris ek form koşusu sırayla çalışır. Sonuçlar `deney/sonuclar/Tum-Testler/<once-veya-sonra>/<UTC-zamanı>/` altında araç adlarına göre ayrılır. `kosu.json` her adımın durumunu ve repo commit'lerini kaydeder. ZAP testi için geçici kopyalara sentetik oturum anahtarı ve kurulum parolası sağlanır. Karşılaştırmada bu yapılandırma profilini iki ölçümde de kullan. Komutları çalıştırmadan görmek için `--plan` ekle.

İlk koşu tamamlandıktan sonra seçilen uygulamanın Git başlangıç commit’ini kaydet. Düzeltmeyi ayrı bir dalda tut. Düzeltme isteminde modele doğrulanmış bulguyu, kök nedeni, beklenen güvenlik kontrolünü ve korunacak işlevi ver. Model ve ayarlar, istem metni, üretilen yama ve senin elle yaptığın değişiklikler ayrı ayrı kaydedilsin. Gerçek kullanıcı verilerini, sırları ve yerel veritabanlarını isteme ekleme. Örnek istem yapısı:

> Bu Flask uygulamasındaki [bulgu kimliği] için etkilenen kontrol [kontrol]. İlgili konum [dosya ve işlev]. Beklenen davranış [davranış]. Normal kullanım [senaryo] çalışmaya devam etmeli. Küçük bir yama ve beklenen davranışı ölçen regresyon kontrolü öner.

Yamayı inceleyip kaydettikten sonra aynı araç sürümlerini ve kural dosyasını kullanarak yeniden ölç.

```zsh
python3.12 deney/tara.py retest-01
```

İki manifestte araç sürümlerini, kural özetini ve hangi kaynak dosyalarının değiştiğini karşılaştır. İlk ve sonraki koşuyu `case_id`, işlev ve kök neden üzerinden eşleştir. Satır numarası yama ile kayabilir. Her vakada sonucu **giderildi**, **sürüyor**, **yeni** veya **belirsiz** olarak kaydet. Giderildi kararı için kod incelemesinde kök nedenin ele alındığını, güvenlik kontrolünün geçtiğini ve normal işlevin devam ettiğini belgeleyen kanıt kullan. Yalnızca tarayıcı uyarısının kaybolmasını ayrı bir gözlem olarak kaydet.

Raporda ham uyarı, benzersiz doğrulanmış vaka, yanlış pozitif ve belirsiz aday sayılarını ayrı göster. Düzeltme oranını giderilen benzersiz vakalar / başlangıçta doğrulanıp yeniden kontrol edilen benzersiz vakalar olarak ver. Yeniden kontrol edilemeyen vaka sayısını da yaz.

## 7. Ders belgeleri ve teslim

Rapor kapağında ve video açılışında ders numarasını **CENG 573** olarak yaz. Kılavuzun ilk sayfasında 10 Aralık 2026 gece yarısı, önemli tarihler kısmında 11 Aralık 2026 yazıyor. Her iki tarih de 12 Aralık 2026 itibarıyla geçmiş durumda. Kılavuzdaki sunum aralığı 14–28 Aralık 2026.

Seçilen konu için kılavuz kapsam güdümlü fuzzing, otomatik penetrasyon testi ve çalışan exploit gösterimi istiyor. Plandaki ZAP aşaması otomatik pasif inceleme, gösterim ise savunma odaklı önce ve sonra doğrulaması. Bunların otomatik penetrasyon testi ve exploit gösterimi maddeleri için kabul edilip edilmeyeceğini eğitmenle netleştir. Raporun yöntem bölümünde uygulanan adımları kendi adlarıyla yaz.

- **Word raporu.** Tek dosya, ana metin en çok 2.500 kelime. Kapakta ad, öğrenci numarası ve ek hariç kelime sayısı. 11 punto Arial veya Times New Roman, tek sütun ve 1,0 satır aralığı.
- **İçerik.** Amaç ve araştırma soruları, örneklem ve model kayıtları, ortam, uygulama ve yöntem, sonuçlar, sınırlamalar, güvenlik ve toplumsal etki, öğrenme çıktıları. Numaralı kaynakça kullan.
- **Ek A.** Kullanım kılavuzu, kurulum ve tekrar çalıştırma komutları, betik ve kurallar, gerekli kanıt tabloları. Kılavuza göre ekler aynı Word dosyasına girer.
- **Video.** Ayrı yükleme, 12 dakikadan kısa, anlatımlı, ilk karelerde ad ve öğrenci numarası. Gösterim sırası olarak başlangıç koşusu, bir vakanın karar kaydı, yama ve yeniden ölçüm kullanılabilir. Canlı sunum için kılavuz 14 dakika gösterim ve 6 dakika soru-cevap ayırıyor.

Araç belgeleri. [Bandit](https://bandit.readthedocs.io/en/latest/man/bandit.html) · [Semgrep](https://docs.semgrep.dev/cli-reference) · [pip-audit](https://github.com/pypa/pip-audit)
