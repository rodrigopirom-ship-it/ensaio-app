"""
Busca a escala do Louve App.
Você faz o login no navegador que abre, o script captura o token e busca as músicas.
"""
import json, os, time, urllib.request
from playwright.sync_api import sync_playwright

EMAIL    = "rodrigopirom@gmail.com"
MINISTRY = "65dd35e3619aee0008a19b27"
OUTPUT   = os.path.expanduser("~/Desktop/ensaio_app/escala_domingo.json")
APP_HTML = os.path.expanduser("~/Desktop/ensaio_app/index.html")

def api_get(token, path):
    url = f"https://api.louveapp.com.br{path}"
    req = urllib.request.Request(url, headers={
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "Origin": "https://app.louveapp.com.br",
    })
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return json.loads(r.read())
    except Exception as e:
        print(f"  ❌ {path[:60]}: {e}")
        return None

def parse_songs(raw):
    if not isinstance(raw, list):
        return []
    result = []
    for s in raw:
        if not isinstance(s, dict):
            continue
        inner  = s.get("song") or s.get("music") or s.get("musica") or {}
        name   = (s.get("name") or s.get("title") or inner.get("name") or inner.get("title") or "")
        artist = (s.get("artist") or s.get("artista") or inner.get("artist") or inner.get("artista") or "")
        key    = (s.get("key") or s.get("tom") or s.get("tone") or inner.get("key") or inner.get("tom") or "?")
        order  = s.get("order") or s.get("position") or 0
        if name:
            result.append({
                "order": order, "name": str(name), "artist": str(artist),
                "key": str(key), "originalKey": str(key), "changed": False
            })
    # Ordenar por posição se disponível
    result.sort(key=lambda x: x.get("order") or 0)
    return result

def deep_find_songs(obj, depth=0):
    if depth > 6 or not obj:
        return []
    if isinstance(obj, list):
        r = parse_songs(obj)
        if r: return r
    if isinstance(obj, dict):
        for k in ["songs","musics","musicas","repertoire","repertorio","items","entries","list","data"]:
            if k in obj:
                val = obj[k]
                if isinstance(val, list) and val:
                    r = parse_songs(val)
                    if r: return r
        for v in obj.values():
            r = deep_find_songs(v, depth+1)
            if r: return r
    return []

def run():
    with sync_playwright() as p:
        print("=" * 60)
        print("🎵  ENSAIO APP — Buscar Escala do Louve App")
        print("=" * 60)

        browser = p.chromium.launch(headless=False, slow_mo=100)
        ctx     = browser.new_context()
        page    = ctx.new_page()

        # ── Interceptar token ────────────────────────────────────────────────
        token    = [None]
        captured = {}   # url -> data

        def on_response(resp):
            url = resp.url
            if "api.louveapp.com.br" not in url:
                return
            try:
                body = resp.json()
            except:
                return
            route = url.split("api.louveapp.com.br")[1][:70]
            captured[url] = body

            # Buscar token em qualquer chave
            if not token[0] and isinstance(body, dict):
                def find_tok(d, depth=0):
                    if depth > 4: return None
                    for k, v in d.items():
                        if isinstance(v, str) and len(v) > 30 and k.lower() in (
                            "token","accesstoken","_clienttoken","jwttoken","bearertoken","authtoken","jwt"
                        ):
                            return v
                    for v in d.values():
                        if isinstance(v, dict):
                            r = find_tok(v, depth+1)
                            if r: return r
                    return None
                t = find_tok(body)
                if t:
                    token[0] = t
                    print(f"\n  🔑 Token capturado!")

        page.on("response", on_response)

        # ── Abrir Louve App ──────────────────────────────────────────────────
        print(f"\n🌐 Abrindo navegador...")
        page.goto("https://app.louveapp.com.br", wait_until="domcontentloaded", timeout=30000)

        print("\n" + "─" * 60)
        print("👆 AÇÃO NECESSÁRIA NO NAVEGADOR QUE ABRIU:")
        print(f"   1. Faça login: {EMAIL}")
        print(f"   2. Abra: Minhas Escalas → Culto da Noite (Dom 17/05)")
        print(f"   3. Aguarde a lista de músicas carregar")
        print("─" * 60)
        print("\n⏳ Aguardando você navegar para a escala (máx. 3 min)...")

        # Aguardar até o token ser capturado ou URL mudar para a escala
        deadline = time.time() + 180  # 3 minutos
        last_print = time.time()
        while time.time() < deadline:
            # Checar se token foi capturado e escalas apareceram
            songs_found = any("/schedules/" in url for url in captured)
            if token[0] and songs_found:
                print("  ✅ Dados capturados automaticamente!")
                break
            # Checar URL atual
            try:
                cur = page.url
                if "escal" in cur.lower() or "schedule" in cur.lower():
                    page.wait_for_timeout(3000)  # Espera carregar
                    if token[0]:
                        print("  ✅ Página de escala detectada!")
                        break
            except:
                pass
            if time.time() - last_print > 15:
                elapsed = int(time.time() - deadline + 180)
                print(f"  ⏳ {elapsed}s aguardando... (token: {'✅' if token[0] else '❌'}, apis: {len(captured)})")
                last_print = time.time()
            time.sleep(1)

        page.wait_for_timeout(2000)

        print("\n🔍 Analisando dados capturados...")
        print(f"   Token: {'✅ OK' if token[0] else '❌ não capturado'}")
        print(f"   APIs:  {len(captured)} respostas")

        # ── Tentar extrair token do localStorage se não capturou ─────────────
        if not token[0]:
            try:
                for key in ["token","accessToken","_clientToken","jwt","authToken"]:
                    val = page.evaluate(f"() => localStorage.getItem('{key}') || sessionStorage.getItem('{key}')")
                    if val and len(str(val)) > 20:
                        token[0] = val
                        print(f"  🔑 Token extraído do localStorage ({key})!")
                        break
            except:
                pass

        # ── Tentar extrair músicas das respostas já capturadas ───────────────
        noite, manha = extrair_das_respostas(captured)

        # ── Se tem token, buscar via API ─────────────────────────────────────
        if token[0] and (not noite):
            print("\n📡 Buscando via API com token...")
            noite, manha = buscar_via_api(token[0])

        browser.close()

        # ── Resultado ────────────────────────────────────────────────────────
        print(f"\n{'=' * 60}")
        if noite:
            print(f"🌙 CULTO DA NOITE — {len(noite)} músicas:")
            for i, m in enumerate(noite, 1):
                print(f"  {i:2}. {m['name']} — {m['artist']} [{m['key']}]")
        if manha:
            print(f"\n☀️  CULTO DA MANHÃ — {len(manha)} músicas:")
            for i, m in enumerate(manha, 1):
                print(f"  {i:2}. {m['name']} — {m['artist']} [{m['key']}]")

        if not noite and not manha:
            print("⚠️  Músicas não encontradas nas respostas capturadas.")
            print(f"\nAPIs capturadas ({len(captured)}):")
            for url in list(captured.keys())[:20]:
                print(f"  {url[len('https://api.louveapp.com.br'):][:60]}")

        # ── Salvar e atualizar app ────────────────────────────────────────────
        result = {"noite": noite, "manha": manha}
        with open(OUTPUT, "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
        print(f"\n💾 Dados salvos em: {OUTPUT}")

        # Atualizar o app HTML com os dados embutidos
        if noite or manha:
            update_app(noite, manha)
            print(f"✅ Ensaio App atualizado!")
            print(f"\n🎸 Abra: {APP_HTML}")


def extrair_das_respostas(captured):
    noite, manha = [], []
    for url, data in captured.items():
        songs = deep_find_songs(data)
        if not songs or len(songs) < 2:
            continue
        name = ""
        if isinstance(data, dict):
            name = str(data.get("name") or data.get("title") or "").lower()
        if "manhã" in name or "manha" in name or "09" in name:
            if len(songs) > len(manha): manha = songs
        elif "noite" in name or "19" in name or "night" in name:
            if len(songs) > len(noite): noite = songs
        elif not noite and len(songs) > 2:
            noite = songs
    return noite, manha


def buscar_via_api(token):
    noite, manha = [], []
    print(f"  📋 Buscando lista de escalas...")
    scheds = api_get(token, f"/ministry/{MINISTRY}/schedules?iParticipate=true&offset=0&limit=20&period=0")
    if not scheds:
        return noite, manha

    if isinstance(scheds, list):
        lista = scheds
    elif isinstance(scheds, dict):
        lista = scheds.get("data") or scheds.get("items") or scheds.get("schedules") or []
    else:
        return noite, manha

    print(f"  ✅ {len(lista)} escalas encontradas")

    for s in lista:
        sid   = s.get("_id") or s.get("id") or ""
        sname = str(s.get("name") or s.get("title") or "")
        sdate = str(s.get("date") or s.get("startDate") or s.get("dateTime") or "")
        print(f"    • {sname} | {sdate}")

        if not sid:
            continue

        # Buscar detalhes da escala
        detail = None
        for path in [
            f"/ministry/{MINISTRY}/schedules/{sid}",
            f"/ministry/{MINISTRY}/schedules/{sid}/songs",
            f"/ministry/{MINISTRY}/schedules/{sid}/musics",
        ]:
            detail = api_get(token, path)
            if detail:
                songs = deep_find_songs(detail)
                if songs:
                    print(f"      🎵 {len(songs)} músicas!")
                    name_l = sname.lower()
                    if "manhã" in name_l or "manha" in name_l or "09" in name_l:
                        manha = songs
                    elif "noite" in name_l or "19" in name_l or "night" in name_l:
                        noite = songs
                    elif not noite:
                        noite = songs
                    break
        time.sleep(0.3)

    return noite, manha


def update_app(noite, manha):
    """Injeta as músicas diretamente no localStorage via HTML redirect."""
    import base64, urllib.parse
    data = {"noite": noite, "manha": manha}
    encoded = base64.b64encode(urllib.parse.quote(json.dumps(data)).encode()).decode()

    # Criar HTML de injeção que salva no localStorage e redireciona
    inject = f"""<!DOCTYPE html>
<html><head><meta charset="UTF-8">
<title>Carregando escala...</title></head>
<body>
<script>
var data = JSON.parse(decodeURIComponent(atob('{encoded}')));
var services = [
  {{id:'manha',name:'Culto da Manhã',time:'09:00',date:'Dom 17/05',songs: data.manha || []}},
  {{id:'noite',name:'Culto da Noite',time:'19:00',date:'Dom 17/05',songs: data.noite || []}}
];
localStorage.setItem('ensaio_services_v2', JSON.stringify(services));
window.location.href = 'index.html';
</script>
<p style="font-family:sans-serif;color:#fff;background:#0f0f1a;min-height:100vh;margin:0;padding:40px;font-size:18px">
  ✅ Carregando escala ({len(noite)} músicas da noite, {len(manha)} da manhã)...
</p>
</body></html>"""

    inject_path = os.path.expanduser("~/Desktop/ensaio_app/carregar_escala.html")
    with open(inject_path, "w", encoding="utf-8") as f:
        f.write(inject)

    print(f"\n🚀 Abrindo app com a escala importada...")
    os.system(f'open "{inject_path}"')


if __name__ == "__main__":
    run()
