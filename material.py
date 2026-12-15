"""Material do dia da Dematé Store (roda na VPS, ao lado do publicador).
A Joseane manda fotos e vídeos pelo app (soltos ou pela dica do dia). Aqui:
1. Guardo o ORIGINAL e confiro a qualidade (resolução, nitidez, luz); material fraco não vai ao ar.
2. A IA identifica as peças pela imagem, pela fala do vídeo, pelo recado dela e pelo site (sem perguntar nada a ela)
   e decide story ou reel (a dica, quando houver, manda no formato).
3. Post = a foto/vídeo ORIGINAL em alta qualidade, só com o nome da peça e o preço, no lugar mais limpo da imagem
   (longe do rosto e da roupa, pelo recorte da pessoa). Nada de arte, título, legenda na tela ou efeito.
4. Ela vê a prévia e o texto no app; se editar o texto, refaço no mesmo horário.
5. Distribuo nos horários do dia (/data/extra/AAAA-MM-DD.json, lido pelo publicador); material da mesma dica sai em sequência.
   Mídia em https://srv2109037.hstgr.cloud/dm/.
6. Limpo: peça vendida -> apaga o material; teto de 20 GB."""
import base64, io, json, os, subprocess, time, urllib.request
from datetime import datetime, timedelta, timezone

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

ALICE = "https://alice-dematestore.netlify.app/api/vps/"
SEG = os.environ.get("ALICE_SECRET", "")
CHAVE_ARQ = os.path.join(os.environ.get("DATA_DIR", "/data"), "vps_chave.txt")
DATA = os.environ.get("DATA_DIR", "/data")
REPO = os.path.join(DATA, "repo")
ORIG = os.path.join(DATA, "material")
MIDIA = os.path.join(DATA, "midia")
EXTRA = os.path.join(DATA, "extra")
URL_MIDIA = "https://srv2109037.hstgr.cloud/dm/"
FONTES = os.path.join(REPO, "modelo", "fonts")
TETO = 20e9
BRT = timezone(timedelta(hours=-3))
W, H = 1080, 1920
STORY_MAX, REEL_MAX = 59, 90

for d in (ORIG, MIDIA, EXTRA):
    os.makedirs(d, exist_ok=True)


def log(*a):
    print(datetime.now(BRT).strftime("%d/%m %H:%M"), "[material]", *a, flush=True)


def ler(caminho, padrao):
    try:
        return json.load(open(caminho, encoding="utf-8"))
    except Exception:
        return padrao


def gravar(caminho, obj):
    tmp = caminho + ".tmp"
    json.dump(obj, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    os.replace(tmp, caminho)


def chave_vps():
    """Na primeira vez a VPS se registra no app e guarda a própria chave aqui (só ela conhece)."""
    if os.path.exists(CHAVE_ARQ):
        return open(CHAVE_ARQ).read().strip()
    req = urllib.request.Request(ALICE + "registro", data=b"{}", headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=30) as r:
        k = json.load(r)["chave"]
    open(CHAVE_ARQ, "w").write(k)
    os.chmod(CHAVE_ARQ, 0o600)
    log("VPS registrada no app")
    return k


def api(rota, corpo=None, binario=None, cru=False, timeout=120):
    dados, cab = None, ({"x-alice-secret": SEG} if SEG else {"x-vps-key": chave_vps()})
    if binario is not None:
        dados, cab["Content-Type"] = binario, "application/octet-stream"
    elif corpo is not None:
        dados, cab["Content-Type"] = json.dumps(corpo).encode(), "application/json"
    req = urllib.request.Request(ALICE + rota, data=dados, headers=cab, method="POST" if dados is not None else "GET")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        b = r.read()
    return b if cru else json.loads(b)


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(r.stderr[-600:])
    return r.stdout


# ---------------- fontes ----------------
def inter(sz, w="Regular"):
    return ImageFont.truetype(os.path.join(FONTES, f"Inter-{w}.otf"), sz)


def brl(v):
    v = float(v)
    return "R$ " + (f"{v:,.0f}" if v == int(v) else f"{v:,.2f}").replace(",", "X").replace(".", ",").replace("X", ".")


def nome_curto(nome):
    """'Calça Jeans Reta Cintura Alta' -> 'Calça jeans'; 'Regata Básica' -> 'Regata básica'."""
    if not nome:
        return "Peça"
    ps = nome.split()
    out = ps[0].capitalize()
    if len(ps) > 1 and ps[1].lower() not in ("de", "da", "do", "em", "com", "e") and len(ps[1]) <= 12:
        out += " " + ps[1].lower()
    return out


def lista_tamanhos(t):
    t = [str(x).strip() for x in (t or []) if str(x).strip()]
    if not t:
        return ""
    return "Tam. " + (t[0] if len(t) == 1 else ", ".join(t[:-1]) + " e " + t[-1])



# ---------------- qualidade ----------------
def nitidez_luz(im):
    import numpy as np
    g = np.asarray(im.convert("L").resize((540, round(540 * im.height / im.width))), dtype=np.float32)
    lap = g[1:-1, 1:-1] * -4 + g[:-2, 1:-1] + g[2:, 1:-1] + g[1:-1, :-2] + g[1:-1, 2:]
    return float(lap.var()), float(g.mean())


def qualidade_foto(caminho):
    im = ImageOps.exif_transpose(Image.open(caminho))
    if min(im.size) < 700:
        return False, f"resolução baixa ({im.width}x{im.height})"
    nit, luz = nitidez_luz(im)
    if nit < 25:
        return False, "foto desfocada/tremida"
    if luz < 45:
        return False, "foto muito escura"
    return True, ""


def sondar(video):
    """Duração, largura e altura JÁ GIRADAS (vídeo de celular grava a rotação à parte) e se tem som."""
    j = json.loads(run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height:stream_tags=rotate:stream_side_data=rotation:format=duration", "-of", "json", video]))
    v = next((s for s in j["streams"] if s["codec_type"] == "video"), {})
    w, h = v.get("width", 0), v.get("height", 0)
    rot = str((v.get("tags") or {}).get("rotate", "0"))
    for sd in v.get("side_data_list") or []:
        if "rotation" in sd:
            rot = str(abs(int(float(sd["rotation"]))))
    if rot in ("90", "270"):
        w, h = h, w
    return float(j["format"].get("duration", 0)), w, h, any(s["codec_type"] == "audio" for s in j["streams"])


def quadros(video, dur, n=4):
    out = []
    for i in range(n):
        t = dur * (i + 1) / (n + 1)
        b = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t:.2f}", "-i", video, "-frames:v", "1", "-vf", "scale=720:-2", "-f", "image2", "-c:v", "mjpeg", "-"], capture_output=True).stdout
        if b:
            out.append(Image.open(io.BytesIO(b)).convert("RGB"))
    return out


def b64(im, lado=768):
    im = im.copy()
    im.thumbnail((lado, lado))
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=82)
    return base64.b64encode(buf.getvalue()).decode()


# ---------------- edição ----------------
_SESSAO_PESSOA = None


def mascara_pessoa(im):
    """Máscara da pessoa (com roupa) para nunca pôr texto em cima dela. None se o modelo não estiver disponível."""
    global _SESSAO_PESSOA
    try:
        from rembg import new_session, remove
        if _SESSAO_PESSOA is None:
            os.environ.setdefault("U2NET_HOME", os.path.join(DATA, "u2net"))
            _SESSAO_PESSOA = new_session("u2net_human_seg")
        p = im.copy()
        p.thumbnail((540, 1200))
        return remove(p, session=_SESSAO_PESSOA, only_mask=True).resize(im.size)
    except Exception as e:
        log("MASCARA", str(e)[:150])
        return None


# ---------------- texto do post: só nome da peça e preço ----------------
def texto_padrao(pecas):
    """Uma peça = duas linhas: 'Calça jeans' / 'R$ 330 · Tam. 36 e 40'. Peça sem preço vai só com o nome."""
    blocos = []
    for p in pecas[:3]:
        l2 = ""
        if p.get("preco"):
            l2 = f"de {brl(p['preco'])} por {brl(p['promo'])}" if p.get("promo") else brl(p["preco"])
        tam = lista_tamanhos(p.get("tamanhos"))
        if tam:
            l2 = f"{l2}  ·  {tam}" if l2 else tam
        blocos.append(nome_curto(p.get("nome")) + (f"\n{l2}" if l2 else ""))
    return "\n\n".join(blocos)


def _fontes_linha(linha):
    # linha de preço/tamanho mais leve; nome da peça um pouco mais forte
    return inter(38, "Regular") if ("R$" in linha or linha.startswith("Tam.")) else inter(46, "SemiBold")


def medir_texto(texto):
    d = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    linhas = [l.strip() for l in (texto or "").split("\n")]
    larg, alt, itens = 0, 0, []
    for l in linhas:
        if not l:
            itens.append(("", None, 22))
            alt += 22
            continue
        f = _fontes_linha(l)
        while d.textlength(l, font=f) > W - 140 and f.size > 26:
            f = inter(f.size - 2, "SemiBold" if f.size >= 40 and "R$" not in l else "Regular")
        h = int(f.size * 1.32)
        itens.append((l, f, h))
        larg = max(larg, d.textlength(l, font=f))
        alt += h
    return int(larg), int(alt), itens


def camada_texto(texto, mascara, fundo):
    """Põe o texto no lugar mais limpo: testa posições (embaixo, em cima, nos lados) e escolhe a que menos
    encosta na pessoa/roupa (recorte da pessoa) e tem o fundo mais liso; cor da letra conforme o fundo."""
    import numpy as np
    camada = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    if not (texto or "").strip():
        return camada, None
    bw, bh, itens = medir_texto(texto)
    pad = 26
    g = np.asarray(fundo.convert("L").resize((W, H)), dtype=np.float32)
    pm = np.zeros((H, W), dtype=bool) if mascara is None else np.asarray(mascara.convert("L").resize((W, H)).filter(ImageFilter.MaxFilter(61))) > 90
    integ = np.pad(pm.astype(np.int32).cumsum(0).cumsum(1), ((1, 0), (1, 0)))

    def soma(x0, y0, x1, y1):
        return integ[y1, x1] - integ[y0, x1] - integ[y1, x0] + integ[y0, x0]

    # zona do rosto: a parte de cima da pessoa (cabeça), alargada; texto nunca encosta nela
    rosto = np.zeros_like(pm)
    if mascara is not None:
        pr = np.asarray(mascara.convert("L").resize((W, H))) > 110
        lp = np.where(pr.any(axis=1))[0]
        if len(lp):
            y_r = lp[0] + int((lp[-1] - lp[0]) * 0.22)
            rosto[lp[0]:y_r] = pr[lp[0]:y_r]
            rosto = np.asarray(Image.fromarray((rosto * 255).astype("uint8")).filter(ImageFilter.MaxFilter(81))) > 0
    integ_r = np.pad(rosto.astype(np.int32).cumsum(0).cumsum(1), ((1, 0), (1, 0)))
    melhor = None
    for alinh, x0 in (("centro", (W - bw) // 2), ("esq", 64), ("dir", W - 64 - bw)):
        for y0 in range(200, H - 300 - bh, 24):
            X0, Y0, X1, Y1 = max(0, x0 - pad), max(0, y0 - pad), min(W, x0 + bw + pad), min(H, y0 + bh + pad)
            cobre = soma(X0, Y0, X1, Y1) / float((X1 - X0) * (Y1 - Y0))
            if integ_r[Y1, X1] - integ_r[Y0, X1] - integ_r[Y1, X0] + integ_r[Y0, X0] > 0:
                continue                  # nunca em cima do rosto
            reg = g[Y0:Y1:4, X0:X1:4]
            liso = float(reg.std())
            yc = (Y0 + Y1) / 2 / H
            nota = cobre * 1000 + liso * 0.6 + abs(yc - 0.76) * 40 + (0 if alinh == "centro" else 6)
            if melhor is None or nota < melhor[0]:
                melhor = (nota, alinh, x0, y0, cobre, float(reg.mean()))
    if melhor is None:                    # sem lugar livre: embaixo, centralizado, com véu (longe do rosto)
        x0, y0 = (W - bw) // 2, H - 300 - bh
        reg = g[max(0, y0 - pad):y0 + bh + pad:4, max(0, x0 - pad):x0 + bw + pad:4]
        melhor = (0, "centro", x0, y0, 1.0, float(reg.mean()))
    _, alinh, x0, y0, cobre, lum = melhor
    escuro = lum > 168
    cor = (32, 28, 25, 255) if escuro else (255, 255, 255, 255)
    txt = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(txt)
    y = y0
    for l, f, h in itens:
        if f is not None:
            lw = d.textlength(l, font=f)
            x = x0 + (bw - lw) / 2 if alinh == "centro" else (x0 if alinh == "esq" else x0 + bw - lw)
            d.text((x, y), l, font=f, fill=cor)
        y += h
    sombra = txt.filter(ImageFilter.GaussianBlur(7))
    s2 = Image.new("RGBA", (W, H), (255, 255, 255, 0) if escuro else (0, 0, 0, 0))
    s2.putalpha(sombra.getchannel("A").point(lambda a: int(a * (0.55 if escuro else 0.75))))
    if cobre > 0.12:
        # não achou fundo livre: véu suave atrás do texto para ler bem sem esconder a roupa
        veu = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ImageDraw.Draw(veu).rounded_rectangle((x0 - 30, y0 - 22, x0 + bw + 30, y0 + bh + 10), radius=26,
                                              fill=(255, 255, 255, 120) if escuro else (0, 0, 0, 105))
        camada = Image.alpha_composite(camada, veu.filter(ImageFilter.GaussianBlur(6)))
    camada = Image.alpha_composite(Image.alpha_composite(camada, s2), txt)
    return camada, {"alinh": alinh, "x": x0, "y": y0, "cobre": round(cobre, 3)}


# ---------------- enquadramento: original em 9:16 sem cortar a pessoa ----------------
def _caixa_pessoa(mascara, w, h):
    import numpy as np
    if mascara is None:
        return None
    a = np.asarray(mascara.convert("L").resize((w, h))) > 110
    ys = np.where(a.any(axis=1))[0]
    if not len(ys):
        return None
    # largura pela ROUPA (do peito para baixo): o braço com o celular lá em cima pode encostar na borda
    corpo = a[ys[0] + int((ys[-1] - ys[0]) * 0.28):ys[-1] + 1]
    xs = np.where(corpo.any(axis=0))[0]
    if not len(xs):
        xs = np.where(a.any(axis=0))[0]
    return xs[0], ys[0], xs[-1], ys[-1]


def corte_916(w, h, caixa):
    """Retângulo 9:16 dentro do original que mantém a pessoa inteira; None se não couber (aí vai inteiro, com fundo)."""
    alvo = 9 / 16
    if abs(w / h - alvo) / alvo < 0.02:
        return 0, 0, w, h
    if w / h > alvo:                      # mais larga: corta os lados
        cw, ch = int(h * alvo), h
        cx = w / 2 if caixa is None else (caixa[0] + caixa[2]) / 2
        if caixa is not None and (caixa[2] - caixa[0]) > cw * 0.94:
            return None
        x = int(min(max(0, cx - cw / 2), w - cw))
        return x, 0, x + cw, ch
    cw, ch = w, int(w / alvo)             # mais alta (tela cheia do celular): corta em cima/embaixo
    falta = h - ch
    if caixa is None:
        y = falta // 2
        return 0, y, cw, y + ch
    sobra_topo = max(0, caixa[1] - int(0.012 * h))      # teto acima da cabeça
    corta_topo = min(falta, sobra_topo)
    resto = falta - corta_topo
    if resto > 0:
        pes_na_foto = caixa[3] < h - 4
        sobra_baixo = max(0, h - caixa[3] - int(0.008 * h))
        if pes_na_foto and resto > sobra_baixo:
            if resto - sobra_baixo > 0.03 * h:
                return None               # cortaria os pés/barra da roupa: vai inteira
            resto = sobra_baixo
        if not pes_na_foto and resto > 0.14 * h:
            return None
    return 0, corta_topo, cw, corta_topo + ch


def story_foto(orig):
    """Devolve (imagem 1080x1920 do ORIGINAL, máscara da pessoa no mesmo enquadramento)."""
    im = ImageOps.exif_transpose(Image.open(orig)).convert("RGB")
    m = mascara_pessoa(im)
    c = corte_916(im.width, im.height, _caixa_pessoa(m, im.width, im.height))
    if c:
        base = im.crop(c).resize((W, H), Image.LANCZOS)
        mb = m.crop(c).resize((W, H)) if m is not None else None
        return base, mb
    # não dá para cortar sem cortar a pessoa: foto inteira sobre o próprio fundo desfocado
    esc = max(W / im.width, H / im.height)
    bg = im.resize((round(im.width * esc), round(im.height * esc))).crop((0, 0, W, H)).filter(ImageFilter.GaussianBlur(45))
    esc = min(W / im.width, H / im.height)
    fg = im.resize((round(im.width * esc), round(im.height * esc)), Image.LANCZOS)
    ox, oy = (W - fg.width) // 2, (H - fg.height) // 2
    bg.paste(fg, (ox, oy))
    mb = None
    if m is not None:
        mb = Image.new("L", (W, H), 0)
        mb.paste(m.convert("L").resize(fg.size), (ox, oy))
    return bg, mb


def montar_foto(orig, texto, saida):
    base, m = story_foto(orig)
    cam, pos = camada_texto(texto, m, base)
    Image.alpha_composite(base.convert("RGBA"), cam).convert("RGB").save(saida, quality=95, subsampling=0)
    return pos


def montar_video(orig, texto, saida, maximo):
    """Vídeo ORIGINAL (som dela, sem música, sem legenda), em 9:16 sem cortar a pessoa, com o texto no lugar mais limpo."""
    from PIL import ImageChops
    dur, w, h, tem_audio = sondar(orig)
    dur_out = min(dur, maximo)
    qs = quadros(orig, dur_out, 3)
    mu, caixa = None, None
    for q in qs:
        mq = mascara_pessoa(q)
        if mq is None:
            continue
        mq = mq.convert("L").resize((w, h))
        mu = mq if mu is None else ImageChops.lighter(mu, mq)
    caixa = _caixa_pessoa(mu, w, h) if mu is not None else None
    c = corte_916(w, h, caixa)
    if c:
        x0, y0, x1, y1 = c
        vf = f"[0:v]crop={x1 - x0}:{y1 - y0}:{x0}:{y0},scale={W}:{H}:flags=lanczos,setsar=1,fps=30[b]"
        mb = mu.crop(c).resize((W, H)) if mu is not None else None
        fundo = qs[len(qs) // 2].resize((w, h)).crop(c).resize((W, H)) if qs else Image.new("RGB", (W, H))
    else:
        esc = min(W / w, H / h)
        fw, fh = round(w * esc / 2) * 2, round(h * esc / 2) * 2
        vf = (f"[0:v]split[a][c];[a]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},boxblur=40:2[bg];"
              f"[c]scale={fw}:{fh}:flags=lanczos[fg];[bg][fg]overlay=(W-w)/2:(H-h)/2,setsar=1,fps=30[b]")
        mb = None
        if mu is not None:
            mb = Image.new("L", (W, H), 0)
            mb.paste(mu.resize((fw, fh)), ((W - fw) // 2, (H - fh) // 2))
        fundo = Image.new("RGB", (W, H), (120, 120, 120))
        if qs:
            fq = qs[len(qs) // 2].resize((fw, fh))
            fundo.paste(fq, ((W - fw) // 2, (H - fh) // 2))
    cam, pos = camada_texto(texto, mb, fundo)
    png = saida + ".txt.png"
    cam.save(png)
    cmd = ["ffmpeg", "-y", "-v", "error", "-t", f"{dur_out:.2f}", "-i", orig, "-loop", "1", "-t", f"{dur_out:.2f}", "-i", png,
           "-filter_complex", vf + ";[b][1:v]overlay=0:0[v]", "-map", "[v]"]
    if tem_audio:
        cmd += ["-map", "0:a", "-c:a", "aac", "-b:a", "192k"]
    cmd += ["-t", f"{dur_out:.2f}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "17", "-pix_fmt", "yuv420p", "-r", "30", "-movflags", "+faststart", saida]
    try:
        run(cmd)
    finally:
        if os.path.exists(png):
            os.remove(png)
    return pos


def agendar_em(item, quando_iso, r=None):
    """Mantém o horário que já estava (quando ela só corrige o texto)."""
    if not quando_iso or quando_iso <= datetime.now(BRT).isoformat(timespec="minutes"):
        if quando_iso:
            return None   # o horário dele já passou (foi ao ar): não posta de novo
        return agendar(item, dia_material=dia_de(r))
    t = datetime.fromisoformat(quando_iso)
    item["quando"] = t.isoformat(timespec="minutes")
    arq = os.path.join(EXTRA, f"{t.date().isoformat()}.json")
    lista = ler(arq, [])
    lista.append(item)
    lista.sort(key=lambda x: x["quando"])
    gravar(arq, lista)
    return t


def em_sequencia(info, reg):
    """Material da mesma dica sai em sequência: 2 min depois do último story já marcado dessa dica (se ainda não saiu)."""
    did = (info.get("dica") or {}).get("id")
    if not did:
        return None
    agora = datetime.now(BRT).isoformat(timespec="minutes")
    ts = [t for o in reg.values() if (o.get("info") or {}).get("dica", {}).get("id") == did and o.get("info", {}).get("id") != info["id"]
          for k, t in (o.get("agendados") or []) if k == "story" and t and t > agora]
    if not ts:
        return None
    return (datetime.fromisoformat(max(ts)) + timedelta(minutes=2)).isoformat(timespec="minutes")


EXCLUIR = {"excluir", "apagar", "excluir story", "excluir post", "não postar", "nao postar", "tirar"}


def processar(info, reg):
    mid = info["id"]
    r = reg[mid]
    antes = dict(r.get("agendados") or [])     # horários já marcados (mantém se ela só editou o texto)
    if r.get("agendados"):
        desagendar(mid)
        r["agendados"] = []
    # (15/12/2026) a Joseane pode excluir o post: escreve "excluir" no texto e salva (ou usa o botão Excluir do app)
    if str(info.get("texto_manual") or "").strip().lower().strip(".!") in EXCLUIR or info.get("excluir"):
        r.update({"excluido": True, "pendente": False, "agendados": []})
        api("marcar", {"id": mid, "status": "recusado", "motivo": "excluído por você", "resultado": "Excluído"})
        log("EXCLUÍDO", mid)
        return
    orig = r["orig"]
    video = "video" in info.get("tipo", "") or orig.lower().endswith((".mp4", ".mov", ".m4v", ".webm"))
    r.update({"tipo": "video" if video else "foto", "nota": info.get("nota", "")})
    r["mini"] = miniatura(orig, video, mid)
    manual = info.get("texto_manual")
    if manual is None:
        # (15/12/2026) material repetido: se ela mandou de novo, é porque quer postar de novo neste dia.
        # Não guardo outra cópia (fica pesado): uso o original que já tenho e a análise que já foi feita.
        try:
            if not r.get("reuso"):
                r["hash"] = impressao_visual(orig, video)
                igual = repetido_de(mid, r, reg)
                if igual and os.path.exists(reg[igual].get("orig") or ""):
                    if os.path.abspath(orig) != os.path.abspath(reg[igual]["orig"]):
                        try:
                            os.remove(orig)
                        except OSError:
                            pass
                    orig = reg[igual]["orig"]
                    r.update({"orig": orig, "reuso": igual})
                    if reg[igual].get("analise"):
                        r["analise"] = reg[igual]["analise"]
                        r["fala_txt"] = reg[igual].get("fala_txt", "")
                    log("repetido: reaproveito o original de", igual)
        except Exception as e:
            log("aviso hash:", e)
    if video:
        dur, w, h, tem_audio = sondar(orig)
        if min(w, h) < 700:
            return recusar(info, r, reg, f"vídeo em resolução baixa ({w}x{h}); grave na câmera normal em 1080p ou 4K")
        if dur < 3:
            return recusar(info, r, reg, "vídeo curto demais")
    elif manual is None:
        ok, motivo = qualidade_foto(orig)
        if not ok:
            return recusar(info, r, reg, motivo)
    a = r.get("analise")
    if (manual is None and not r.get("reuso")) or not a:
        if video:
            qs = quadros(orig, dur)
            nit = sorted(nitidez_luz(q) for q in qs)
            if manual is None and nit and nit[len(nit) // 2][1] < 40:
                return recusar(info, r, reg, "vídeo muito escuro; grave perto da janela ou com a luz acesa")
            fala = ""
            if tem_audio:
                mp3 = orig + ".mp3"
                run(["ffmpeg", "-y", "-v", "error", "-i", orig, "-vn", "-ac", "1", "-ar", "16000", "-b:a", "32k", "-t", "300", mp3])
                try:
                    fala = (api("transcrever", binario=open(mp3, "rb").read()).get("texto") or "").strip()
                finally:
                    os.remove(mp3)
            r["fala_txt"] = fala
            a = api("analisar", {"tipo": "video", "imagens": [b64(q) for q in qs], "fala": fala, "nota": info.get("nota", ""), "resposta": info.get("resposta", "")}, timeout=180)
        else:
            a = api("analisar", {"tipo": "foto", "imagens": [b64(ImageOps.exif_transpose(Image.open(orig)).convert("RGB"), 1024)], "nota": info.get("nota", ""), "resposta": info.get("resposta", "")}, timeout=180)
        if not isinstance(a, dict) or "ok" not in a:
            raise RuntimeError("análise incompleta: " + json.dumps(a, ensure_ascii=False)[:200])
        r["analise"] = a
        if not a.get("ok", True) and manual is None:
            return recusar(info, r, reg, a.get("motivo") or "a IA não aprovou a qualidade")
    pecas = list(a.get("pecas") or [])
    nov = a.get("novidade") or {}
    if nov.get("nome"):
        pecas.append({"id": None, "nome": nov["nome"], "preco": float(nov["preco_novidade"]) if nov.get("preco_novidade") else None, "promo": None, "tamanhos": nov.get("tamanhos") or []})
    texto = manual if manual is not None else texto_padrao(pecas)
    legenda = info.get("legenda_manual") if info.get("legenda_manual") is not None else corrigir_texto(a.get("legenda") or "")
    produtos = [{"id": p["id"], "preco": p["preco"], "promo": p.get("promo")} for p in pecas if p.get("id")]
    agendados, previa = [], None
    if video:
        dica = info.get("dica") or {}
        formato = dica.get("formato") if dica.get("formato") in ("story", "reel") else a.get("formato")
        if formato == "reel" and dur >= 8 and (dica.get("formato") == "reel" or len((r.get("fala_txt") or "").split()) >= 6):
            out = os.path.join(MIDIA, mid + "_reel.mp4")
            montar_video(orig, texto, out, REEL_MAX)
            capa = os.path.join(MIDIA, mid + "_capa.jpg")
            run(["ffmpeg", "-y", "-v", "error", "-ss", "1", "-i", out, "-frames:v", "1", "-q:v", "2", capa])
            t = agendar_em({"tipo": "reel", "video": URL_MIDIA + os.path.basename(out), "capa": URL_MIDIA + os.path.basename(capa),
                            "legenda": legenda, "produtos": produtos, "origem": mid}, antes.get("reel"), r)
            agendados.append(("reel", t))
            previa = URL_MIDIA + os.path.basename(out)
        if not previa:   # (15/12/2026) um material vira UM post só: reel OU story (antes saía o mesmo vídeo duas vezes)
            out = os.path.join(MIDIA, mid + "_story.mp4")
            montar_video(orig, texto, out, STORY_MAX)
            t = agendar_em({"tipo": "story", "video": URL_MIDIA + os.path.basename(out), "produtos": produtos, "origem": mid}, antes.get("story"), r)
            agendados.append(("story", t))
            previa = URL_MIDIA + os.path.basename(out)
    else:
        out = os.path.join(MIDIA, mid + "_story.jpg")
        montar_foto(orig, texto, out)
        t = agendar_em({"tipo": "story", "imagem": URL_MIDIA + os.path.basename(out) + f"?v={int(time.time())}", "produtos": produtos, "origem": mid}, antes.get("story"), r)
        agendados.append(("story", t))
        previa = URL_MIDIA + os.path.basename(out) + f"?v={int(time.time())}"
    r["agendados"] = [(k, t.isoformat() if t else None) for k, t in agendados]
    r["pecas"] = [p["id"] for p in pecas if p.get("id")]
    r["pendente"] = False
    quando = ", ".join(f"{'Reel' if k == 'reel' else 'Story'} {t:%d/%m às %H:%M}" for k, t in agendados if t) or "não coube hoje (só posto no dia em que você manda)"
    conferir = bool(a.get("conferir")) and manual is None
    obs = (a.get("obs") or "").split(". ")[0].strip()[:140] if conferir else ""
    api("marcar", {"id": mid, "status": "agendado", "resultado": quando, "mini": r.get("mini"), "previa": previa, "tipo_post": "video" if video else "foto",
                   "texto": texto, "legenda": legenda if any(k == "reel" for k, _ in agendados) else None,
                   "conferir": conferir, "obs": obs,
                   "quando": next((t.isoformat() for k, t in agendados if t), None)})
    log("OK", mid, quando, "(texto dela)" if manual is not None else "")


# ---------------- agenda ----------------
def horarios_ocupados(dia):
    out = []
    for arq in (os.path.join(REPO, "fila", f"{dia}.json"), os.path.join(EXTRA, f"{dia}.json")):
        for it in ler(arq, []):
            out.append(datetime.fromisoformat(it["quando"]))
    return sorted(out)


# horários nobres do perfil: o material do dia é espalhado por eles (não sai tudo de uma vez)
# a Joseane já costuma ter ~20 stories por dia: grade a cada 40 min das 8h30 às 22h (21 horários)
GRADE = [f"{(510 + 40 * i) // 60:02d}:{(510 + 40 * i) % 60:02d}" for i in range(21)]
MAX_DIA = 20          # posts automáticos por dia (stories + reels), abaixo do limite da Meta
MAX_REELS_DIA = 3
INTERVALO_MIN = 30    # minutos entre um post e outro
GRADE_REEL = ["12:00", "19:45", "18:45", "21:40"]


def ritmo():
    """O que os números ensinaram: quantos posts por dia e os horários que mais alcançam (vem do metricas.py)."""
    ap = ler(os.path.join(DATA, "aprendizado_metricas.json"), {})
    maximo = int(ap.get("max_dia") or MAX_DIA)
    boas = ap.get("melhores_horas") or []
    grade = sorted(GRADE, key=lambda hm: (0 if int(hm[:2]) in boas[:6] else 1, hm)) if boas else GRADE
    return maximo, grade


def dia_de(r):
    em = (r or {}).get("em")
    return datetime.fromtimestamp(em, BRT).date() if em else datetime.now(BRT).date()


def pecas_perto(t, pecas, dia):
    """Já tem post com a mesma peça a menos de 90 min deste horário? (para alternar as peças)"""
    if not pecas:
        return False
    for it in ler(os.path.join(EXTRA, f"{dia}.json"), []):
        if abs((datetime.fromisoformat(it["quando"]) - t).total_seconds()) < 90 * 60 and pecas & {p.get("id") for p in it.get("produtos") or [] if p.get("id")}:
            return True
    return False


def proximo_horario(prioridade=False, reel=False, pecas=None, dia_material=None):
    """(15/12/2026, regra da Joseane) Só no MESMO dia em que ela mandou o material, alternando as peças:
    nada de material de ontem hoje, nem a mesma peça em seguida."""
    agora = datetime.now(BRT)
    maximo, grade = ritmo()
    dia_material = dia_material or agora.date()
    if dia_material != agora.date():
        return None
    for alternar in (True, False):
      for k in (0,):
        dia = (agora + timedelta(days=k)).date()
        ocup = horarios_ocupados(dia.isoformat())
        do_dia = ler(os.path.join(EXTRA, f"{dia}.json"), []) + ler(os.path.join(REPO, "fila", f"{dia}.json"), [])
        if len(do_dia) >= maximo and not prioridade:
            continue
        if reel and len([x for x in do_dia if x.get("tipo") in ("reel", "carrossel", "feed")]) >= MAX_REELS_DIA:
            continue
        base = datetime.combine(dia, datetime.min.time(), BRT)
        for hm in (GRADE_REEL if reel else []) + grade:
            h_, m_ = map(int, hm.split(":"))
            t = base.replace(hour=h_, minute=m_)
            if t >= agora + timedelta(minutes=12) and all(abs((t - o).total_seconds()) >= INTERVALO_MIN * 60 for o in ocup) and not (alternar and pecas_perto(t, pecas, dia)):
                return t
        ini = base.replace(hour=8)
        fim = ini.replace(hour=22)
        t = max(ini, agora + timedelta(minutes=12))
        t = t.replace(minute=(t.minute // 5) * 5, second=0, microsecond=0)
        while t <= fim:
            if all(abs((t - o).total_seconds()) >= INTERVALO_MIN * 60 for o in ocup) and not (alternar and pecas_perto(t, pecas, dia)):
                return t
            t += timedelta(minutes=5)
    return None


def agendar(item, prioridade=False, dia_material=None):
    pecas = {p.get("id") for p in item.get("produtos") or [] if p.get("id")}
    t = proximo_horario(prioridade, reel=item.get("tipo") == "reel", pecas=pecas, dia_material=dia_material)
    if not t:
        return None
    item["quando"] = t.isoformat(timespec="minutes")
    arq = os.path.join(EXTRA, f"{t.date().isoformat()}.json")
    lista = ler(arq, [])
    lista.append(item)
    lista.sort(key=lambda x: x["quando"])
    gravar(arq, lista)
    return t


def limpar_fora_do_dia(reg):
    """(15/12/2026) Regra da Joseane: o que ainda vai ao ar é só material do próprio dia, um post por material e
    sem repetir. Tira da agenda o que sobrou de outro dia e o segundo post do mesmo material."""
    agora = datetime.now(BRT).isoformat(timespec="minutes")
    for f in sorted(os.listdir(EXTRA)):
        if not f.endswith(".json") or f[:10] < agora[:10]:
            continue
        arq = os.path.join(EXTRA, f)
        lista = ler(arq, [])
        vistos, nova = set(), []
        for x in lista:
            o = str(x.get("origem") or "").replace("serie-", "")
            if x.get("quando", "") > agora:
                r = reg.get(o)
                if (r and dia_de(r).isoformat() != x["quando"][:10]) or o in vistos:
                    log("fora da regra, saiu da agenda:", x.get("tipo"), o, x["quando"])
                    continue
            vistos.add(o)
            nova.append(x)
        if len(nova) != len(lista):
            gravar(arq, nova)


# ---------------- processamento ----------------
def baixar(info):
    ext = os.path.splitext(info.get("nome", ""))[1].lower() or (".mp4" if "video" in info.get("tipo", "") else ".jpg")
    destino = os.path.join(ORIG, info["id"] + ext)
    if os.path.exists(destino) and os.path.getsize(destino) >= info.get("tamanho", 0) * 0.98:
        return destino
    with open(destino + ".part", "wb") as f:
        for n in range(info["partes"]):
            f.write(api(f"parte?id={info['id']}&n={n}", cru=True, timeout=180))
    os.replace(destino + ".part", destino)
    return destino


def miniatura(orig, video, mid):
    """Miniatura para o app mostrar de qual foto/vídeo a Alice está falando."""
    out = os.path.join(MIDIA, mid + "_mini.jpg")
    try:
        if not os.path.exists(out):
            if video:
                run(["ffmpeg", "-y", "-v", "error", "-ss", "1", "-i", orig, "-frames:v", "1", "-vf", "scale=360:-2", out])
            else:
                im = ImageOps.exif_transpose(Image.open(orig)).convert("RGB")
                im.thumbnail((360, 640))
                im.save(out, quality=80)
        return URL_MIDIA + os.path.basename(out)
    except Exception:
        return None


def desagendar(mid):
    """Tira da fila os posts ainda não publicados deste material (para refazer com a resposta nova)."""
    agora = datetime.now(BRT).isoformat(timespec="minutes")
    for f in os.listdir(EXTRA):
        if not f.endswith(".json"):
            continue
        arq = os.path.join(EXTRA, f)
        lista = ler(arq, [])
        nova = [x for x in lista if not (x.get("origem") == mid and x.get("quando", "") > agora)]
        if len(nova) != len(lista):
            gravar(arq, nova)


def corrigir_texto(t):
    """Garantia final de português correto nas artes (a IA já é instruída; isto pega o que escapar)."""
    if not t:
        return t
    import re as _re
    for a, b in ((r"\bpros\b", "para os"), (r"\bpras\b", "para as"), (r"\bpro\b", "para o"), (r"\bpra\b", "para"),
                 (r"\bPro\b", "Para o"), (r"\bPra\b", "Para"), (r"\btá\b", "está"), (r"\bTá\b", "Está"),
                 (r"\bChama no direct\b", "Chame no direct"), (r"\bchama no direct\b", "chame no direct")):
        t = _re.sub(a, b, t)
    return t


# ---------------- material repetido ----------------
def impressao_visual(orig, video):
    """dHash 16x16 da foto (ou do quadro de 1 s do vídeo): mesmo material com outro nome dá quase o mesmo número."""
    if video:
        b = subprocess.run(["ffmpeg", "-v", "error", "-ss", "1", "-i", orig, "-frames:v", "1", "-vf", "scale=320:-2", "-f", "image2", "-c:v", "mjpeg", "-"], capture_output=True).stdout
        im = Image.open(io.BytesIO(b))
    else:
        im = ImageOps.exif_transpose(Image.open(orig))
    g = im.convert("L").resize((17, 16), Image.LANCZOS)
    px = list(g.tobytes())
    bits = 0
    for y in range(16):
        for x in range(16):
            bits = (bits << 1) | (1 if px[y * 17 + x] > px[y * 17 + x + 1] else 0)
    return f"{bits:064x}"


def repetido_de(mid, r, reg):
    if not r.get("hash"):
        return None
    h = int(r["hash"], 16)
    for oid, o in reg.items():
        if oid != mid and not o.get("hash") and o.get("orig") and os.path.exists(o["orig"]) and o.get("tipo"):
            try:
                o["hash"] = impressao_visual(o["orig"], o["tipo"] == "video")
            except Exception:
                pass
        if oid == mid or not o.get("hash") or o.get("tipo") != r.get("tipo") or o.get("repetido") or o.get("em", 0) > r.get("em", 0):
            continue
        if time.time() - o.get("em", 0) > 14 * 86400:
            continue
        if bin(h ^ int(o["hash"], 16)).count("1") <= 18:
            return oid
    return None


def recusar(info, r, reg, motivo, avisar=True):
    r["recusado"] = motivo
    r["pendente"] = False
    api("marcar", {"id": info["id"], "status": "recusado", "motivo": motivo, "mini": r.get("mini")})
    if avisar:
        api("avisar", {"texto": f"Alice aqui. Não postei um material que você mandou ({info.get('nome', 'arquivo')}): {motivo}. Se puder, grava de novo que eu edito e posto."})
    log("RECUSADO", info["id"], motivo)



# ---------------- limpeza e teto de 20 GB ----------------
def uso_bytes():
    total = 0
    for pasta in (ORIG, MIDIA):
        for f in os.listdir(pasta):
            try:
                total += os.path.getsize(os.path.join(pasta, f))
            except OSError:
                pass
    return total


def limpar(reg, estado_avisos):
    ids = sorted({pid for r in reg.values() for pid in r.get("pecas", [])})
    if ids:
        try:
            st = {x["id"]: x for x in api("status-pecas?ids=" + ",".join(ids[:150]))}
            for mid, r in list(reg.items()):
                ps = r.get("pecas") or []
                if ps and all(st.get(p, {}).get("status") not in ("disponivel",) for p in ps):
                    apagar_material(mid, r)
                    r["apagado"] = "peça vendida"
        except Exception as e:
            log("aviso limpeza:", e)
    uso = uso_bytes()
    if uso > TETO:
        for mid, r in sorted(reg.items(), key=lambda kv: kv[1].get("em", 0)):
            if uso <= TETO * 0.9:
                break
            if r.get("apagado"):
                continue
            uso -= apagar_material(mid, r)
            r["apagado"] = "teto de 20 GB"
    pct = uso / TETO * 100
    for nivel in (80, 95, 100):
        if pct >= nivel and estado_avisos.get(str(nivel)) != datetime.now(BRT).date().isoformat():
            api("avisar", {"texto": f"Alice aqui. O espaço do seu material está em {pct:.0f}% dos 20 GB. Já apaguei o que era de peça vendida; se precisar, apago também os mais antigos que já foram postados."})
            estado_avisos[str(nivel)] = datetime.now(BRT).date().isoformat()
            break


def apagar_material(mid, r):
    liberado = 0
    for f in [r.get("orig")] + [os.path.join(MIDIA, x) for x in os.listdir(MIDIA) if x.startswith(mid)]:
        if f and os.path.exists(f):
            liberado += os.path.getsize(f)
            os.remove(f)
    return liberado


def main():
    reg = ler(os.path.join(DATA, "material.json"), {})
    avisos = ler(os.path.join(DATA, "material_avisos.json"), {})
    try:
        pend = api("pendentes")
    except Exception as e:
        log("sem conexão com o app:", e)
        return
    # 1) traz os originais para cá e libera o espaço no app; texto editado por ela -> refaz
    for info in pend:
        r = reg.get(info["id"])
        if info.get("status") == "respondido" and r and r.get("orig") and os.path.exists(r["orig"]):
            r.update({"info": info, "pendente": True, "erros": 0})
            gravar(os.path.join(DATA, "material.json"), reg)   # salva antes de marcar: se cair no meio, não se perde
            api("marcar", {"id": info["id"], "status": "na_vps"})
            continue
        try:
            orig = baixar(info)
            reg[info["id"]] = {"orig": orig, "info": info, "em": time.time(), "pendente": True, "erros": 0}
            gravar(os.path.join(DATA, "material.json"), reg)
            api("marcar", {"id": info["id"], "status": "na_vps", "apagarPartes": True})
        except Exception as e:
            log("ERRO baixando", info.get("id"), e)
    try:
        limpar_fora_do_dia(reg)
    except Exception as e:
        log("aviso limpeza do dia:", e)
    # 2) monta e agenda (na ordem em que ela mandou)
    for mid, r in sorted(reg.items(), key=lambda kv: kv[1].get("em", 0)):
        if not r.get("pendente") or r.get("erros", 0) >= 3:
            continue
        try:
            processar(r["info"], reg)
        except Exception as e:
            log("ERRO", mid, e)
            r["erros"] = r.get("erros", 0) + 1
            if r["erros"] >= 3:
                r["pendente"] = False
                try:
                    api("marcar", {"id": mid, "status": "erro", "motivo": str(e)[:200]})
                except Exception:
                    pass
        gravar(os.path.join(DATA, "material.json"), reg)
    try:
        import metricas
        metricas.main(enviar=lambda rota, corpo: api(rota, corpo), ler_api=lambda rota: api(rota))
    except Exception as e:
        log("aviso métricas:", e)
    if datetime.now(BRT).minute < 5:
        limpar(reg, avisos)
        gravar(os.path.join(DATA, "material.json"), reg)
        gravar(os.path.join(DATA, "material_avisos.json"), avisos)


if __name__ == "__main__":
    main()
