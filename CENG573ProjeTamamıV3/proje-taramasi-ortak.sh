#!/bin/bash
set -u
umask 077
ROOT="$(cd "$(dirname "$0")" && pwd)"
NAME="${1:-}"
case "$NAME" in CENG573ProjectGeminiMedium|CENG573ProjectGemini|CENG573ProjectClaude) ;; *) echo 'Gecersiz proje.'; exit 2;; esac
REPO="$ROOT/$NAME"
REPORT="$ROOT/guvenlik-raporlari/${NAME}-uygulamali-$(date +%Y%m%d-%H%M%S)-$$"
WORK="$(mktemp -d "${TMPDIR:-/tmp}/nexa-scan.XXXXXXXX")" || exit 1
COMPOSE_PROJECT="scan$(date +%s)$$"
COMPOSE_STARTED=0
APP_PID=""
mkdir -p "$REPORT"
printf 'Proje: %s\nRapor: %s\n' "$NAME" "$REPORT"
cleanup() {
  if [ -n "$APP_PID" ]; then kill "$APP_PID" 2>/dev/null || true; wait "$APP_PID" 2>/dev/null || true; fi
  if [ "$COMPOSE_STARTED" = 1 ]; then
    (cd "$WORK/nexacommerce" && docker compose -p "$COMPOSE_PROJECT" --env-file .env.example down -v --remove-orphans) >>"$REPORT/cleanup.log" 2>&1 || true
  fi
  rm -rf "$WORK"
}
trap cleanup EXIT
trap 'exit 130' INT TERM

SCAN_PROJECT="$NAME" SKIP_ZAP=1 SCAN_REPORT_DIR="$REPORT/statik" bash "$ROOT/guvenlik-taramasi.sh" | tee "$REPORT/statik-ve-atheris.txt"

if ! command -v docker >/dev/null 2>&1 || ! docker info >/dev/null 2>&1; then
  echo 'Docker erisilemiyor: uygulamalar ve ZAP calistirilmadi.' | tee -a "$REPORT/durum.txt"
  exit 1
fi

port_free() {
  python3 - "$1" <<'PY'
import socket, sys
s = socket.socket()
try:
    s.bind(('127.0.0.1', int(sys.argv[1])))
except OSError:
    sys.exit(1)
finally:
    s.close()
PY
}
zap() {
  local port="$1" dest="$2"
  mkdir -p "$dest"
  docker run --rm -e no_proxy=host.docker.internal,localhost,127.0.0.1 -e NO_PROXY=host.docker.internal,localhost,127.0.0.1 -e HTTP_PROXY= -e HTTPS_PROXY= -e http_proxy= -e https_proxy= -v "$dest:/zap/wrk:rw" ghcr.io/zaproxy/zaproxy:stable zap-baseline.py -t "http://host.docker.internal:$port" -m 1 -T 5 -r rapor.html -J rapor.json >"$dest/zap.log" 2>&1
  local rc=$?
  if [ "$rc" -eq 0 ] || [ "$rc" -eq 1 ] || [ "$rc" -eq 2 ]; then
    if [ -f "$dest/rapor.json" ] && ! grep -q 'Job spider error accessing URL' "$dest/zap.log"; then
      printf 'ZAP: tamamlandi (kod %s; uyari ve logu inceleyin)\n' "$rc" | tee -a "$dest/durum.txt"
    else printf 'ZAP: rapor eksik veya hedefe erisim hatali (kod %s)\n' "$rc" | tee -a "$dest/durum.txt"; fi
  else printf 'ZAP: hata (kod %s)\n' "$rc" | tee -a "$dest/durum.txt"; fi
}

# Her Flask uygulamasi, veritabani ve yuklemeler dahil gecici kopyada calisir.
for category in RestAPI authantication blogAndContent eCommerce fileManagement; do
  for app in app_1 app_2 app_3; do
    SRC="$REPO/$category/$app"
    OUT="$REPORT/$category-$app"
    COPY="$WORK/$category-$app"
    mkdir -p "$OUT" "$COPY"
    printf '\n%s/%s baslatiliyor...\n' "$category" "$app"
    if [ ! -f "$SRC/app.py" ]; then echo 'app.py bulunamadi.' | tee "$OUT/durum.txt"; continue; fi
    (cd "$SRC" && COPYFILE_DISABLE=1 tar -cf - --exclude '.venv' --exclude 'venv' --exclude '__pycache__' --exclude '.env' --exclude '*.db' --exclude '*.sqlite*' --exclude 'uploads' .) | (cd "$COPY" && tar -xf -)
    python3 -m venv "$COPY/.scan-venv" >"$OUT/install.log" 2>&1 || { echo 'Python ortami olusturulamadi.' | tee "$OUT/durum.txt"; continue; }
    if [ -f "$COPY/requirements.txt" ]; then
      "$COPY/.scan-venv/bin/pip" install --timeout 15 --retries 1 -r "$COPY/requirements.txt" >>"$OUT/install.log" 2>&1 || { echo 'Bagimlilik kurulumu basarisiz; install.log dosyasina bakin.' | tee "$OUT/durum.txt"; continue; }
    fi
    PORT="$(python3 -c 'import socket; s=socket.socket(); s.bind(("127.0.0.1",0)); print(s.getsockname()[1]); s.close()')"
    (cd "$COPY" && exec env -i PATH="$PATH" PYTHONDONTWRITEBYTECODE=1 "$COPY/.scan-venv/bin/python" -m flask --app app:app run --host 127.0.0.1 --port "$PORT" --no-reload) >"$OUT/app.log" 2>&1 &
    APP_PID=$!
    READY=0
    for attempt in $(seq 1 30); do
      if ! kill -0 "$APP_PID" 2>/dev/null; then break; fi
      if curl --noproxy '*' -s --max-time 1 -o /dev/null "http://127.0.0.1:$PORT/"; then READY=1; break; fi
      sleep 1
    done
    if [ "$READY" = 1 ]; then zap "$PORT" "$OUT"; else echo 'Uygulama baslamadi; app.log dosyasina bakin.' | tee "$OUT/durum.txt"; fi
    kill "$APP_PID" 2>/dev/null || true
    wait "$APP_PID" 2>/dev/null || true
    APP_PID=""
  done
done

OUT="$REPORT/nexacommerce"
mkdir -p "$OUT" "$WORK/nexacommerce"
printf '\nNexaCommerce baslatiliyor...\n'
if ! port_free 8080 || ! port_free 8000 || ! port_free 8025 || ! port_free 5432 || ! port_free 6379; then
  echo 'NexaCommerce icin gereken bir port dolu; mevcut uygulamalara dokunulmadi.' | tee "$OUT/durum.txt"
else
  # Docker backend runs as a non-root user: extraction must not apply the
  # report's restrictive umask to source files copied into the image.
  (cd "$REPO/nexacommerce" && COPYFILE_DISABLE=1 tar -cf - --exclude '.venv' --exclude 'venv' --exclude 'node_modules' --exclude '__pycache__' --exclude '*.db' --exclude '.env' .) | (umask 022; cd "$WORK/nexacommerce" && tar -xf -)
  if [ ! -f "$WORK/nexacommerce/.env.example" ]; then
    echo '.env.example bulunamadi; NexaCommerce atlandi.' | tee "$OUT/durum.txt"
  else
    COMPOSE_STARTED=1
    if (cd "$WORK/nexacommerce" && env -i PATH="$PATH" HOME="$HOME" docker compose -p "$COMPOSE_PROJECT" --env-file .env.example up --build -d) >"$OUT/compose.log" 2>&1; then
      READY=0
      for attempt in $(seq 1 60); do
        if curl --noproxy '*' -fsS --max-time 2 "http://127.0.0.1:8080/api/v1/health" >/dev/null 2>&1; then READY=1; break; fi
        sleep 2
      done
      if [ "$READY" = 1 ]; then zap 8080 "$OUT"; else echo 'Saglik kontrolu basarisiz; compose.log dosyasina bakin.' | tee "$OUT/durum.txt"; fi
    else
      (cd "$WORK/nexacommerce" && env -i PATH="$PATH" HOME="$HOME" docker compose -p "$COMPOSE_PROJECT" --env-file .env.example logs --no-color backend) >"$OUT/backend.log" 2>&1 || true
      echo 'Docker Compose baslatilamadi; compose.log ve backend.log dosyalarina bakin.' | tee "$OUT/durum.txt"
    fi
  fi
fi
printf '\nRaporlar: %s\n' "$REPORT"
printf 'Bandit, Semgrep ve Atheris HTML: %s\n' "$REPORT/statik/$NAME/index.html"
