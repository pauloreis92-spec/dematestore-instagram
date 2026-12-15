"""Publicador da Dematé Store: Instagram @dematestore (API do Instagram, login unificado) + página dematestore no Facebook.
Roda na VPS (Hostinger) dentro de um container que atualiza este repositório a cada minuto.
- Tokens ficam só na VPS (/data/tokens.json), nunca no repositório.
- O estado (publicado/perdido) fica em /data/estado.json.
- Antes de publicar, confere no site se a peça ainda está disponível e com o mesmo preço; se vendeu ou mudou, NÃO publica."""
import json, os, sys, time, urllib.parse, urllib.request
from datetime import datetime, timedelta, timezone

IG_ID = "17841437631107603"        # @dematestore (token de usuário do sistema, não expira)
FB_API = "https://graph.facebook.com/v23.0"
PAGE_ID = "100665255056112"          # página dematestore
REPO = "pauloreis92-spec/dematestore-instagram"
RAW = f"https://raw.githubusercontent.com/{REPO}/main/"
SUPA = "https://mqbwchqeiborbetalykw.supabase.co"
DATA = os.environ.get("DATA_DIR", "/data")
BRT = timezone(timedelta(hours=-3))
JANELA_MAX = timedelta(hours=3)


def log(*a):
    print(datetime.now(BRT).strftime("%d/%m %H:%M"), *a, flush=True)


def ler(nome, padrao):
    try:
        return json.load(open(os.path.join(DATA, nome), encoding="utf-8"))
    except Exception:
        return padrao


def gravar(nome, obj):
    tmp = os.path.join(DATA, nome + ".tmp")
    json.dump(obj, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    os.replace(tmp, os.path.join(DATA, nome))


def http(method, url, params=None, headers=None):
    data = urllib.parse.urlencode(params or {}).encode()
    if method == "GET" and params:
        url += ("&" if "?" in url else "?") + data.decode()
    req = urllib.request.Request(url, data=data if method == "POST" else None, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=90) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        raise RuntimeError(e.read().decode()[:400])


def tokens():
    """Token novo colocado no ambiente da VPS sempre vence; depois disso o renovado fica em tokens.json."""
    t = ler("tokens.json", {})
    for chave, env in (("ig", "IG_TOKEN"), ("fb_page", "FB_PAGE_TOKEN")):
        v = os.environ.get(env, "")
        if v and t.get(chave + "_env") != v:
            t[chave], t[chave + "_env"] = v, v
            t.pop("ig_renovado_em", None) if chave == "ig" else None
            gravar("tokens.json", t)
    return t


# ---------- conferência no site ----------
def anon_key():
    js = urllib.request.urlopen("https://usedemate.com.br/config.js", timeout=30).read().decode()
    return js.split('supabaseAnonKey: "')[1].split('"')[0]


def conferir(produtos):
    """Devolve (ok_ids, motivo_por_id). Peça vendida/oculta ou com preço diferente sai."""
    if not produtos:
        return set(), {}
    k = anon_key()
    ids = ",".join(p["id"] for p in produtos)
    rows = http("GET", f"{SUPA}/rest/v1/products", {"select": "id,name,status,visible,price,promo_price", "id": f"in.({ids})"},
                {"apikey": k, "Authorization": f"Bearer {k}"})
    atual = {r["id"]: r for r in rows}
    ok, mot = set(), {}
    for p in produtos:
        r = atual.get(p["id"])
        if not r or r["status"] != "disponivel" or not r["visible"]:
            mot[p["id"]] = f"{(r or {}).get('name', p['id'])}: não está mais disponível"
        elif float(r["price"]) != float(p["preco"]) or (r["promo_price"] or 0) != (p.get("promo") or 0):
            mot[p["id"]] = f"{r['name']}: preço mudou no site"
        else:
            ok.add(p["id"])
    return ok, mot


# ---------- Instagram (login do Instagram) ----------
def ig(method, path, tok, **p):
    p["access_token"] = tok
    return http(method, f"{FB_API}/{path}", p)


def ig_esperar(cont, tok, video=False):
    for _ in range(90 if video else 30):
        st = ig("GET", cont, tok, fields="status_code").get("status_code")
        if st == "FINISHED":
            return
        if st == "ERROR":
            raise RuntimeError("container com erro no Instagram")
        time.sleep(5)
    raise RuntimeError("Instagram demorou demais para processar")


def u(caminho):
    """Arquivo do repositório (caminho relativo) ou do material do dia (URL completa servida pela VPS)."""
    return caminho if caminho.startswith("http") else RAW + caminho


def ig_publicar(item, tok, imagens):
    uid = IG_ID
    t = item["tipo"]
    if t == "carrossel":
        filhos = []
        for im in imagens:
            c = ig("POST", f"{uid}/media", tok, image_url=u(im), is_carousel_item="true")["id"]
            ig_esperar(c, tok)
            filhos.append(c)
        cont = ig("POST", f"{uid}/media", tok, media_type="CAROUSEL", children=",".join(filhos), caption=item.get("legenda", ""))["id"]
        video = False
    elif t == "reel":
        p = {"media_type": "REELS", "video_url": u(item["video"]), "caption": item.get("legenda", ""), "share_to_feed": "true"}
        if item.get("capa"):
            p["cover_url"] = u(item["capa"])
        cont, video = ig("POST", f"{uid}/media", tok, **p)["id"], True
    elif t == "story":
        p = {"media_type": "STORIES"}
        if item.get("video"):
            p["video_url"] = u(item["video"])
        else:
            p["image_url"] = u(item["imagem"])
        cont, video = ig("POST", f"{uid}/media", tok, **p)["id"], bool(item.get("video"))
    else:
        cont, video = ig("POST", f"{uid}/media", tok, image_url=u(item["imagem"]), caption=item.get("legenda", ""))["id"], False
    ig_esperar(cont, tok, video)
    return ig("POST", f"{uid}/media_publish", tok, creation_id=cont)["id"]


# ---------- Página do Facebook ----------
def fb(method, path, tok, **p):
    p["access_token"] = tok
    return http(method, f"{FB_API}/{path}", p)


def fb_publicar(item, tok, imagens):
    t = item["tipo"]
    if t == "carrossel":
        ids = [fb("POST", f"{PAGE_ID}/photos", tok, url=u(im), published="false")["id"] for im in imagens]
        p = {"message": item.get("legenda", "")}
        for i, x in enumerate(ids):
            p[f"attached_media[{i}]"] = json.dumps({"media_fbid": x})
        return fb("POST", f"{PAGE_ID}/feed", tok, **p)["id"]
    if t == "reel":
        st = fb("POST", f"{PAGE_ID}/video_reels", tok, upload_phase="start")
        vid = st["video_id"]
        http("POST", st.get("upload_url", f"https://rupload.facebook.com/video-upload/v23.0/{vid}"), None,
             {"Authorization": f"OAuth {tok}", "file_url": u(item["video"])})
        fb("POST", f"{PAGE_ID}/video_reels", tok, upload_phase="finish", video_id=vid, video_state="PUBLISHED",
           description=item.get("legenda", ""))
        return vid
    if t == "story":
        foto = fb("POST", f"{PAGE_ID}/photos", tok, url=u(item["imagem"]), published="false")["id"]
        return fb("POST", f"{PAGE_ID}/photo_stories", tok, photo_id=foto).get("post_id", foto)
    return fb("POST", f"{PAGE_ID}/photos", tok, url=u(item["imagem"]), message=item.get("legenda", ""))["id"]


# ---------- token do Instagram: renova sozinho (vale 60 dias) ----------
def renovar_ig(tk):
    ult = tk.get("ig_renovado_em")
    if ult and datetime.now(BRT) - datetime.fromisoformat(ult) < timedelta(days=7):
        return
    try:
        r = http("GET", "https://graph.instagram.com/refresh_access_token", {"grant_type": "ig_refresh_token", "access_token": tk["ig"]})
        tk["ig"] = r["access_token"]
        tk["ig_renovado_em"] = datetime.now(BRT).isoformat(timespec="minutes")
        gravar("tokens.json", tk)
        log("token do Instagram renovado")
    except Exception as e:
        log("AVISO renovação do token IG:", e)


def ler_lista(caminho):
    try:
        return json.load(open(caminho, encoding="utf-8"))
    except Exception:
        return []


def validar():
    tk, res = tokens(), {}
    try:
        res["instagram"] = ig("GET", IG_ID, tk["ig"], fields="username,followers_count")
    except Exception as e:
        res["instagram"] = "ERRO " + str(e)
    try:
        res["facebook"] = fb("GET", PAGE_ID, tk["fb_page"], fields="name")
    except Exception as e:
        res["facebook"] = "ERRO " + str(e)
    log("VALIDACAO", json.dumps(res, ensure_ascii=False))
    gravar("validacao.json", res)


def main():
    if "--validar" in sys.argv:
        return validar()
    tk = tokens()
    estado = ler("estado.json", {})
    agora = datetime.fromisoformat(os.environ["AGORA"]) if os.environ.get("AGORA") else datetime.now(BRT)
    arquivos = [("fila", a, "") for a in os.listdir("fila")]
    extra = os.path.join(DATA, "extra")  # material do dia (editado pela VPS a partir do que a Joseane envia)
    if os.path.isdir(extra):
        arquivos += [(extra, a, "extra-") for a in os.listdir(extra)]
    for pasta, arq, pref in sorted(arquivos, key=lambda x: x[1]):
        if not arq.endswith(".json"):
            continue
        for n, item in enumerate(ler_lista(os.path.join(pasta, arq))):
            chave = f"{pref}{arq[:-5]}#{item.get('origem', n)}#{item['quando']}"
            e = estado.get(chave, {})
            quando = datetime.fromisoformat(item["quando"])
            if quando > agora:
                continue
            redes = ["ig"] + (["fb"] if item.get("facebook") and tk.get("fb_page") else [])
            pend = [r for r in redes if e.get(r) not in ("publicado", "perdido", "pulado")]
            if not pend:
                continue
            if agora - quando > JANELA_MAX:
                for r in pend:
                    e[r] = "perdido"
                e["obs"] = f"passou da hora ({agora:%d/%m %H:%M})"
                estado[chave] = e; gravar("estado.json", estado)
                log("PERDIDO", chave); continue
            # (15/12/2026) regra da Joseane: o mesmo material não vai ao ar duas vezes
            org = str(item.get("origem") or "").replace("serie-", "")
            if pref and org and "ig" in pend and any(v.get("ig") == "publicado" and k.startswith("extra-") and k.split("#")[1].replace("serie-", "") == org for k, v in estado.items() if k != chave):
                for r in pend: e[r] = "pulado"
                e["obs"] = "material já publicado"; estado[chave] = e; gravar("estado.json", estado)
                log("PULADO repetido", chave); continue
            # confere no site
            imagens = item.get("imagens") or []
            try:
                ok, mot = conferir(item.get("produtos", []))
            except Exception as ex:
                log("ERRO conferindo site, tenta no próximo minuto:", ex); continue
            if item["tipo"] == "carrossel":
                imagens = [p["imagem"] for p in item["produtos"] if p["id"] in ok]
                if len(imagens) < 2:
                    for r in pend: e[r] = "pulado"
                    e["obs"] = "; ".join(mot.values()); estado[chave] = e; gravar("estado.json", estado)
                    log("PULADO", chave, e["obs"]); continue
                if mot:
                    e["aviso"] = "saíram do carrossel: " + "; ".join(mot.values())
            elif mot:
                for r in pend: e[r] = "pulado"
                e["obs"] = "; ".join(mot.values()); estado[chave] = e; gravar("estado.json", estado)
                log("PULADO", chave, e["obs"]); continue
            for r in pend:
                tok = tk.get("ig" if r == "ig" else "fb_page")
                if not tok:
                    e[r + "_erro"] = "sem token"; continue
                try:
                    mid = (ig_publicar if r == "ig" else fb_publicar)(item, tok, imagens)
                    e[r] = "publicado"; e[r + "_id"] = mid; e[r + "_em"] = agora.isoformat(timespec="minutes")
                    log("OK", r, chave, mid)
                except Exception as ex:
                    e[r + "_tentativas"] = e.get(r + "_tentativas", 0) + 1
                    e[r + "_erro"] = str(ex)[:300]
                    if e[r + "_tentativas"] >= 3:
                        e[r] = "perdido"
                    log("ERRO", r, chave, ex)
                estado[chave] = e; gravar("estado.json", estado)


if __name__ == "__main__":
    main()
