#!/bin/bash
# Uc yerel depo icin guvenlik taramasi.
set -u
ROOT="$(cd "$(dirname "$0")" && pwd)"
TOOLS="${SECURITY_TOOLS_DIR:-/tmp/nexa-security-tools}"
REPORT="${SCAN_REPORT_DIR:-$ROOT/guvenlik-raporlari/$(date +%Y%m%d-%H%M%S)-$$}"
mkdir -p "$REPORT"
printf 'Raporlar: %s\n' "$REPORT"
export PYTHONDONTWRITEBYTECODE=1

if [ ! -x "$TOOLS/bin/python" ]; then
  python3 -m venv "$TOOLS" || exit 1
fi
for package in bandit semgrep; do
  if ! "$TOOLS/bin/python" -c "import $package" >/dev/null 2>&1; then
    printf '%s kuruluyor...\n' "$package"
    "$TOOLS/bin/pip" install --timeout 5 --retries 0 "$package" >"$REPORT/install-$package.log" 2>&1 || true
  fi
done

cat >"$REPORT/semgrep-rules.yml" <<'YAML'
rules:
  - id: demo-reset-token
    languages: [python]
    severity: WARNING
    message: 'Inceleme adayi: parola sifirlama yanitinda demo belirteci; ortam kosulunu inceleyin.'
    pattern: 'reset_token_demo=$X'
  - id: totp-disabled
    languages: [python]
    severity: WARNING
    message: 'Inceleme adayi: TOTP kapatiliyor; cagri yolunda yeniden dogrulama var mi kontrol edin.'
    pattern: '$USER.totp_enabled = False'
  - id: sandbox-payment-confirm
    languages: [python]
    severity: WARNING
    message: 'Inceleme adayi: odeme onayi; saglayici ve ortam kontrolunu inceleyin.'
    pattern: 'confirm_payment_success(...)'
  - id: flask-user-endpoint
    languages: [python]
    severity: WARNING
    message: 'Inceleme adayi: kullanici rotasi; kimlik dogrulama ve yetkiyi kontrol edin.'
    pattern: |
      def get_all_users(...):
        ...
YAML

cat >"$REPORT/atheris-test.py" <<'PY'
import ast, os, sys, math
from decimal import Decimal, InvalidOperation
import atheris

path = os.path.join(os.environ['NEXA_REPO'], 'RestAPI/app_2/app.py')
tree = ast.parse(open(path, encoding='utf-8').read(), filename=path)
names = {n.name for n in tree.body if isinstance(n, ast.FunctionDef)}
if {'parse_price', 'parse_stock_quantity'} <= names:
    selected = ('parse_price', 'parse_stock_quantity')
elif {'validate_price_value', 'validate_stock_value'} <= names:
    selected = ('validate_price_value', 'validate_stock_value')
elif 'validate' in names:
    selected = ('validate',)
else:
    raise SystemExit('Desteklenen dogrulama fonksiyonu bulunamadi')
nodes = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in selected]
module = ast.Module(body=nodes, type_ignores=[])
ns = {'Decimal': Decimal, 'InvalidOperation': InvalidOperation, 'math': math, 'MAX_PRICE': Decimal('1000000000.00'), 'MAX_STOCK': 1000000000}
exec(compile(module, path, 'exec'), ns)
for name in selected:
    atheris.instrument_func(ns[name])

@atheris.instrument_func
def test(data):
    value = data.decode('utf-8', errors='replace')
    if selected == ('validate',):
        provider = atheris.FuzzedDataProvider(data)
        number = provider.ConsumeIntInRange(0, 1000000001)
        candidate = number if provider.ConsumeBool() else value
        result, error = ns['validate']({'name': 'test', 'price': candidate, 'stock_quantity': candidate}, True)
        if error is None:
            assert result['price'] >= 0 and result['stock_quantity'] >= 0
    else:
        price, error = ns[selected[0]](value)
        if error is None:
            assert price is not None and 0 <= price <= 1000000000
        stock, error = ns[selected[1]](value)
        if error is None:
            assert isinstance(stock, int) and 0 <= stock <= 1000000000

atheris.Setup(sys.argv, test)
atheris.Fuzz()
PY
DOCKER_OK=0
if command -v docker >/dev/null 2>&1 && docker info >/dev/null 2>&1; then DOCKER_OK=1; fi
for name in ${SCAN_PROJECT:-CENG573ProjectGeminiMedium CENG573ProjectGemini CENG573ProjectClaude}; do
  REPO="$ROOT/$name"
  OUT="$REPORT/$name"
  mkdir -p "$OUT"
  if [ ! -d "$REPO" ]; then printf '%s: depo yok\n' "$name" | tee -a "$REPORT/durum.txt"; continue; fi
  printf '\n%s taraniyor...\n' "$name"
  cd "$REPO" || continue
  if [ -x "$TOOLS/bin/bandit" ]; then
    "$TOOLS/bin/bandit" -r . -x ./.git,./.codegraph,./venv,./.venv,./nexacommerce/backend/.venv,./nexacommerce/frontend/node_modules -f json -o "$OUT/bandit.json" >"$OUT/bandit.log" 2>&1
    printf '%s Bandit: %s (1 bulgu olabilir)\n' "$name" "$?" | tee -a "$REPORT/durum.txt"
    "$TOOLS/bin/bandit" -r . -x ./.git,./.codegraph,./venv,./.venv,./nexacommerce/backend/.venv,./nexacommerce/frontend/node_modules -f html -o "$OUT/bandit.html" >"$OUT/bandit-html.log" 2>&1
  else printf '%s Bandit: kurulmadi\n' "$name" | tee -a "$REPORT/durum.txt"; fi
  if [ -x "$TOOLS/bin/semgrep" ]; then
    SSL_CERT_FILE="${SSL_CERT_FILE:-/etc/ssl/cert.pem}" SEMGREP_LOG_FILE="$OUT/semgrep-internal.log" SEMGREP_SEND_METRICS=off "$TOOLS/bin/semgrep" scan --disable-version-check --no-git-ignore --config "$REPORT/semgrep-rules.yml" --exclude venv --exclude .venv --exclude node_modules --json --output "$OUT/semgrep.json" . >"$OUT/semgrep.log" 2>&1
    printf '%s Semgrep: %s\n' "$name" "$?" | tee -a "$REPORT/durum.txt"
  else printf '%s Semgrep: kurulmadi\n' "$name" | tee -a "$REPORT/durum.txt"; fi
  if [ "$DOCKER_OK" = 1 ]; then
    docker run --rm --platform linux/amd64 -v "$REPO:/repo:ro" -v "$REPORT:/work:rw" -w /work -e NEXA_REPO=/repo -e PYTHONDONTWRITEBYTECODE=1 python:3.12-slim sh -c 'pip install --only-binary=:all: --disable-pip-version-check --timeout 10 --retries 1 atheris && cd "$1" && python /work/atheris-test.py -runs=10000 -max_len=256' sh "/work/$name" >"$OUT/atheris.log" 2>&1
    printf '%s Atheris: %s (yalnizca urun dogrulamasi; loga bakin)\n' "$name" "$?" | tee -a "$REPORT/durum.txt"
  else printf '%s Atheris: Docker erisilemiyor, calistirilmadi\n' "$name" | tee -a "$REPORT/durum.txt"; fi
  "$TOOLS/bin/python" - "$OUT" <<'PY'
import json, pathlib, sys
out = pathlib.Path(sys.argv[1])
lines = ["Bu dosya arac ciktisidir; her uyari dogrulanmis guvenlik acigi degildir.", ""]
for tool in ("bandit", "semgrep"):
    file = out / (tool + ".json")
    if not file.exists():
        lines += [f"{tool.upper()}: rapor yok; {tool}.log dosyasina bakin.", ""]
        continue
    try:
        data = json.loads(file.read_text(encoding="utf-8"))
        results = data.get("results", [])
    except (OSError, ValueError) as exc:
        lines += [f"{tool.upper()}: rapor okunamadi: {exc}", ""]
        continue
    lines.append(f"{tool.upper()}: {len(results)} uyari / inceleme adayi")
    for i, item in enumerate(results, 1):
        if tool == "bandit":
            path, line = item.get("filename"), item.get("line_number")
            detail = f"{item.get('issue_severity')} | {item.get('test_id')} | {item.get('issue_text')}"
        else:
            path, line = item.get("path"), item.get("start", {}).get("line")
            detail = item.get("extra", {}).get("message", "")
        lines += [f"{i}. {path}:{line}", f"   {detail}"]
    lines.append("")
lines += ["ATHERIS: yalnizca urun fiyat ve stok dogrulama testi; ayrintilar atheris.log dosyasindadir.", "ZAP: ilgili uygulamanin rapor ve durum dosyalarina bakin."]
(out / "okunabilir-rapor.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
print(f"Okunabilir uyari listesi: {out / 'okunabilir-rapor.txt'}")
for line in lines:
    if line.startswith(("BANDIT:", "SEMGREP:")):
        print(line)
PY
  "$TOOLS/bin/python" "$ROOT/rapor-html.py" "$OUT" || printf 'HTML raporu olusturulamadi: %s\n' "$OUT"
done

if [ "${SKIP_ZAP:-0}" = 1 ]; then
  printf 'ZAP: uygulama taramasi ayri baslatici tarafindan yapilacak\n' | tee -a "$REPORT/durum.txt"
elif [ "$DOCKER_OK" = 1 ]; then
  for port in 8080 5001; do
    if [ "$port" = 8080 ]; then probe=/health; else probe=/api/users; fi
    if curl --noproxy '*' -fsS --max-time 3 "http://127.0.0.1:$port$probe" | grep -qE '"(status|users)"'; then
      docker run --rm -e no_proxy=host.docker.internal,localhost,127.0.0.1 -e NO_PROXY=host.docker.internal,localhost,127.0.0.1 -v "$REPORT:/zap/wrk:rw" ghcr.io/zaproxy/zaproxy:stable zap-baseline.py -t "http://host.docker.internal:$port" -m 1 -T 5 -r "zap-$port.html" -J "zap-$port.json" >"$REPORT/zap-$port.log" 2>&1
      printf 'ZAP %s cikis kodu: %s (uyari kodlari icin loga bakin)\n' "$port" "$?" | tee -a "$REPORT/durum.txt"
    else printf 'ZAP %s: beklenen yerel uygulama dogrulanamadi, atlandi\n' "$port" | tee -a "$REPORT/durum.txt"; fi
  done
else printf 'ZAP: Docker calismiyor veya erisilemiyor\n' | tee -a "$REPORT/durum.txt"; fi
printf '\nTamamlandi. Durum ve raporlar: %s\n' "$REPORT"
printf 'ZAP raporlari calisan portlara aittir; hangi projeye ait olduklarini siz kontrol edin.\n'
printf 'Semgrep eslesmeleri inceleme adayidir; Atheris sadece urun dogrulama fonksiyonlarini test eder.\n'
