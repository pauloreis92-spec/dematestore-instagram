"""Números dos posts da Dematé: a Alice aprende o que funciona e ajusta a entrega.
- Lê o que o publicador postou (estado.json) e busca na Meta o alcance e as interações de cada post
  (story antes de sumir em 24 h; reel acompanha por 7 dias).
- Cruza com o que era o post (story/reel, horário, com fala ou não, tema, peça).
- Tira conclusões: melhores horários, formatos e temas, e quantos posts por dia o público aguenta sem cair o alcance.
- Grava em /data/aprendizado_metricas.json (o material.py usa para agendar) e manda o resumo para o app (Alice usa ao editar e nas dicas)."""
import json, os, statistics, urllib.parse, urllib.request
from collections import defaultdict
from datetime import datetime, timedelta, timezone

DATA = os.environ.get("DATA_DIR", "/data")
BRT = timezone(timedelta(hours=-3))
API = "https://graph.facebook.com/v23.0/"
M_STORY = ["reach", "replies", "shares", "total_interactions", "navigation"]
M_REEL = ["reach", "views", "likes", "comments", "shares", "saved", "total_interactions"]


def ler(nome, padrao):
    try:
        return json.load(open(os.path.join(DATA, nome), encoding="utf-8"))
    except Exception:
        return padrao


def gravar(nome, obj):
    tmp = os.path.join(DATA, nome + ".tmp")
    json.dump(obj, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    os.replace(tmp, os.path.join(DATA, nome))


def insights(mid, metricas, tok):
    """Pede as métricas; se a Meta recusar alguma, tenta de novo sem ela.
    Com LER_API (app Alice), usa a chave de métricas guardada lá; senão, o token local."""
    if LER_API:
        try:
            return LER_API("insights?" + urllib.parse.urlencode({"id": mid, "m": ",".join(metricas)}))
        except Exception as e:
            return {"_erro": str(e)[:200]}
    ms = list(metricas)
    while ms:
        url = API + f"{mid}/insights?" + urllib.parse.urlencode({"metric": ",".join(ms), "access_token": tok})
        try:
            with urllib.request.urlopen(url, timeout=30) as r:
                d = json.load(r)
            return {x["name"]: (x.get("values") or [{}])[0].get("value", x.get("total_value", {}).get("value", 0)) for x in d.get("data", [])}
        except urllib.error.HTTPError as e:
            msg = e.read().decode(errors="ignore")
            ruim = next((m for m in ms if m in msg), None)
            if not ruim:
                return {"_erro": msg[:200]}
            ms.remove(ruim)
    return {}


LER_API = None


def coletar():
    tok = ler("tokens.json", {}).get("ig")
    if not tok and not LER_API:
        return
    estado = ler("estado.json", {})
    mats = ler("material.json", {})
    num = ler("metricas.json", {})
    agora = datetime.now(BRT)
    for chave, e in estado.items():
        mid, em = e.get("ig_id"), e.get("ig_em")
        if not mid or not em:
            continue
        quando = datetime.fromisoformat(em)
        if quando.tzinfo is None:
            quando = quando.replace(tzinfo=BRT)
        idade = agora - quando
        tipo = e.get("tipo") or ("story" if "story" in chave else "")
        reg = num.get(mid) or {"chave": chave, "em": quando.isoformat(timespec="minutes")}
        # metadados: tipo e conteúdo (do material do dia, quando for)
        origem = chave.split("#")[1] if chave.startswith("extra-") and "#" in chave else None
        m = mats.get(origem, {}) if origem else {}
        a = m.get("analise") or {}
        reg.update({"origem": origem, "selo": a.get("selo"), "titulo": a.get("titulo"), "midia": m.get("tipo"), "estilo": m.get("estilo")})
        story = True
        for k, v in (m.get("agendados") or []):
            if v and v[:16] == quando.isoformat()[:16]:
                story = k == "story"
        reg["tipo"] = "story" if story else "reel"
        limite = timedelta(hours=23) if story else timedelta(days=7)
        ultima = reg.get("coletado")
        precisa = idade < limite and (not ultima or (agora - datetime.fromisoformat(ultima)) > timedelta(hours=3))
        # story: garante uma leitura perto de 20 h de vida (quase o total)
        if story and idade > timedelta(hours=18) and not reg.get("final"):
            precisa = idade < timedelta(hours=24)
            reg["final"] = precisa
        if not precisa:
            num[mid] = reg
            continue
        v = insights(mid, M_STORY if story else M_REEL, tok)
        if v and "_erro" not in v:
            reg["numeros"] = v
        reg["coletado"] = agora.isoformat(timespec="minutes")
        num[mid] = reg
    gravar("metricas.json", num)
    return num


def aprender(num):
    regs = [r for r in num.values() if r.get("numeros", {}).get("reach") is not None]
    if len(regs) < 8:
        return None
    alc = lambda rs: round(statistics.mean(r["numeros"]["reach"] for r in rs)) if rs else 0
    inter = lambda rs: round(statistics.mean((r["numeros"].get("total_interactions") or 0) + (r["numeros"].get("replies") or 0) for r in rs), 1) if rs else 0
    por_hora, por_dia, por_selo = defaultdict(list), defaultdict(list), defaultdict(list)
    for r in regs:
        t = datetime.fromisoformat(r["em"])
        por_hora[t.hour].append(r)
        por_dia[t.date().isoformat()].append(r)
        if r.get("selo"):
            por_selo[r["selo"].upper()].append(r)
    stories = [r for r in regs if r["tipo"] == "story"]
    reels = [r for r in regs if r["tipo"] == "reel"]
    horas = sorted(((h, alc([x for x in rs if x["tipo"] == "story"])) for h, rs in por_hora.items() if len([x for x in rs if x["tipo"] == "story"]) >= 2), key=lambda x: -x[1])
    # quantos posts por dia: compara alcance médio por story em dias cheios x dias leves
    dias = [(len(rs), alc([x for x in rs if x["tipo"] == "story"])) for rs in por_dia.values() if [x for x in rs if x["tipo"] == "story"]]
    max_dia = ler("aprendizado_metricas.json", {}).get("max_dia", 20)
    if len(dias) >= 4:
        mediana = statistics.median(n for n, _ in dias)
        cheios = [a for n, a in dias if n > mediana]
        leves = [a for n, a in dias if n <= mediana]
        if cheios and leves:
            razao = statistics.mean(cheios) / max(1, statistics.mean(leves))
            if razao >= 0.9:
                max_dia = min(25, max_dia + 2)   # público acompanha: dá para postar mais
            elif razao < 0.75:
                max_dia = max(10, max_dia - 2)   # alcance por post caiu: menos e melhores
    temas = sorted(((s, alc(rs), len(rs)) for s, rs in por_selo.items() if len(rs) >= 2), key=lambda x: -x[1])
    por_estilo = defaultdict(list)
    for r in regs:
        if r.get("estilo") and r["tipo"] == "story":
            por_estilo[r["estilo"]].append(r)
    estilos = {e: alc(rs) for e, rs in por_estilo.items() if len(rs) >= 3}
    fala = [r for r in stories if r.get("midia") == "video"]
    foto = [r for r in stories if r.get("midia") == "foto"]
    ap = {
        "em": datetime.now(BRT).isoformat(timespec="minutes"),
        "posts_medidos": len(regs),
        "max_dia": max_dia,
        "melhores_horas": [h for h, _ in horas[:8]],
        "alcance_story": alc(stories), "alcance_reel": alc(reels),
        "interacao_story": inter(stories), "interacao_reel": inter(reels),
        "video_vs_foto": {"video": alc(fala), "foto": alc(foto)},
        "temas": temas[:6],
        "estilos": estilos,
    }
    linhas = [f"{len(regs)} posts medidos. Alcance médio: story {ap['alcance_story']}, reel {ap['alcance_reel']}."]
    if horas:
        linhas.append("Horários que mais alcançam: " + ", ".join(f"{h}h" for h in ap["melhores_horas"][:5]) + ".")
    if fala and foto:
        linhas.append(f"Vídeo alcança {ap['video_vs_foto']['video']} e foto {ap['video_vs_foto']['foto']} em média.")
    if temas:
        linhas.append("Temas que mais funcionam: " + ", ".join(f"{s} ({a})" for s, a, _ in temas[:4]) + ".")
    if estilos:
        linhas.append("Estilo de arte que mais alcança: " + ", ".join(f"{e} ({a})" for e, a in sorted(estilos.items(), key=lambda x: -x[1])) + ".")
    linhas.append(f"Ritmo ideal agora: até {max_dia} posts por dia.")
    ap["resumo"] = " ".join(linhas)
    gravar("aprendizado_metricas.json", ap)
    return ap


def main(enviar=None, ler_api=None):
    global LER_API
    LER_API = ler_api
    num = coletar()
    if num is None:
        return
    ap = aprender(num)
    if ap and enviar:
        try:
            enviar("metricas", {"resumo": ap["resumo"], "dados": ap})
        except Exception as e:
            print("aviso métricas:", e, flush=True)


if __name__ == "__main__":
    main()
