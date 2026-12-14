"""Material do dia da Dematé Store (roda na VPS, ao lado do publicador).
1. Busca no app da Joseane os arquivos que ela enviou (fotos, vídeos, catálogos de fornecedor) e guarda o ORIGINAL aqui.
2. Confere qualidade (resolução, nitidez, luz). Material fraco não vai ao ar: a Joseane recebe um aviso para regravar.
3. A IA (no app) identifica a peça pelo catálogo e ouve a fala do vídeo; o preço vem sempre do site.
4. Edita: story 1080x1920 com texto legível e marca; vídeo com a fala dela (ou trilha se não falar); reel quando ela fala da peça.
5. Agenda no meio da fila programada (mín. 40 min entre posts, 8h-22h, até 20 automáticos/dia (3 reels)) em /data/extra/AAAA-MM-DD.json,
   que o publicador lê. Os arquivos editados ficam em /data/midia e são servidos em https://srv2109037.hstgr.cloud/dm/.
6. Limpa: peça vendida -> apaga o material dela; teto de 20 GB com avisos em 80/95/100%."""
import base64, io, json, os, random, shutil, subprocess, sys, time, urllib.request
from datetime import datetime, timedelta, timezone

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps, ImageStat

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


# ---------------- fontes / desenho ----------------
def serif(sz, w="Medium"):
    # Playfair: serifa elegante e legível, com acentos corretos (a Cormorant deixava o circunflexo estranho)
    return ImageFont.truetype(os.path.join(FONTES, "PlayfairDisplay-%s.ttf" % ("600" if w == "SemiBold" else "500")), sz)


def inter(sz, w="Regular"):
    return ImageFont.truetype(os.path.join(FONTES, f"Inter-{w}.otf"), sz)


def brl(v):
    v = float(v)
    return "R$ " + (f"{v:,.0f}" if v == int(v) else f"{v:,.2f}").replace(",", "X").replace(".", ",").replace("X", ".")


def espacado(d, cx, y, txt, font, fill, gap=6):
    larg = sum(d.textlength(c, font=font) for c in txt) + gap * (len(txt) - 1)
    x = cx - larg / 2
    for c in txt:
        d.text((x, y), c, font=font, fill=fill)
        x += d.textlength(c, font=font) + gap


def nome_curto(nome):
    """'Calça Jeans Reta Cintura Alta' -> 'Calça jeans'; 'Regata Básica' -> 'Regata básica'."""
    if not nome:
        return "Peça"
    ps = nome.split()
    out = ps[0].capitalize()
    if len(ps) > 1 and ps[1].lower() not in ("de", "da", "do", "em", "com", "e") and len(ps[1]) <= 9:
        out += " " + ps[1].lower()
    return out


def lista_tamanhos(t):
    t = [str(x).strip() for x in (t or []) if str(x).strip()]
    if not t:
        return ""
    return "Tam. " + (t[0] if len(t) == 1 else ", ".join(t[:-1]) + " e " + t[-1])


def linhas_preco(pecas):
    """Preço é sempre POR PEÇA e sempre com o nome da peça, mesmo quando é uma só:
    'Calça jeans  R$ 330  ·  Tam. 36 e 40'. Nunca um número solto que deixe dúvida."""
    out = []
    for p in pecas[:3]:
        v = f"de {brl(p['preco'])} por {brl(p['promo'])}" if p.get("promo") else brl(p["preco"])
        tam = lista_tamanhos(p.get("tamanhos"))
        out.append(f"{nome_curto(p.get('nome'))}  {v}" + (f"  ·  {tam}" if tam else ""))
    return out


ALTURA_LINHA = {"selo": 54, "titulo": 104, "preco": 62, "linha": 58, "chamada": 58}


def altura_texto(spec, estilo="noite"):
    pecas = spec.get("pecas") or []
    n = sum([54 if spec.get("selo") and estilo != "minimal" else 0, 104 if (spec.get("titulo") or pecas) else 0,
             62 * len(linhas_preco(pecas)) if pecas else (58 if spec.get("linha") else 0), 58 if spec.get("chamada") else 0])
    return n + 86


# estilos da arte: variam para o perfil não ficar repetitivo; as métricas dizem qual alcança mais
ESTILOS = ["noite", "areia", "minimal"]


def escolher_estilo():
    """Explora e aproveita: 65% o estilo que mais alcança (se já houver números), 35% varia."""
    ap = ler(os.path.join(DATA, "aprendizado_metricas.json"), {})
    est = ap.get("estilos") or {}
    melhores = sorted((k for k in est if k in ESTILOS), key=lambda k: -est[k])
    ultimos = ler(os.path.join(DATA, "estilos_recentes.json"), [])
    if melhores and random.random() < 0.65:
        e = melhores[0]
    else:
        opcoes = [x for x in ESTILOS if x not in ultimos[-1:]] or ESTILOS
        e = random.choice(opcoes)
    gravar(os.path.join(DATA, "estilos_recentes.json"), (ultimos + [e])[-10:])
    return e


def camada_texto(spec, so_marca=False, posicao="base", estilo="noite"):
    """PNG transparente 1080x1920 com degradê só na faixa do texto e textos legíveis.
    posicao: 'base' (rodapé), 'topo' (alto da tela) ou 'faixa' (rodapé sobre a faixa livre abaixo da foto)."""
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    linhas = []
    pecas = spec.get("pecas") or []
    claro = estilo == "areia" and posicao == "faixa"
    if not so_marca:
        if spec.get("selo") and estilo != "minimal":
            linhas.append(("selo", spec["selo"].upper()[:28]))
        titulo = "" if spec.get("sem_titulo") else (spec.get("titulo") or (pecas[0]["nome"] if pecas else ""))
        if titulo:
            linhas.append(("titulo", titulo[:34]))
        if pecas:
            for t in linhas_preco(pecas):
                linhas.append(("preco", t))
        elif spec.get("linha"):
            linhas.append(("linha", spec["linha"][:48]))
        if spec.get("chamada"):
            linhas.append(("chamada", spec["chamada"][:40]))
    altura = ALTURA_LINHA
    total = sum(altura[k] for k, _ in linhas) + 86
    topo = 150 if posicao == "topo" else H - total - 110
    g = Image.new("L", (1, H))
    for y in range(H):
        if posicao == "topo":
            t = max(0, ((topo + total + 260) - y) / (topo + total + 260))
        else:
            t = max(0, (y - (topo - 280)) / (H - (topo - 280)))
        g.putpixel((0, y), int(200 * (t ** 1.15)))
    sombra = Image.new("RGBA", (W, H), (246, 240, 232, 255) if claro else (10, 8, 8, 255))
    sombra.putalpha(g.resize((W, H)).point(lambda a: min(255, int(a * 1.25))) if claro else g.resize((W, H)))
    img = Image.alpha_composite(img, sombra)
    txt = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(txt)
    COR = (34, 30, 27, 255) if claro else (255, 255, 255, 255)
    COR2 = (90, 80, 70, 255) if claro else (245, 245, 245, 255)
    OURO = (128, 96, 52, 255)
    y = topo
    for k, t in linhas:
        if k == "selo":
            espacado(d, W / 2, y, t, inter(25, "SemiBold"), OURO if claro else COR, gap=7)
        elif k == "titulo":
            d.text((W / 2, y), t, font=serif(66 if len(t) <= 22 else 54, "Medium"), fill=COR, anchor="ma")
        elif k == "preco":
            d.text((W / 2, y), t, font=inter(40, "Medium"), fill=COR, anchor="ma")
        elif k == "linha":
            d.text((W / 2, y), t, font=inter(34, "Regular"), fill=COR2, anchor="ma")
        elif k == "chamada":
            d.text((W / 2, y + 4), t, font=inter(32, "Medium"), fill=COR, anchor="ma")
        y += altura[k]
    if posicao == "topo":
        # marca discreta no rodapé
        espacado(d, W / 2, H - 120, "DemateStore", serif(38, "SemiBold"), COR, gap=1)
    else:
        d.line((W / 2 - 40, y + 18, W / 2 + 40, y + 18), fill=(OURO if claro else (255, 255, 255, 230)), width=2)
        espacado(d, W / 2, y + 34, "DemateStore", serif(39, "SemiBold"), COR, gap=1)
    if not claro:
        som = txt.filter(ImageFilter.GaussianBlur(3))
        som2 = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        som2.putalpha(som.getchannel("A").point(lambda a: int(a * 0.6)))
        img = Image.alpha_composite(img, som2)
    return Image.alpha_composite(img, txt)


def foto_cheia(caminho, faixa=0):
    """Foto ocupando o story; com faixa>0 a foto sobe e deixa um rodapé livre (fundo desfocado da própria foto) para o texto."""
    im = ImageOps.exif_transpose(Image.open(caminho)).convert("RGB")
    r_im, r_tela = im.width / im.height, W / H
    if faixa:
        alt = H - faixa
        alvo_r = W / alt
        # recorta em volta da pessoa (sem teto/chão sobrando) e completa com o fundo da própria foto
        # até a proporção da área: a foto ocupa a largura toda, maior e mais nítida, sem bordas desfocadas
        iw, ih = im.size
        x0, y0, x1, y1 = 0, 0, iw, ih
        m = mascara_pessoa(im)
        if m is not None:
            import numpy as np
            a = np.asarray(m.convert("L")) > 110
            ys, xs = np.where(a.any(axis=1))[0], np.where(a.any(axis=0))[0]
            if len(ys) and len(xs):
                y0 = max(0, ys[0] - int(0.03 * ih))
                y1 = min(ih, ys[-1] + int(0.012 * ih))
                x0 = max(0, xs[0] - int(0.06 * iw))
                x1 = min(iw, xs[-1] + int(0.06 * iw))
        cw, ch = x1 - x0, y1 - y0
        if cw / ch < alvo_r:      # estreito: abre para os lados com o fundo
            falta = ch * alvo_r - cw
            x0 = max(0, x0 - falta / 2)
            x1 = min(iw, x0 + ch * alvo_r)
            x0 = max(0, x1 - ch * alvo_r)
        else:                     # largo: abre para cima/baixo
            falta = cw / alvo_r - ch
            y0 = max(0, y0 - falta * 0.6)
            y1 = min(ih, y0 + cw / alvo_r)
            y0 = max(0, y1 - cw / alvo_r)
        fgc = im.crop((int(x0), int(y0), int(x1), int(y1)))
        esc = min(W / fgc.width, alt / fgc.height)
        fg = fgc.resize((round(fgc.width * esc), round(fgc.height * esc)), Image.LANCZOS)
        esc_bg = max(W / iw, H / ih)
        bg = im.resize((round(iw * esc_bg), round(ih * esc_bg))).crop((0, 0, W, H)).filter(ImageFilter.GaussianBlur(45))
        bg.paste(fg, ((W - fg.width) // 2, 0))
        # passagem suave da foto para a faixa do texto
        g = Image.new("L", (1, H), 0)
        for yy in range(max(0, fg.height - 140), fg.height):
            g.putpixel((0, yy), int(255 * (yy - (fg.height - 140)) / 140))
        for yy in range(fg.height, H):
            g.putpixel((0, yy), 255)
        faixa_bg = bg.filter(ImageFilter.GaussianBlur(10))
        bg = Image.composite(faixa_bg, bg, g.resize((W, H)))
        return bg
    if abs(r_im - r_tela) / r_tela < 0.12:
        return ImageOps.fit(im, (W, H), Image.LANCZOS, centering=(0.5, 0.42))
    esc = max(W / im.width, H / im.height)
    bg = im.resize((round(im.width * esc), round(im.height * esc))).crop((0, 0, W, H)).filter(ImageFilter.GaussianBlur(45))
    esc = min(W / im.width, H / im.height)
    fg = im.resize((round(im.width * esc), round(im.height * esc)), Image.LANCZOS)
    bg.paste(fg, ((W - fg.width) // 2, (H - fg.height) // 2))
    return bg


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
    j = json.loads(run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height:stream_tags=rotate:format=duration", "-of", "json", video]))
    v = next((s for s in j["streams"] if s["codec_type"] == "video"), {})
    w, h = v.get("width", 0), v.get("height", 0)
    if str((v.get("tags") or {}).get("rotate", "0")) in ("90", "270"):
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
def editar_foto(orig, spec, saida, posicao="base", estilo="noite"):
    if posicao == "faixa":
        base = foto_cheia(orig, faixa=altura_texto(spec, estilo) + 115).convert("RGBA")
    else:
        base = foto_cheia(orig).convert("RGBA")
    Image.alpha_composite(base, camada_texto(spec, posicao=posicao, estilo=estilo)).convert("RGB").save(saida, quality=95)


# ---------------- modelo tela cheia (padrão) ----------------
def _quebra(d, t, f, larg):
    ls, cur = [], ""
    for p in t.split():
        n = (cur + " " + p).strip()
        if d.textlength(n, font=f) <= larg or not cur:
            cur = n
        else:
            ls.append(cur)
            cur = p
    if cur:
        ls.append(cur)
    return ls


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


def _linhas_texto(d, spec, larg, estilo):
    k = max(0.7, min(1.0, larg / 380))
    f_tit, f_pre, f_cha, f_selo = serif(int(64 * k), "Medium"), inter(int(40 * k), "Medium"), inter(int(33 * k), "Regular"), inter(int(28 * k), "SemiBold")
    linhas = []
    if spec.get("selo") and estilo != "minimal":
        linhas.append(("selo", spec["selo"].upper()[:26], f_selo, int(50 * k)))
    titulo = spec.get("titulo") or ((spec.get("pecas") or [{}])[0].get("nome") or "")
    for l in _quebra(d, titulo[:40], f_tit, larg)[:3]:
        linhas.append(("tit", l, f_tit, int(74 * k)))
    linhas.append(("esp", "", None, 10))
    pcs = spec.get("pecas") or []
    for p in pcs[:3]:
        tam_txt = " ".join(p.get("tamanhos") or [])
        nome = (nome_curto(p.get("nome")) + " ") if len(pcs) > 1 else ""
        t = f"{nome}{brl(p.get('promo') or p['preco'])}" + (f" · {tam_txt}" if tam_txt else "")
        tam = int(40 * k)
        while tam > 31 and d.textlength(t, font=inter(tam, "Medium")) > larg:
            tam -= 1
        if d.textlength(t, font=inter(tam, "Medium")) > larg:
            return None, 0
        if p.get("promo"):
            linhas.append(("pre", t, inter(tam, "Medium"), int(tam * 1.15)))
            linhas.append(("antes", f"de {brl(p['preco'])}", inter(int(tam * 0.75), "Regular"), int(tam * 1.25)))
        else:
            linhas.append(("pre", t, inter(tam, "Medium"), int(tam * 1.35)))
    if not pcs and spec.get("linha"):
        for l in _quebra(d, spec["linha"][:60], f_pre, larg):
            linhas.append(("pre", l, f_pre, int(54 * k)))
    if spec.get("chamada"):
        linhas.append(("cha", spec["chamada"][:40], f_cha, int(56 * k)))
    linhas.append(("marca", "DemateStore", serif(int(34 * k), "SemiBold"), int(64 * k)))
    return linhas, sum(a for *_, a in linhas)


def tela_cheia(orig, spec, saida, estilo="noite", pes=False, corpo=None):
    """Foto em tela cheia (como sai da câmera). Corta só teto/chão sobrando, nunca a cabeça nem a peça.
    O texto vai onde a máscara da pessoa mostra fundo livre, com sombra suave só atrás das letras."""
    import numpy as np
    im = ImageOps.exif_transpose(Image.open(orig)).convert("RGB")
    iw, ih = im.size
    m = mascara_pessoa(im)
    if m is None:
        return False
    ma = np.asarray(m.convert("L")) > 110
    linhas_p = np.where(ma.any(axis=1))[0]
    if not len(linhas_p):
        return False
    y0c, y1c = linhas_p[0] / ih, linhas_p[-1] / ih
    if isinstance(corpo, list) and len(corpo) == 4:
        # a IA vê pés/barra que a máscara às vezes perde (roupa clara no chão claro)
        try:
            y0c, y1c = min(y0c, float(corpo[1])), max(y1c, float(corpo[3]))
        except (TypeError, ValueError):
            pass
    toca_baixo = y1c > 0.985 and not pes
    alvo = iw * H / W
    if alvo <= ih and ((y1c - y0c) * ih + 0.06 * ih <= alvo or toca_baixo):
        topo = max(0, min(y0c * ih - 0.045 * ih, ih - alvo))
        caixa = (0, int(topo), iw, int(topo + alvo))
        base = im.crop(caixa).resize((W, H), Image.LANCZOS)
        mc = m.crop(caixa).resize((W, H))
    else:
        base = foto_cheia(orig)
        esc = min(W / iw, H / ih)
        mc = Image.new("L", (W, H), 0)
        mm = m.resize((round(iw * esc), round(ih * esc)))
        mc.paste(mm, ((W - mm.width) // 2, (H - mm.height) // 2))
    # pessoa + folga (celular, cabelo, braço)
    mcd = np.asarray(mc.convert("L").filter(ImageFilter.MaxFilter(9)).resize((W // 4, H // 4))) > 60
    if _tela_cheia_compor(base, mcd, spec, saida, estilo):
        return True
    # pouco espaço: versão enxuta (sem selo e sem chamada), ainda com preço por peça
    enxuto = dict(spec, selo=None, chamada=None)
    return _tela_cheia_compor(base, mcd, enxuto, saida, "minimal")


def _tela_cheia_compor(base, mcd, spec, saida, estilo):
    import numpy as np
    # dilata a máscara em ~40 px (10 px na escala 1/4)
    pad = np.pad(mcd, 8)
    dil = np.zeros_like(mcd)
    for dy in range(-8, 9, 2):
        for dx in range(-8, 9, 2):
            dil |= pad[8 + dy:8 + dy + mcd.shape[0], 8 + dx:8 + dx + mcd.shape[1]]
    txt = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(txt)
    melhor = None
    for lado in ("esquerda", "direita"):
        for y_top in range(180, H - 380, 40):
            for larg_try in (440, 400, 360, 320, 280, 250):
                linhas, total = _linhas_texto(d, spec, larg_try, estilo)
                if not linhas or y_top + total > H - 250:
                    continue
                r0, r1 = (y_top - 40) // 4, (y_top + total + 30) // 4
                if lado == "esquerda":
                    c0, c1 = 54 // 4 - 4, (54 + larg_try) // 4 + 4
                else:
                    c0, c1 = (W - 54 - larg_try) // 4 - 4, (W - 54) // 4 + 4
                if dil[max(0, r0):r1, max(0, c0):c1].any():
                    continue
                # prefere letras maiores e o bloco na altura do peito/cintura (~35-55% da tela)
                nota = larg_try - abs((y_top + total / 2) / H - 0.45) * 400
                if not melhor or nota > melhor[0]:
                    melhor = (nota, lado, y_top, larg_try, linhas, total)
                break
    if not melhor:
        return False
    _, lado, y, larg, linhas, total = melhor
    x_ini, x_fim = (54, 54 + larg) if lado == "esquerda" else (W - 54 - larg, W - 54)
    al, xa = ("la", x_ini) if lado == "esquerda" else ("ra", x_fim)
    # sombra suave só atrás do bloco
    sh = Image.new("L", (W, H), 0)
    bx0, bx1 = (x_ini - 60, x_ini + larg + 60) if lado == "esquerda" else (x_fim - larg - 60, x_fim + 60)
    ImageDraw.Draw(sh).rounded_rectangle((bx0, y - 50, bx1, y + total + 40), 70, fill=175)
    sh = sh.filter(ImageFilter.GaussianBlur(60))
    camada = Image.new("RGBA", (W, H), (12, 10, 9, 255))
    camada.putalpha(sh)
    BR, OU = (255, 255, 255, 255), (236, 214, 170, 255)
    for k, t, f, a in linhas:
        if k == "selo":
            d.text((xa, y), t, font=f, fill=OU, anchor=al)
        elif k in ("tit", "pre"):
            d.text((xa, y), t, font=f, fill=BR, anchor=al)
        elif k == "antes":
            w_ = d.textlength(t, font=f)
            xx = xa if al == "la" else xa - w_
            d.text((xx, y), t, font=f, fill=(225, 218, 208, 255), anchor="la")
            hy = y + f.size * 0.62
            d.line((xx, hy, xx + w_, hy), fill=(225, 218, 208, 255), width=2)
        elif k == "cha":
            d.text((xa, y + 8), t, font=f, fill=(244, 240, 234, 255), anchor=al)
        elif k == "marca":
            w_ = sum(d.textlength(ch, font=f) + 1 for ch in t) - 1
            x0m = xa if al == "la" else xa - w_
            d.line((x0m, y + 14, x0m + 60, y + 14) if al == "la" else (xa - 60, y + 14, xa, y + 14), fill=(236, 214, 170, 230), width=2)
            espacado(d, x0m + w_ / 2, y + 24, t, f, (255, 255, 255, 240), gap=1)
        y += a
    som = txt.filter(ImageFilter.GaussianBlur(3))
    s2 = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    s2.putalpha(som.getchannel("A").point(lambda v: int(v * 0.6)))
    out = Image.alpha_composite(Image.alpha_composite(base.convert("RGBA"), camada), s2)
    Image.alpha_composite(out, txt).convert("RGB").save(saida, quality=95)
    return True


def trilha():
    pasta = os.path.join(REPO, "trilhas")
    op = [f for f in os.listdir(pasta) if f.endswith(".mp3")]
    return os.path.join(pasta, random.choice(op))


# ---------------- legendas da fala (palavra por palavra, estilo premium) ----------------
def _t(seg):
    h, r = divmod(max(0.0, seg), 3600)
    m, s_ = divmod(r, 60)
    return f"{int(h)}:{int(m):02d}:{s_:05.2f}"


def legenda_ass(palavras, saida, ate, inicio=0.0):
    """Legenda calma e legível: a frase aparece inteira (até 2 linhas curtas), fica parada no mesmo lugar
    (terço de baixo, acima da marca e fora dos botões do Instagram) e só troca quando a próxima frase começa.
    Cada frase fica pelo menos 1,6 s na tela; frases curtas demais juntam com a seguinte. Nada pula nem cresce."""
    ps = [p for p in (palavras or []) if p.get("p", "").strip() and inicio <= p.get("i", 0) < ate]
    if not ps:
        return None
    grupos, atual = [], []
    for p in ps:
        letras = sum(len(q["p"].strip()) + 1 for q in atual) + len(p["p"].strip())
        fim_frase = atual and atual[-1]["p"].strip()[-1:] in ".!?,"
        if atual and (letras > 30 or p["i"] - atual[-1]["f"] > 0.9 or (fim_frase and len(atual) >= 2)):
            grupos.append(atual)
            atual = []
        atual.append(p)
    if atual:
        grupos.append(atual)
    # linha não termina em palavra pequena ("e", "de", "com"...): ela passa para a linha seguinte
    PEQ = {"e", "a", "o", "as", "os", "de", "da", "do", "das", "dos", "com", "para", "que", "um", "uma", "em", "no", "na", "por", "ou", "se", "meu", "minha"}
    for i in range(len(grupos) - 1):
        while len(grupos[i]) > 1 and grupos[i][-1]["p"].strip().lower() in PEQ:
            grupos[i + 1].insert(0, grupos[i].pop())
    # junta frase curta (menos de 1,6 s) com a próxima, se couber
    juntos = []
    for g in grupos:
        if juntos and juntos[-1][-1]["p"].strip()[-1:] not in ".!?" and (juntos[-1][-1]["f"] - juntos[-1][0]["i"] < 1.6) and sum(len(q["p"].strip()) + 1 for q in juntos[-1] + g) <= 32:
            juntos[-1] = juntos[-1] + g
        else:
            juntos.append(g)
    linhas = []
    for gi, g in enumerate(juntos):
        ini = g[0]["i"]
        prox = juntos[gi + 1][0]["i"] if gi + 1 < len(juntos) else ate
        fim = min(max(g[-1]["f"] + 0.5, ini + 1.3), prox, ate)
        if fim <= ini:
            continue
        palavras_g = [q["p"].strip() for q in g]
        texto = corrigir_texto(" ".join(palavras_g))  # legenda em português correto ("pra" vira "para")
        linhas.append(f"Dialogue: 0,{_t(ini)},{_t(fim)},Fala,,0,0,0,,{{\\fad(150,120)}}{texto}")
    cab = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 2

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Fala,Inter Medium,46,&H00FFFFFF,&H00FFFFFF,&H50000000,&H96000000,0,0,0,0,100,100,0.3,0,1,1.2,2,2,70,70,330,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    open(saida, "w", encoding="utf-8").write(cab + "\n".join(linhas) + "\n")
    return saida


def marca_topo():
    """Marca pequena e discreta no alto do vídeo (nos vídeos falados o rodapé fica só para a legenda)."""
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    txt = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    espacado(ImageDraw.Draw(txt), W / 2, 96, "DemateStore", serif(30, "SemiBold"), (255, 255, 255, 215), gap=1)
    som = txt.filter(ImageFilter.GaussianBlur(3))
    s2 = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    s2.putalpha(som.getchannel("A").point(lambda a: int(a * 0.55)))
    return Image.alpha_composite(Image.alpha_composite(img, s2), txt)


def sombra_baixo(saida):
    """Escurece de leve só a parte de baixo (atrás da legenda e da marca), para ler bem em roupa ou fundo claro."""
    import numpy as np
    y = np.arange(H, dtype=np.float32) / H
    a = np.clip((y - 0.62) / 0.16, 0, 1) ** 1.4 * 120 + np.clip((y - 0.78) / 0.22, 0, 1) * 50
    arr = np.zeros((H, W, 4), dtype=np.uint8)
    arr[:, :, 3] = a.astype(np.uint8)[:, None]
    Image.fromarray(arr, "RGBA").save(saida)
    return saida


# ---------------- abertura com o título ATRÁS da pessoa (estilo dos reels que mais prendem) ----------------
def _camada_titulo_grande(titulo, escuro=False, centro=0.215, lado="meio"):
    """Título grande e elegante (2-3 linhas). lado: 'meio' (largura toda) ou 'esq'/'dir' (coluna livre ao lado dela)."""
    pal = titulo.split()
    if len(pal) <= 2:
        linhas_t = pal
    else:
        k = min(range(1, len(pal)), key=lambda k: abs(len(" ".join(pal[:k])) - len(" ".join(pal[k:]))))
        linhas_t = [" ".join(pal[:k]), " ".join(pal[k:])]
        if lado != "meio" and len(pal) >= 4:
            linhas_t = [" ".join(pal[i:i + 2]) for i in range(0, len(pal), 2)]
    larg = 960 if lado == "meio" else 560
    tam = 220
    while tam > 80:
        f = serif(tam, "SemiBold")
        if all(f.getbbox(l)[2] - f.getbbox(l)[0] <= larg for l in linhas_t):
            break
        tam -= 6
    f = serif(tam, "SemiBold")
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    alt = int(tam * 1.02)
    y = int(H * centro - alt * len(linhas_t) / 2)
    cor = (44, 34, 28, 245) if escuro else (250, 246, 240, 245)
    x, anc = {"meio": (W / 2, "ma"), "esq": (60, "la"), "dir": (W - 60, "ra")}[lado]
    for l in linhas_t:
        d.text((x, y), l, font=f, fill=cor, anchor=anc)
        y += alt
    som = img.filter(ImageFilter.GaussianBlur(12))
    s2 = Image.new("RGBA", (W, H), (255, 255, 255, 0) if escuro else (0, 0, 0, 0))
    s2.putalpha(som.getchannel("A").point(lambda a: int(a * (0.25 if escuro else 0.35))))
    return Image.alpha_composite(s2, img)


def abertura_atras(video_norm, titulo, saida, T=3.2):
    """Primeiros segundos: o título aparece grande ATRÁS dela (recorte da pessoa quadro a quadro)."""
    tmp = saida + "_q"
    os.makedirs(tmp, exist_ok=True)
    run(["ffmpeg", "-y", "-v", "error", "-t", f"{T}", "-i", video_norm, "-vf", "fps=30", "-q:v", "2", os.path.join(tmp, "%03d.jpg")])
    qs = sorted(f for f in os.listdir(tmp) if f.endswith(".jpg"))
    if not qs:
        return None
    # onde o título fica mais visível: testa alturas e mede quanto dele ela cobre (início, meio e fim da abertura)
    import numpy as np
    amostras = []
    for nome in (qs[0], qs[len(qs) // 2], qs[-1]):
        q = Image.open(os.path.join(tmp, nome)).convert("RGB")
        m = mascara_pessoa(q)
        if m is None:
            shutil.rmtree(tmp, ignore_errors=True)
            return None
        amostras.append((np.asarray(q.convert("L"), dtype=np.float32), np.asarray(m.convert("L")) > 110))
    melhor = None
    for lado in ("meio", "esq", "dir"):
        for centro in (0.14, 0.2, 0.27, 0.35, 0.45):
            letras = np.asarray(_camada_titulo_grande(titulo, False, centro, lado).getchannel("A")) > 180
            if not letras.any():
                continue
            cobre = max(float((letras & pm).sum()) / float(letras.sum()) for _, pm in amostras)
            if melhor is None or cobre < melhor[0]:
                melhor = (cobre, centro, letras, lado)
    if melhor is None or melhor[0] > 0.3:
        log("abertura: título ficaria escondido atrás dela, uso a abertura normal")
        shutil.rmtree(tmp, ignore_errors=True)
        return None
    _, centro, letras, lado = melhor
    g, pm = amostras[0]
    livre = letras & ~pm
    lum = float(g[livre].mean()) if livre.any() else float(g.mean())
    camada = _camada_titulo_grande(titulo, escuro=lum > 150, centro=centro, lado=lado)
    masc = None
    for i, nome in enumerate(qs):
        t = i / 30
        q = Image.open(os.path.join(tmp, nome)).convert("RGB")
        if i % 2 == 0 or masc is None:
            m = mascara_pessoa(q)
            if m is None:
                shutil.rmtree(tmp, ignore_errors=True)
                return None
            masc = m.convert("L").filter(ImageFilter.GaussianBlur(1.2))
        a = min(1.0, t / 0.45) * min(1.0, max(0.0, (T - t) / 0.35))
        dy = int((1 - min(1.0, t / 0.45)) * 40)
        txt = camada if dy == 0 else Image.new("RGBA", (W, H), (0, 0, 0, 0))
        if dy:
            txt.paste(camada, (0, dy))
        if a < 1:
            txt = txt.copy()
            txt.putalpha(txt.getchannel("A").point(lambda v, a=a: int(v * a)))
        fundo = Image.alpha_composite(q.convert("RGBA"), txt).convert("RGB")
        Image.composite(q, fundo, masc).save(os.path.join(tmp, nome), quality=93)
    run(["ffmpeg", "-y", "-v", "error", "-framerate", "30", "-i", os.path.join(tmp, "%03d.jpg"), "-c:v", "libx264", "-preset", "veryfast",
         "-crf", "18", "-pix_fmt", "yuv420p", saida])
    shutil.rmtree(tmp, ignore_errors=True)
    return saida


def video_com_abertura(orig, titulo, dur_out, base):
    """Normaliza o vídeo (1080x1920, luz) e troca os primeiros segundos pela abertura com o título atrás dela."""
    T = 3.2
    norm = base + ".n.mp4"
    run(["ffmpeg", "-y", "-v", "error", "-t", f"{dur_out:.2f}", "-i", orig, "-vf",
         f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1,fps=30,eq=brightness=0.03:contrast=1.04:saturation=1.05,unsharp=5:5:0.5",
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "17", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", norm])
    ab = abertura_atras(norm, titulo, base + ".ab.mp4", T)
    if not ab:
        return norm
    junto = base + ".j.mp4"
    tem_audio = sondar(norm)[3]
    run(["ffmpeg", "-y", "-v", "error", "-i", ab, "-i", norm, "-filter_complex",
         f"[1:v]trim=start={T},setpts=PTS-STARTPTS[r];[0:v][r]concat=n=2:v=1:a=0[v]", "-map", "[v]"] + (["-map", "1:a", "-c:a", "copy"] if tem_audio else []) +
        ["-c:v", "libx264", "-preset", "veryfast", "-crf", "17", "-pix_fmt", "yuv420p", junto])
    for f in (norm, ab):
        if os.path.exists(f):
            os.remove(f)
    return junto


def editar_video(orig, spec, saida, dur, com_fala, maximo=45, palavras=None, abertura=True, posicao="base"):
    dur_out = min(dur, maximo)
    pre = None
    if abertura and spec.get("titulo") and dur_out >= 6:
        try:
            pre = video_com_abertura(orig, spec["titulo"], dur_out, saida)
            if pre and pre.endswith(".j.mp4"):
                orig = pre
                spec = dict(spec, sem_titulo=True)
        except Exception as e:
            log("aviso abertura:", e)
    ov = saida + ".ov.png"
    marca = saida + ".marca.png"
    camada_texto(spec, posicao=posicao).save(ov)
    fade_txt = max(4.0, min(7.0, dur_out * 0.45))
    if com_fala and palavras:
        fade_txt = 3.6
        marca_topo().save(marca)
    else:
        camada_texto({}, so_marca=True).save(marca)
    vf = (f"[0:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1,fps=30,"
          + ("null[v0];" if spec.get("sem_titulo") else "eq=brightness=0.03:contrast=1.04:saturation=1.05,unsharp=5:5:0.5[v0];") +
          f"[1:v]format=rgba,fade=t=out:st={fade_txt:.1f}:d=0.8:alpha=1[t];"
          f"[2:v]format=rgba,fade=t=in:st={fade_txt + 0.6:.1f}:d=0.8:alpha=1[m];"
          f"[v0][t]overlay=0:0[v1];[v1][m]overlay=0:0[v]")
    ass = legenda_ass(palavras, saida + ".ass", dur_out, inicio=fade_txt + 0.3) if com_fala else None
    extra = []
    if ass:
        fontes = FONTES.replace("\\", "/").replace(":", "\\:")
        sb = sombra_baixo(saida + ".sb.png")
        extra = ["-loop", "1", "-t", f"{dur_out:.2f}", "-i", sb]
        vf = vf.replace("[v0][t]overlay=0:0[v1]", "[v0][3:v]overlay=0:0[v0b];[v0b][t]overlay=0:0[v1]")
        vf = vf[:-3] + f"[vl];[vl]ass='{ass}':fontsdir='{fontes}'[v]"
    cmd = ["ffmpeg", "-y", "-v", "error", "-t", f"{dur_out:.2f}", "-i", orig, "-loop", "1", "-t", f"{dur_out:.2f}", "-i", ov,
           "-loop", "1", "-t", f"{dur_out:.2f}", "-i", marca] + extra
    if com_fala:
        cmd += ["-filter_complex", vf + ";[0:a]loudnorm=I=-16:TP=-1.5,afade=t=out:st=" + f"{max(0, dur_out - 0.8):.2f}:d=0.8[a]",
                "-map", "[v]", "-map", "[a]"]
    else:
        cmd += ["-stream_loop", "-1", "-i", trilha(), "-filter_complex",
                vf + f";[3:a]volume=0.55,afade=t=in:d=0.6,afade=t=out:st={max(0, dur_out - 1.2):.2f}:d=1.2[a]", "-map", "[v]", "-map", "[a]"]
    cmd += ["-t", f"{dur_out:.2f}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "-r", "30",
            "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", saida]
    run(cmd)
    for f in (ov, marca, saida + ".ass", saida + ".sb.png", pre):
        if f and os.path.exists(f):
            os.remove(f)


def capa_de(video, saida, spec):
    b = subprocess.run(["ffmpeg", "-v", "error", "-ss", "1.0", "-i", video, "-frames:v", "1", "-f", "image2", "-c:v", "png", "-"], capture_output=True).stdout
    im = Image.open(io.BytesIO(b)).convert("RGBA")
    Image.alpha_composite(im, camada_texto(spec)).convert("RGB").save(saida, quality=92)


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


def proximo_horario(prioridade=False, reel=False):
    agora = datetime.now(BRT)
    maximo, grade = ritmo()
    for k in range(0, 4):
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
            if t >= agora + timedelta(minutes=12) and all(abs((t - o).total_seconds()) >= INTERVALO_MIN * 60 for o in ocup):
                return t
        ini = base.replace(hour=8)
        fim = ini.replace(hour=22)
        t = max(ini, agora + timedelta(minutes=12))
        t = t.replace(minute=(t.minute // 5) * 5, second=0, microsecond=0)
        while t <= fim:
            if all(abs((t - o).total_seconds()) >= INTERVALO_MIN * 60 for o in ocup):
                return t
            t += timedelta(minutes=5)
    return None


def agendar(item, prioridade=False):
    t = proximo_horario(prioridade, reel=item.get("tipo") == "reel")
    if not t:
        return None
    item["quando"] = t.isoformat(timespec="minutes")
    arq = os.path.join(EXTRA, f"{t.date().isoformat()}.json")
    lista = ler(arq, [])
    lista.append(item)
    lista.sort(key=lambda x: x["quando"])
    gravar(arq, lista)
    return t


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


def processar(info, reg):
    if reg[info["id"]].get("agendados"):
        desagendar(info["id"])
        reg[info["id"]]["agendados"] = []
    orig = reg[info["id"]]["orig"]
    video = "video" in info.get("tipo", "") or orig.endswith((".mp4", ".mov", ".m4v", ".webm"))
    r = reg[info["id"]]
    r.update({"tipo": "video" if video else "foto", "nota": info.get("nota", "")})
    r["mini"] = miniatura(orig, video, info["id"])
    # material repetido (ela mandou de novo o mesmo arquivo, com outro nome): não posta duas vezes
    try:
        r["hash"] = impressao_visual(orig, video)
        igual = repetido_de(info["id"], r, reg)
        if igual:
            r["repetido"] = igual
            return recusar(info, r, reg, "repetido: é o mesmo material que já tinha chegado, não vou postar duas vezes", avisar=False)
    except Exception as e:
        log("aviso hash:", e)
    if video:
        dur, w, h, tem_audio = sondar(orig)
        if min(w, h) < 700:
            return recusar(info, r, reg, f"vídeo em resolução baixa ({w}x{h}); grave na câmera normal em 1080p ou 4K")
        if dur < 3:
            return recusar(info, r, reg, "vídeo curto demais")
        qs = quadros(orig, dur)
        nit = sorted(nitidez_luz(q) for q in qs)
        if nit and nit[len(nit) // 2][1] < 40:
            return recusar(info, r, reg, "vídeo muito escuro; grave perto da janela ou com a luz acesa")
        fala, palavras = "", []
        if tem_audio:
            mp3 = orig + ".mp3"
            run(["ffmpeg", "-y", "-v", "error", "-i", orig, "-vn", "-ac", "1", "-ar", "16000", "-b:a", "32k", "-t", "300", mp3])
            try:
                tr = api("transcrever", binario=open(mp3, "rb").read())
                fala, palavras = tr.get("texto", "").strip(), tr.get("palavras") or []
            finally:
                os.remove(mp3)
        a = api("analisar", {"tipo": "video", "imagens": [b64(q) for q in qs], "fala": fala, "nota": info.get("nota", ""), "resposta": info.get("resposta", "")}, timeout=180)
    else:
        fala, palavras = "", []
        ok, motivo = qualidade_foto(orig)
        if not ok:
            return recusar(info, r, reg, motivo)
        a = api("analisar", {"tipo": "foto", "imagens": [b64(ImageOps.exif_transpose(Image.open(orig)).convert("RGB"), 1024)], "nota": info.get("nota", ""), "resposta": info.get("resposta", "")}, timeout=180)
    # análise incompleta (erro da IA): não posta, tenta de novo na próxima volta
    if not isinstance(a, dict) or "ok" not in a or (a.get("ok") and not a.get("duvida") and not a.get("titulo")):
        raise RuntimeError("análise incompleta: " + json.dumps(a, ensure_ascii=False)[:200])
    r["analise"] = a
    if not a.get("ok", True):
        return recusar(info, r, reg, a.get("motivo") or "a IA não aprovou a qualidade")
    # dúvida de preço/peça: não posta, pergunta para a Joseane (ela responde no app)
    if a.get("duvida"):
        r["pendente"] = False
        r["aguardando"] = True
        api("marcar", {"id": info["id"], "status": "duvida", "motivo": a["duvida"], "mini": r.get("mini")})
        # no máximo um aviso a cada 20 min: as perguntas ficam juntas na aba Material
        est = ler(os.path.join(DATA, "aviso_duvida.json"), {})
        if time.time() - est.get("em", 0) > 20 * 60:
            api("avisar", {"texto": f"Alice aqui. Antes de postar seu material fiquei com uma dúvida: {a['duvida']} Se aparecerem outras, deixo todas juntas na aba Material, em \"Perguntas da Alice\". Pode me responder aqui mesmo, por texto ou áudio."})
            gravar(os.path.join(DATA, "aviso_duvida.json"), {"em": time.time()})
        log("DUVIDA", info["id"], a["duvida"])
        return
    if a.get("fornecedor"):
        a["chamada"] = a.get("chamada") or "Chame no direct"
    spec = {k: corrigir_texto(a.get(k)) for k in ("selo", "titulo", "linha", "chamada")}
    spec["pecas"] = a.get("pecas") or []
    nov = a.get("novidade") or {}
    if nov.get("nome") and nov.get("preco_novidade"):
        # peça nova que ainda não está no site: preço da fala dela (ou da resposta), junto das peças do site
        spec["pecas"] = spec["pecas"] + [{"id": None, "nome": nov["nome"], "preco": float(nov["preco_novidade"]), "promo": None, "tamanhos": nov.get("tamanhos") or []}]
    produtos = [{"id": p["id"], "preco": p["preco"], "promo": p.get("promo")} for p in spec["pecas"] if p.get("id")]
    nome = info["id"]
    r.update({"spec": spec, "produtos": produtos, "fala_txt": fala if video else "", "palavras": palavras if video else [],
              "pes": bool(a.get("pes_visiveis")), "corpo": a.get("corpo"), "processado": time.time()})
    agendados = []
    if video:
        dur = sondar(orig)[0]
        com_fala = len(fala.split()) >= 6
        if a.get("formato") == "reel" and com_fala and dur >= 8:
            out = os.path.join(MIDIA, nome + "_reel.mp4")
            ok_v, prob = video_aprovado(orig, spec, out, dur, True, 90, palavras, info["id"])
            if not ok_v:
                return recusar(info, r, reg, f"não ficou no padrão para postar ({prob})", avisar=False)
            capa = os.path.join(MIDIA, nome + "_capa.jpg")
            capa_de(out, capa, spec)
            t = agendar({"tipo": "reel", "video": URL_MIDIA + os.path.basename(out), "capa": URL_MIDIA + os.path.basename(capa),
                         "legenda": a.get("legenda", ""), "produtos": produtos, "origem": info["id"]})
            agendados.append(("reel", t))
        out = os.path.join(MIDIA, nome + "_story.mp4")
        ok_v, prob = video_aprovado(orig, spec, out, dur, com_fala, 45, palavras, info["id"])
        if not ok_v:
            desagendar(info["id"])
            return recusar(info, r, reg, f"não ficou no padrão para postar ({prob})", avisar=False)
        t = agendar({"tipo": "story", "video": URL_MIDIA + os.path.basename(out), "produtos": produtos, "origem": info["id"]})
        agendados.append(("story", t))
    else:
        out = os.path.join(MIDIA, nome + "_story.jpg")
        estilo = escolher_estilo()
        r["estilo"] = estilo
        aprovado, problemas = arte_foto(orig, spec, a, r, out, estilo, info["id"])
        if not aprovado:
            # problema de arte/preço (não da foto dela): não incomoda a Joseane, fica para revisão
            return recusar(info, r, reg, f"não ficou no padrão para postar ({problemas})", avisar=False)
        t = agendar({"tipo": "story", "imagem": URL_MIDIA + os.path.basename(out), "produtos": produtos, "origem": info["id"]})
        agendados.append(("story", t))
    r["agendados"] = [(k, t.isoformat() if t else None) for k, t in agendados]
    r["pecas"] = [p["id"] for p in spec["pecas"] if p.get("id")]
    r["pendente"] = False
    quando = ", ".join(f"{k} {t:%d/%m %H:%M}" for k, t in agendados if t) or "sem horário livre nos próximos dias"
    api("marcar", {"id": info["id"], "status": "agendado", "resultado": f"{spec.get('titulo') or 'Post'}: {quando}", "mini": r.get("mini"),
                   "previa": (URL_MIDIA + nome + "_story.jpg") if not video else r.get("mini"), "quando": next((t.isoformat() for k, t in agendados if t), None)})
    log("OK", info["id"], quando)


def arte_foto(orig, spec, a, r, out, estilo, mid=""):
    """Tenta os modelos (tela cheia, faixa, faixa escura) até um passar na revisão do diretor de arte."""
    problemas = ""
    for pos in [("tela", None), "faixa", "faixa_noite"]:
        if isinstance(pos, tuple):
            if not tela_cheia(orig, spec, out, estilo, pes=bool(a.get("pes_visiveis")), corpo=a.get("corpo")):
                continue
            r["modelo"] = "tela"
        else:
            editar_foto(orig, spec, out, "faixa", "noite" if pos == "faixa_noite" else estilo)
            r["modelo"] = pos
        rv = revisar(out, spec)
        if rv.get("ok"):
            return True, ""
        problemas = rv.get("problemas") or "não passou na revisão"
        log("REVISAO", mid, str(pos)[:60], problemas)
        if rv.get("foto_ruim"):
            break
    return False, problemas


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


def revisar_video(video, spec):
    """Confere quadros do vídeo pronto (abertura, troca para a legenda e meio): nada sobreposto, nada embolado."""
    dur = sondar(video)[0]
    for t in sorted({1.4, min(dur - 0.4, 4.6), max(1.0, dur * 0.55)}):
        q = video + f".q{t:.1f}.jpg"
        run(["ffmpeg", "-y", "-v", "error", "-ss", f"{t:.2f}", "-i", video, "-frames:v", "1", "-q:v", "2", q])
        try:
            rv = revisar(q, spec, video=True)
        finally:
            if os.path.exists(q):
                os.remove(q)
        if not rv.get("ok"):
            return rv
    return {"ok": True}


def video_aprovado(orig, spec, out, dur, com_fala, maximo, palavras, mid):
    """Edita e confere; se o revisor reprovar, tenta sem a abertura especial; se ainda reprovar, não posta."""
    for abertura, posicao in ((True, "base"), (False, "base"), (False, "topo")):
        editar_video(orig, spec, out, dur, com_fala, maximo=maximo, palavras=palavras, abertura=abertura, posicao=posicao)
        rv = revisar_video(out, spec)
        if rv.get("ok"):
            return True, ""
        log("REVISAO VIDEO", mid, "abertura" if abertura else posicao, rv.get("problemas"))
    return False, rv.get("problemas") or "vídeo não passou na revisão"


def revisar(caminho, spec, video=False):
    """Confere a arte pronta como um diretor de arte: corte, enquadramento, texto tapando peça/rosto, nitidez, preço por peça."""
    try:
        return api("revisar", {"imagem": b64(Image.open(caminho).convert("RGB"), 1080), "video": video,
                               "pecas": [{"nome": p.get("nome"), "preco": p.get("preco"), "promo": p.get("promo"), "tamanhos": p.get("tamanhos")} for p in spec.get("pecas") or []]}, timeout=120)
    except Exception as e:
        # sem revisão não posta: erro volta para a fila e tenta de novo
        raise RuntimeError("revisão indisponível: " + str(e)[:150])


def recusar(info, r, reg, motivo, avisar=True):
    r["recusado"] = motivo
    r["pendente"] = False
    api("marcar", {"id": info["id"], "status": "recusado", "motivo": motivo, "mini": r.get("mini")})
    if avisar:
        api("avisar", {"texto": f"Alice aqui. Não postei um material que você mandou ({info.get('nome', 'arquivo')}): {motivo}. Se puder, grava de novo que eu edito e posto."})
    log("RECUSADO", info["id"], motivo)


# ---------------- série: mesma peça em vários looks ----------------
NUM = {2: "dois", 3: "três", 4: "quatro", 5: "cinco"}


def _opcoes(n):
    return ", ".join(str(i) for i in range(1, n)) + f" ou {n}"


def _quadro(r, w, h):
    if r.get("tipo") == "video":
        b = subprocess.run(["ffmpeg", "-v", "error", "-ss", "1.5", "-i", r["orig"], "-frames:v", "1", "-f", "image2", "-c:v", "mjpeg", "-"], capture_output=True).stdout
        im = Image.open(io.BytesIO(b)).convert("RGB")
    else:
        im = ImageOps.exif_transpose(Image.open(r["orig"])).convert("RGB")
    return ImageOps.fit(im, (int(w), int(h)), Image.LANCZOS, centering=(0.5, 0.4))


def fazer_colagem(membros, reg, prot, titulo, saida):
    """Story final da série: os looks lado a lado, numerados, com a pergunta 'Qual é mais você?'."""
    n = len(membros)
    CREME, ESCURO, SUAVE = (246, 240, 232), (34, 30, 27), (110, 98, 86)
    img = Image.new("RGB", (W, H), CREME)
    d = ImageDraw.Draw(img)
    linhas_ = 1 if n <= 3 else 2
    cols = -(-n // linhas_)
    gap = 16
    w = (1040 - (cols - 1) * gap) / cols
    h = min(w * (2.05 if cols >= 3 else 1.75), 780 if linhas_ == 1 else 520)
    precos = linhas_preco([prot])
    bloco = 150 + linhas_ * (h + 64) + (linhas_ - 1) * gap + 30 + 62 * len(precos) + 80 + 70
    y = max(90, (H - bloco) / 2 - 20)
    espacado(d, W / 2, y, titulo.upper()[:34], inter(26, "SemiBold"), (128, 96, 52), gap=7)
    d.text((W / 2, y + 52), "Qual é mais você?", font=serif(76, "Medium"), fill=ESCURO, anchor="ma")
    y0 = y + 170
    for i, (k, mid, desc, _) in enumerate(membros):
        li, ci = divmod(i, cols)
        na_linha = min(cols, n - li * cols)
        x = (W - (na_linha * w + (na_linha - 1) * gap)) / 2 + ci * (w + gap)
        yy = y0 + li * (h + 64 + gap)
        th = _quadro(reg[mid], w, h)
        masc = Image.new("L", th.size, 0)
        ImageDraw.Draw(masc).rounded_rectangle((0, 0, th.width - 1, th.height - 1), radius=22, fill=255)
        img.paste(th, (int(x), int(yy)), masc)
        d.text((x + w / 2, yy + h + 10), str(k), font=serif(44, "SemiBold"), fill=ESCURO, anchor="ma")
    y = y0 + linhas_ * (h + 64) + (linhas_ - 1) * gap + 30
    for t in precos:
        d.text((W / 2, y), t, font=inter(40, "Medium"), fill=ESCURO, anchor="ma")
        y += 62
    d.text((W / 2, y + 4), f"Responde {_opcoes(n)} no direct", font=inter(34, "Regular"), fill=SUAVE, anchor="ma")
    y += 80
    d.line((W / 2 - 40, y, W / 2 + 40, y), fill=(128, 96, 52), width=2)
    espacado(d, W / 2, y + 16, "DemateStore", serif(39, "SemiBold"), ESCURO, gap=1)
    img.save(saida, quality=95)


def _rotulo_reel(texto_topo, look, desc, saida):
    img = Image.open(sombra_baixo(saida)).convert("RGBA")
    txt = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(txt)
    y = 1330
    if texto_topo:
        d.text((W / 2, y), texto_topo, font=serif(70 if len(texto_topo) <= 22 else 58, "Medium"), fill=(255, 255, 255, 255), anchor="ma")
        y += 110
    else:
        y += 60
    espacado(d, W / 2, y, look.upper(), inter(30, "SemiBold"), (255, 255, 255, 255), gap=8)
    if desc:
        d.text((W / 2, y + 58), desc[:40], font=inter(42, "Medium"), fill=(255, 255, 255, 255), anchor="ma")
    som = txt.filter(ImageFilter.GaussianBlur(3))
    s2 = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    s2.putalpha(som.getchannel("A").point(lambda a: int(a * 0.6)))
    Image.alpha_composite(Image.alpha_composite(img, s2), txt).save(saida)
    return saida


def montar_reel(membros, reg, titulo, final_img, saida):
    """Reel da série: cada look ~3 s (foto com zoom lento ou trecho do vídeo), rótulo 'Look 1', fecha na colagem."""
    D, F = 3.4, 0.5
    segs = []
    tmp = os.path.join(MIDIA, "_tmp")
    os.makedirs(tmp, exist_ok=True)
    for i, (k, mid, desc, _) in enumerate(membros):
        r = reg[mid]
        rot = _rotulo_reel(titulo if i == 0 else "", f"Look {k}", desc, os.path.join(tmp, f"{mid}_rot.png"))
        seg = os.path.join(tmp, f"{mid}_seg.mp4")
        if r.get("tipo") == "video":
            dur = sondar(r["orig"])[0]
            st = max(0.0, min(dur * 0.3, dur - D - 0.1))
            cmd = ["ffmpeg", "-y", "-v", "error", "-ss", f"{st:.2f}", "-t", f"{D}", "-i", r["orig"], "-loop", "1", "-t", f"{D}", "-i", rot,
                   "-filter_complex", f"[0:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1,fps=30,eq=brightness=0.03:contrast=1.04:saturation=1.05[b];[b][1:v]overlay=0:0[v]"]
        else:
            base = os.path.join(tmp, f"{mid}_base.jpg")
            foto_cheia(r["orig"]).save(base, quality=95)
            fr = int(D * 30)
            cmd = ["ffmpeg", "-y", "-v", "error", "-loop", "1", "-t", f"{D}", "-i", base, "-loop", "1", "-t", f"{D}", "-i", rot,
                   "-filter_complex", f"[0:v]scale=1188:2112,zoompan=z='min(zoom+0.0007,1.07)':d={fr}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s={W}x{H}:fps=30,setsar=1[b];[b][1:v]overlay=0:0[v]"]
        run(cmd + ["-map", "[v]", "-an", "-t", f"{D}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-pix_fmt", "yuv420p", "-r", "30", seg])
        segs.append(seg)
    if final_img:
        seg = os.path.join(tmp, "final_seg.mp4")
        run(["ffmpeg", "-y", "-v", "error", "-loop", "1", "-t", f"{D + 0.6}", "-i", final_img, "-vf", f"scale={W}:{H},setsar=1,fps=30",
             "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-pix_fmt", "yuv420p", "-r", "30", seg])
        segs.append(seg)
    durs = [D] * len(membros) + ([D + 0.6] if final_img else [])
    total = sum(durs) - F * (len(segs) - 1)
    ent = []
    for sg in segs:
        ent += ["-i", sg]
    fc, ant, off = [], "[0:v]", 0.0
    for i in range(1, len(segs)):
        off += durs[i - 1] - F
        fc.append(f"{ant}[{i}:v]xfade=transition=fade:duration={F}:offset={off:.2f}[x{i}]")
        ant = f"[x{i}]"
    fc.append(f"[{len(segs)}:a]volume=0.6,afade=t=in:d=0.5,afade=t=out:st={max(0, total - 1.4):.2f}:d=1.4[a]")
    run(["ffmpeg", "-y", "-v", "error"] + ent + ["-stream_loop", "-1", "-i", trilha(), "-filter_complex", ";".join(fc),
         "-map", ant, "-map", "[a]", "-t", f"{total:.2f}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
         "-r", "30", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", saida])
    shutil.rmtree(tmp, ignore_errors=True)


def agendar_bloco(itens):
    """Stories da série saem em sequência (2 min um do outro), para a cliente ver um atrás do outro."""
    t = proximo_horario(prioridade=True)
    if not t:
        return None
    arq = os.path.join(EXTRA, f"{t.date().isoformat()}.json")
    lista = ler(arq, [])
    for i, it in enumerate(itens):
        it["quando"] = (t + timedelta(minutes=2 * i)).isoformat(timespec="minutes")
        lista.append(it)
    lista.sort(key=lambda x: x["quando"])
    gravar(arq, lista)
    return t


def _ainda_vai_sair(r):
    lim = datetime.now(BRT) + timedelta(minutes=10)
    ts = [t for _, t in (r.get("agendados") or []) if t]
    return bool(ts) and all(datetime.fromisoformat(t) > lim for t in ts)


def criar_serie(pid, mids, reg):
    rs = [reg[m] for m in mids]
    prot = next(p for p in rs[0]["spec"]["pecas"] if p.get("id") == pid)
    imgs = [b64(_quadro(r, 540, 960), 768) for r in rs]
    dica = next((r.get("nota") for r in rs if r.get("nota")), "")
    plano = api("serie", {"imagens": imgs, "protagonista": {"nome": prot.get("nome")}, "dica": dica}, timeout=180)
    looks = [lk for lk in (plano.get("looks") or []) if isinstance(lk.get("melhor"), int) and 0 <= lk["melhor"] < len(mids)]
    if not plano.get("serie") or len(looks) < 2:
        log("SERIE não", pid, json.dumps(plano, ensure_ascii=False)[:200])
        return False
    looks = looks[:5]
    n = len(looks)
    titulo = corrigir_texto(plano.get("titulo") or f"Um look, {NUM.get(n, n)} jeitos")
    sid = "serie-" + mids[0]
    membros = []
    for k, lk in enumerate(looks, 1):
        mid = mids[lk["melhor"]]
        r = reg[mid]
        spec2 = dict(r["spec"])
        spec2.update({"selo": f"LOOK {k} DE {n}", "titulo": titulo, "chamada": spec2.get("chamada") or "Chame no direct"})
        if r.get("tipo") == "video":
            out = os.path.join(MIDIA, mid + "_serie.mp4")
            ok_v, prob = video_aprovado(r["orig"], spec2, out, sondar(r["orig"])[0], len((r.get("fala_txt") or "").split()) >= 6, 45, r.get("palavras"), mid)
            if not ok_v:
                log("SERIE look sem vídeo aprovado", mid, prob)
                return False
        else:
            out = os.path.join(MIDIA, mid + "_serie.jpg")
            ok, prob = arte_foto(r["orig"], spec2, {"pes_visiveis": r.get("pes"), "corpo": r.get("corpo")}, r, out, r.get("estilo") or "noite", mid)
            if not ok:
                log("SERIE look sem arte", mid, prob)
                return False
        membros.append((k, mid, corrigir_texto(lk.get("descricao") or ""), out))
    final = os.path.join(MIDIA, sid + "_final.jpg")
    fazer_colagem(membros, reg, prot, titulo, final)
    rv = revisar(final, {"pecas": [prot]})
    if not rv.get("ok"):
        log("SERIE colagem reprovada", rv.get("problemas"))
        final = None
    reel = os.path.join(MIDIA, sid + "_reel.mp4")
    montar_reel(membros, reg, titulo, final, reel)
    capa = final or next((o for _, _, _, o in membros if o.endswith(".jpg")), None)
    for _, mid, _, _ in membros:
        desagendar(mid)
    itens = []
    for k, mid, _, out in membros:
        it = {"tipo": "story", "produtos": reg[mid].get("produtos") or [], "origem": mid}
        it["video" if out.endswith(".mp4") else "imagem"] = URL_MIDIA + os.path.basename(out)
        itens.append(it)
    prod_prot = [{"id": prot["id"], "preco": prot["preco"], "promo": prot.get("promo")}]
    if final:
        itens.append({"tipo": "story", "imagem": URL_MIDIA + os.path.basename(final), "produtos": prod_prot, "origem": sid})
    t0 = agendar_bloco(itens)
    legenda = (plano.get("legenda") or "").strip() + "\n\n" + linhas_preco([prot])[0].replace("  ", " ")
    item_reel = {"tipo": "reel", "video": URL_MIDIA + os.path.basename(reel), "legenda": corrigir_texto(legenda), "produtos": prod_prot, "origem": sid}
    if capa:
        item_reel["capa"] = URL_MIDIA + os.path.basename(capa)
    tr = agendar(item_reel)
    for i, (k, mid, _, out) in enumerate(membros):
        r = reg[mid]
        tk = t0 + timedelta(minutes=2 * i) if t0 else None
        r["serie"] = sid
        r["agendados"] = [("story", tk.isoformat() if tk else None)]
        txt = f"Série “{titulo}”, look {k} de {n}: stories {t0:%d/%m %H:%M}" + (f" + reel {tr:%H:%M}" if tr else "") if t0 else "sem horário livre"
        api("marcar", {"id": mid, "status": "agendado", "resultado": txt, "mini": r.get("mini"),
                       "previa": URL_MIDIA + os.path.basename(out) if out.endswith(".jpg") else r.get("mini"), "quando": tk.isoformat() if tk else None})
    for m in mids:
        reg[m].setdefault("serie_vista", sid)
    log("SERIE OK", sid, titulo, n, t0, tr)
    return True


def montar_series(reg):
    """Quando ela manda a mesma peça em vários looks (como pede a dica), vira série em vez de posts soltos."""
    if any(r.get("pendente") and r.get("erros", 0) < 3 for r in reg.values()):
        return  # ainda editando material novo: espera terminar
    agora = time.time()
    tentadas = set(ler(os.path.join(DATA, "series_tentadas.json"), []))
    por_peca = {}
    for mid, r in reg.items():
        if (r.get("spec") and r.get("agendados") and not r.get("serie") and not r.get("especial") and not r.get("repetido") and not r.get("recusado")
                and agora - r.get("em", 0) < 10 * 3600 and r.get("orig") and os.path.exists(r["orig"]) and _ainda_vai_sair(r)):
            for pid in {p["id"] for p in r["spec"].get("pecas") or [] if p.get("id")}:
                por_peca.setdefault(pid, []).append(mid)
    feitas = set()
    for pid, mids in sorted(por_peca.items(), key=lambda kv: -len(kv[1])):
        mids = sorted((m for m in mids if m not in feitas), key=lambda m: reg[m].get("em", 0))[:8]
        if len(mids) < 2 or agora - max(reg[m].get("em", 0) for m in mids) < 12 * 60:
            continue
        chave = pid + ":" + ",".join(mids)
        if chave in tentadas:
            continue
        tentadas.add(chave)
        gravar(os.path.join(DATA, "series_tentadas.json"), sorted(tentadas))
        try:
            if criar_serie(pid, mids, reg):
                feitas.update(mids)
        except Exception as e:
            log("ERRO série", pid, e)
        gravar(os.path.join(DATA, "material.json"), reg)


# ---------------- MATERIAL ESPECIAL: ela manda os vídeos bons + o que quer; monto, ela aprova ou pede ajuste ----------------
def _esp(pid, **campos):
    try:
        api("especial-marcar", dict(campos, id=pid))
    except Exception as e:
        log("aviso especial-marcar:", e)


def _fala_com_tempos(palavras):
    return " ".join(f"[{p['i']:.1f}]{p['p'].strip()}" if k % 6 == 0 else p["p"].strip() for k, p in enumerate(palavras or []))[:2500]


def _rotulo_topo(texto, saida, grande=False):
    """Rótulo do look (ou título) logo acima da legenda, no terço de baixo: longe do rosto e da roupa principal."""
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    txt = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(txt)
    if grande:
        f = serif(76 if len(texto) <= 20 else 62, "Medium")
        d.text((W / 2, 1400), texto[:30], font=f, fill=(255, 255, 255, 255), anchor="ma")
    else:
        partes = [x.strip() for x in texto.split("·")]
        espacado(d, W / 2, 1408, partes[0].upper()[:24], inter(26, "SemiBold"), (255, 255, 255, 255), gap=8)
        if len(partes) > 1:
            d.text((W / 2, 1448), partes[1][:34], font=serif(48, "Medium"), fill=(255, 255, 255, 255), anchor="ma")
    som = txt.filter(ImageFilter.GaussianBlur(4))
    s2 = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    s2.putalpha(som.getchannel("A").point(lambda a: int(a * 0.7)))
    Image.alpha_composite(Image.alpha_composite(img, s2), txt).save(saida)
    return saida


def _cartao_final(pecas, saida):
    CREME, ESCURO, OURO = (246, 240, 232), (34, 30, 27), (128, 96, 52)
    img = Image.new("RGB", (W, H), CREME)
    d = ImageDraw.Draw(img)
    linhas_ = linhas_preco(pecas) if pecas else []
    y = H / 2 - (62 * len(linhas_) + 330) / 2
    espacado(d, W / 2, y, "DEMATESTORE", inter(26, "SemiBold"), OURO, gap=9)
    y += 90
    for t in linhas_:
        d.text((W / 2, y), t, font=inter(42, "Medium"), fill=ESCURO, anchor="ma")
        y += 64
    y += 30
    d.text((W / 2, y), "Chame no direct", font=serif(60, "Medium"), fill=ESCURO, anchor="ma")
    y += 100
    d.line((W / 2 - 40, y, W / 2 + 40, y), fill=OURO, width=2)
    d.text((W / 2, y + 24), "usedemate.com.br", font=inter(34, "Regular"), fill=(110, 98, 86), anchor="ma")
    img.save(saida, quality=95)
    return saida


def montar_especial(ped, plano, clipes, saida, abertura=True):
    """Corta os trechos escolhidos, mantém a voz dela, legenda em uma linha, rótulo de cada look no alto,
    título grande na abertura (atrás dela quando dá), transições suaves e cartão final com preço e site."""
    tmp = saida + "_t"
    os.makedirs(tmp, exist_ok=True)
    F = 0.45
    segs, durs = [], []
    escolhas = [c for c in (plano.get("clipes") or []) if isinstance(c.get("idx"), int) and 0 <= c["idx"] < len(clipes)]
    total_prev = len(escolhas) + 1
    for k, c in enumerate(escolhas):
        cl = clipes[c["idx"]]
        _esp(ped["id"], progresso=40 + int(45 * k / total_prev), etapa=f"Editando o trecho {k + 1} de {len(escolhas)}")
        seg = os.path.join(tmp, f"s{k}.mp4")
        if cl["tipo"] == "video":
            ini = max(0.0, float(c.get("inicio") or 0))
            fim = min(cl["dur"], float(c.get("fim") or cl["dur"]))
            if fim - ini < 1.5:
                ini, fim = 0.0, cl["dur"]
            pal = [dict(p, i=p["i"] - ini, f=p["f"] - ini) for p in (cl.get("palavras") or []) if ini <= p["i"] < fim]
            corte = os.path.join(tmp, f"c{k}.mp4")
            run(["ffmpeg", "-y", "-v", "error", "-ss", f"{ini:.2f}", "-t", f"{fim - ini:.2f}", "-i", cl["orig"], "-c:v", "libx264", "-preset", "veryfast", "-crf", "16", "-c:a", "aac", "-b:a", "192k", corte])
            spec = {"titulo": plano.get("titulo") if k == 0 else "", "pecas": [], "sem_titulo": k != 0}
            base = corte
            if k == 0 and abertura and spec["titulo"] and fim - ini >= 6:
                try:
                    base = video_com_abertura(corte, spec["titulo"], fim - ini, os.path.join(tmp, f"a{k}"))
                except Exception as e:
                    log("aviso abertura especial:", e)
            rot = _rotulo_topo(c.get("rotulo") or "", os.path.join(tmp, f"r{k}.png")) if c.get("rotulo") else None
            tit = None
            atras = base.endswith(".j.mp4")
            if k == 0 and spec["titulo"] and not atras:  # não deu para pôr atrás dela: título no rodapé, antes da legenda
                tit = _rotulo_topo(spec["titulo"], os.path.join(tmp, f"t{k}.png"), grande=True)
            leg_ini = 3.4 if k == 0 else (3.2 if rot else 0.2)
            sb = sombra_baixo(os.path.join(tmp, f"sb{k}.png"))
            fontes = FONTES.replace("\\", "/").replace(":", "\\:")
            ent = ["-i", base, "-loop", "1", "-t", f"{fim - ini:.2f}", "-i", sb]
            fc = f"[0:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1,fps=30" + ("" if base.endswith((".j.mp4", ".n.mp4")) else ",eq=brightness=0.03:contrast=1.04:saturation=1.05,unsharp=5:5:0.5") + "[v0];[v0][1:v]overlay=0:0[v1]"
            ult = "[v1]"
            if tit:
                ent += ["-loop", "1", "-t", f"{fim - ini:.2f}", "-i", tit]
                ix = ent.count("-i") - 1
                fc += f";[{ix}:v]format=rgba,fade=t=in:st=0:d=0.4:alpha=1,fade=t=out:st=2.8:d=0.4:alpha=1[ti];{ult}[ti]overlay=0:0[vt]"
                ult = "[vt]"
            if rot:
                ent += ["-loop", "1", "-t", f"{fim - ini:.2f}", "-i", rot]
                ix = ent.count("-i") - 1
                st = 3.3 if k == 0 else 0.0
                fc += f";[{ix}:v]format=rgba,fade=t=in:st={st}:d=0.4:alpha=1,fade=t=out:st={st + 2.6}:d=0.4:alpha=1[r];{ult}[r]overlay=0:0[v2]"
                ult = "[v2]"
                leg_ini = max(leg_ini, st + 3.1)
            ass = legenda_ass(pal, os.path.join(tmp, f"l{k}.ass"), fim - ini, inicio=leg_ini) if pal else None
            if ass:
                fc += f";{ult}ass='{ass}':fontsdir='{fontes}'[v3]"
                ult = "[v3]"
            tem_audio = sondar(base)[3]
            run(["ffmpeg", "-y", "-v", "error"] + ent + ["-filter_complex", fc, "-map", ult] + (["-map", "0:a"] if tem_audio else ["-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo", "-map", f"{ent.count('-i')}:a", "-shortest"]) +
                ["-t", f"{fim - ini:.2f}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", "-r", "30", "-c:a", "aac", "-ar", "44100", "-ac", "2", "-b:a", "192k", seg])
            durs.append(fim - ini)
        else:
            D = 3.4
            basef = os.path.join(tmp, f"f{k}.jpg")
            foto_cheia(cl["orig"]).save(basef, quality=95)
            rot = _rotulo_topo(c.get("rotulo") or " ", os.path.join(tmp, f"r{k}.png"))
            run(["ffmpeg", "-y", "-v", "error", "-loop", "1", "-t", f"{D}", "-i", basef, "-loop", "1", "-t", f"{D}", "-i", rot, "-f", "lavfi", "-t", f"{D}", "-i", "anullsrc=r=44100:cl=stereo",
                 "-filter_complex", f"[0:v]scale=1188:2112,zoompan=z='min(zoom+0.0007,1.07)':d={int(D * 30)}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s={W}x{H}:fps=30,setsar=1[b];[b][1:v]overlay=0:0[v]",
                 "-map", "[v]", "-map", "2:a", "-t", f"{D}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", "-r", "30", "-c:a", "aac", "-ar", "44100", "-ac", "2", seg])
            durs.append(D)
        segs.append(seg)
    # cartão final com preço por peça e o site
    _esp(ped["id"], progresso=86, etapa="Montando o final com preço e site")
    cart = _cartao_final(plano.get("pecas") or [], os.path.join(tmp, "final.jpg"))
    segf = os.path.join(tmp, "final.mp4")
    run(["ffmpeg", "-y", "-v", "error", "-loop", "1", "-t", "3.6", "-i", cart, "-f", "lavfi", "-t", "3.6", "-i", "anullsrc=r=44100:cl=stereo", "-vf", f"scale={W}:{H},setsar=1,fps=30",
         "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", "-r", "30", "-c:a", "aac", "-ar", "44100", "-ac", "2", segf])
    segs.append(segf)
    durs.append(3.6)
    # junta com transições suaves (imagem e som), música baixinha por baixo da voz dela
    ent = []
    for sg in segs:
        ent += ["-i", sg]
    fc, va, aa, off = [], "[0:v]", "[0:a]", 0.0
    for i in range(1, len(segs)):
        off += durs[i - 1] - F
        fc.append(f"{va}[{i}:v]xfade=transition=fade:duration={F}:offset={off:.2f}[x{i}]")
        fc.append(f"{aa}[{i}:a]acrossfade=d={F}[y{i}]")
        va, aa = f"[x{i}]", f"[y{i}]"
    total = sum(durs) - F * (len(segs) - 1)
    n = len(segs)
    fc.append(f"{aa}loudnorm=I=-16:TP=-1.5[voz];[{n}:a]volume=0.10,afade=t=in:d=1,afade=t=out:st={max(0, total - 1.5):.2f}:d=1.5[mus];[voz][mus]amix=inputs=2:duration=first:normalize=0[a]")
    run(["ffmpeg", "-y", "-v", "error"] + ent + ["-stream_loop", "-1", "-i", trilha(), "-filter_complex", ";".join(fc), "-map", va, "-map", "[a]",
         "-t", f"{total:.2f}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-pix_fmt", "yuv420p", "-r", "30", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", saida])
    shutil.rmtree(tmp, ignore_errors=True)
    return total


def processar_especial(ped, reg):
    pid = ped["id"]
    if ped["status"] == "aprovado":
        return aprovar_especial(ped)
    faltam = [m for m in ped.get("itens", []) if not (reg.get(m, {}).get("orig") and os.path.exists(reg[m]["orig"]))]
    if faltam:
        _esp(pid, status="na_fila", etapa="Trazendo os vídeos para editar", progresso=4)
        return
    _esp(pid, status="editando", progresso=8, etapa="Assistindo os vídeos e ouvindo a sua fala")
    clipes = []
    for k, mid in enumerate(ped["itens"]):
        r = reg[mid]
        video = r["orig"].lower().endswith((".mp4", ".mov", ".m4v", ".webm")) or "video" in (r.get("info") or {}).get("tipo", "")
        cl = {"mid": mid, "orig": r["orig"], "tipo": "video" if video else "foto"}
        if video:
            dur = sondar(r["orig"])[0]
            cl["dur"] = dur
            if r.get("palavras") is None or not r.get("transcrito"):
                mp3 = r["orig"] + ".mp3"
                run(["ffmpeg", "-y", "-v", "error", "-i", r["orig"], "-vn", "-ac", "1", "-ar", "16000", "-b:a", "32k", "-t", "300", mp3])
                try:
                    tr = api("transcrever", binario=open(mp3, "rb").read())
                    r["fala_txt"], r["palavras"], r["transcrito"] = tr.get("texto", ""), tr.get("palavras") or [], True
                finally:
                    os.remove(mp3)
            cl["palavras"] = r.get("palavras") or []
            cl["fala"] = _fala_com_tempos(cl["palavras"])
            cl["quadros"] = [{"t": round(dur * (i + 1) / 7, 1), "img": b64(q, 512)} for i, q in enumerate(quadros(r["orig"], dur, 6))]
        else:
            cl["dur"] = 0
            cl["quadros"] = [{"t": 0, "img": b64(ImageOps.exif_transpose(Image.open(r["orig"])).convert("RGB"), 768)}]
        clipes.append(cl)
        _esp(pid, progresso=8 + int(20 * (k + 1) / len(ped["itens"])))
    _esp(pid, progresso=30, etapa="Pensando na montagem do jeito que você pediu")
    plano = api("especial-plano", {"pedido": ped.get("pedido", ""), "ajustes": ped.get("ajustes") or [], "versao_anterior": ped.get("plano"),
                                   "problemas": ped.get("problemas", ""), "clipes": [{k: v for k, v in c.items() if k in ("tipo", "dur", "fala", "quadros")} for c in clipes]}, timeout=240)
    if plano.get("duvida"):
        _esp(pid, status="duvida", etapa=plano["duvida"], progresso=30)
        api("avisar", {"texto": f"Alice aqui, sobre o seu material especial: {plano['duvida']} Pode responder na aba Material, em Material especial."})
        return
    for k in ("titulo", "legenda", "resumo"):
        plano[k] = corrigir_texto(plano.get(k) or "")
    for c in plano.get("clipes") or []:
        c["rotulo"] = corrigir_texto(c.get("rotulo") or "")
    versao = int(ped.get("versao") or 0) + 1
    saida = os.path.join(MIDIA, f"{pid}_v{versao}.mp4")
    spec_rev = {"pecas": plano.get("pecas") or []}
    ok, problemas = False, ""
    for abertura in (True, False):
        montar_especial(ped, plano, clipes, saida, abertura=abertura)
        _esp(pid, progresso=92, etapa="Conferindo cada detalhe antes de te mostrar")
        rv = revisar_video(saida, spec_rev)
        if rv.get("ok"):
            ok = True
            break
        problemas = rv.get("problemas") or "não passou na revisão"
        log("REVISAO ESPECIAL", pid, problemas)
    if not ok:
        tent = int(ped.get("tentativas") or 0) + 1
        if tent < 2:
            _esp(pid, status="ajuste", tentativas=tent, problemas=problemas, etapa="Não ficou no padrão, estou refazendo", progresso=10)
        else:
            _esp(pid, status="duvida", tentativas=tent, etapa=f"Não consegui deixar no padrão ({problemas[:160]}). Me diga como prefere que eu monte.", progresso=30)
        return
    capa = os.path.join(MIDIA, f"{pid}_v{versao}.jpg")
    run(["ffmpeg", "-y", "-v", "error", "-ss", "1.2", "-i", saida, "-frames:v", "1", "-vf", "scale=540:-2", capa])
    dur = sondar(saida)[0]
    _esp(pid, status="pronto", progresso=100, versao=versao, plano={k: plano.get(k) for k in ("titulo", "clipes", "legenda", "resumo")}, pecas=plano.get("pecas") or [],
         video=URL_MIDIA + os.path.basename(saida), capa=URL_MIDIA + os.path.basename(capa), duracao=round(dur, 1), tentativas=0, problemas="",
         etapa=plano.get("resumo") or "Pronto. Confira e me diga se está ótimo ou se quer mudar algo.", formato_sugerido=plano.get("formato") or "reel")
    api("avisar", {"texto": f"Alice aqui. Seu material especial \"{plano.get('titulo') or ''}\" está pronto. Confira na aba Material e me diga se está ótimo ou se quer mudar algo."})
    log("ESPECIAL PRONTO", pid, versao, round(dur, 1))


def aprovar_especial(ped):
    pid = ped["id"]
    video = os.path.join(MIDIA, os.path.basename(ped.get("video") or ""))
    if not os.path.exists(video):
        _esp(pid, status="duvida", etapa="Não achei o vídeo pronto. Me peça um ajuste que eu monto de novo.")
        return
    prod = [{"id": p["id"], "preco": p["preco"], "promo": p.get("promo")} for p in ped.get("pecas") or [] if p.get("id")]
    quando = []
    if ped.get("destino") in ("reel", "ambos"):
        t = agendar({"tipo": "reel", "video": URL_MIDIA + os.path.basename(video), "capa": ped.get("capa"), "legenda": corrigir_texto(ped.get("plano", {}).get("legenda") or ""), "produtos": prod, "origem": pid})
        quando.append(("Reel", t))
    if ped.get("destino") in ("story", "ambos"):
        st = video
        if sondar(video)[0] > 59:
            st = video.replace(".mp4", "_story.mp4")
            run(["ffmpeg", "-y", "-v", "error", "-i", video, "-t", "59", "-c", "copy", st])
        t = agendar({"tipo": "story", "video": URL_MIDIA + os.path.basename(st), "produtos": prod, "origem": pid}, prioridade=True)
        quando.append(("Story", t))
    txt = " · ".join(f"{k} {t:%d/%m às %H:%M}" for k, t in quando if t) or "sem horário livre nos próximos dias"
    _esp(pid, status="agendado", etapa=txt, quando=next((t.isoformat() for _, t in quando if t), None))
    log("ESPECIAL AGENDADO", pid, txt)


def especiais(reg):
    try:
        lista = api("especiais")
    except Exception as e:
        log("aviso especiais:", e)
        return
    for ped in lista:
        if ped["status"] == "editando" and time.time() * 1000 - ped.get("atualizado", 0) < 20 * 60e3:
            continue  # outra volta já está editando
        try:
            processar_especial(ped, reg)
        except Exception as e:
            log("ERRO especial", ped["id"], e)
            _esp(ped["id"], status="ajuste", etapa="Deu um erro na edição, vou tentar de novo", progresso=5)
        gravar(os.path.join(DATA, "material.json"), reg)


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
    # 1) traz os originais para cá e libera o espaço no app
    for info in pend:
        if info.get("status") == "respondido" and info["id"] in reg and reg[info["id"]].get("orig") and os.path.exists(reg[info["id"]]["orig"]):
            reg[info["id"]].update({"info": info, "pendente": True, "aguardando": False, "erros": 0})
            api("marcar", {"id": info["id"], "status": "na_vps"})
            continue
        try:
            orig = baixar(info)
            esp = bool(info.get("especial"))
            reg[info["id"]] = {"orig": orig, "info": info, "em": time.time(), "pendente": not esp, "erros": 0, "especial": info.get("especial")}
            gravar(os.path.join(DATA, "material.json"), reg)
            api("marcar", {"id": info["id"], "status": "especial" if esp else "na_vps", "apagarPartes": True})
        except Exception as e:
            log("ERRO baixando", info.get("id"), e)
    # 2) edita e agenda (na ordem em que ela mandou)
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
    especiais(reg)
    try:
        montar_series(reg)
    except Exception as e:
        log("aviso séries:", e)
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
