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
        titulo = spec.get("titulo") or (pecas[0]["nome"] if pecas else "")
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


def legenda_ass(palavras, saida, ate):
    """Legenda calma e legível: a frase aparece inteira (até 2 linhas curtas), fica parada no mesmo lugar
    (terço de baixo, acima da marca e fora dos botões do Instagram) e só troca quando a próxima frase começa.
    Cada frase fica pelo menos 1,6 s na tela; frases curtas demais juntam com a seguinte. Nada pula nem cresce."""
    ps = [p for p in (palavras or []) if p.get("p", "").strip() and p.get("i", 0) < ate]
    if not ps:
        return None
    grupos, atual = [], []
    for p in ps:
        letras = sum(len(q["p"].strip()) + 1 for q in atual) + len(p["p"].strip())
        fim_frase = atual and atual[-1]["p"].strip()[-1:] in ".!?"
        if atual and (letras > 44 or p["i"] - atual[-1]["f"] > 0.9 or (fim_frase and len(atual) >= 3)):
            grupos.append(atual)
            atual = []
        atual.append(p)
    if atual:
        grupos.append(atual)
    # junta frase curta (menos de 1,6 s) com a próxima, se couber
    juntos = []
    for g in grupos:
        if juntos and juntos[-1][-1]["p"].strip()[-1:] not in ".!?" and (juntos[-1][-1]["f"] - juntos[-1][0]["i"] < 1.6) and sum(len(q["p"].strip()) + 1 for q in juntos[-1] + g) <= 52:
            juntos[-1] = juntos[-1] + g
        else:
            juntos.append(g)
    linhas = []
    for gi, g in enumerate(juntos):
        ini = g[0]["i"]
        prox = juntos[gi + 1][0]["i"] if gi + 1 < len(juntos) else ate
        fim = min(max(g[-1]["f"] + 0.6, ini + 1.6), prox, ate)
        if fim <= ini:
            continue
        palavras_g = [q["p"].strip() for q in g]
        texto = " ".join(palavras_g)
        if len(texto) > 26:  # quebra em 2 linhas equilibradas
            melhor = min(range(1, len(palavras_g)), key=lambda k: abs(len(" ".join(palavras_g[:k])) - len(" ".join(palavras_g[k:]))))
            texto = " ".join(palavras_g[:melhor]) + "\\N" + " ".join(palavras_g[melhor:])
        linhas.append(f"Dialogue: 0,{_t(ini)},{_t(fim)},Fala,,0,0,0,,{{\\fad(150,120)}}{texto}")
    cab = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 2

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Fala,Inter Medium,54,&H00FFFFFF,&H00FFFFFF,&H50000000,&H96000000,0,0,0,0,100,100,0.3,0,1,1.4,2.2,2,80,80,470,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    open(saida, "w", encoding="utf-8").write(cab + "\n".join(linhas) + "\n")
    return saida


def sombra_baixo(saida):
    """Escurece de leve só a parte de baixo (atrás da legenda e da marca), para ler bem em roupa ou fundo claro."""
    import numpy as np
    y = np.arange(H, dtype=np.float32) / H
    a = np.clip((y - 0.55) / 0.17, 0, 1) ** 1.4 * 115 + np.clip((y - 0.72) / 0.28, 0, 1) * 60
    arr = np.zeros((H, W, 4), dtype=np.uint8)
    arr[:, :, 3] = a.astype(np.uint8)[:, None]
    Image.fromarray(arr, "RGBA").save(saida)
    return saida


def editar_video(orig, spec, saida, dur, com_fala, maximo=45, palavras=None):
    dur_out = min(dur, maximo)
    ov = saida + ".ov.png"
    marca = saida + ".marca.png"
    camada_texto(spec).save(ov)
    camada_texto({}, so_marca=True).save(marca)
    fade_txt = max(4.0, min(7.0, dur_out * 0.45))
    vf = (f"[0:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1,fps=30,"
          f"eq=brightness=0.03:contrast=1.04:saturation=1.05,unsharp=5:5:0.5[v0];"
          f"[1:v]format=rgba,fade=t=out:st={fade_txt:.1f}:d=0.8:alpha=1[t];"
          f"[2:v]format=rgba,fade=t=in:st={fade_txt + 0.6:.1f}:d=0.8:alpha=1[m];"
          f"[v0][t]overlay=0:0[v1];[v1][m]overlay=0:0[v]")
    ass = legenda_ass(palavras, saida + ".ass", dur_out) if com_fala else None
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
    for f in (ov, marca, saida + ".ass", saida + ".sb.png"):
        if os.path.exists(f):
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
                 (r"\bPro\b", "Para o"), (r"\bPra\b", "Para"), (r"\btá\b", "está"), (r"\bTá\b", "Está")):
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
        api("avisar", {"texto": f"Alice aqui. Antes de postar um material seu fiquei com uma dúvida: {a['duvida']} Pode me responder aqui mesmo, por texto ou áudio."})
        log("DUVIDA", info["id"], a["duvida"])
        return
    if a.get("fornecedor"):
        a["chamada"] = a.get("chamada") or "Chama no direct"
    spec = {k: corrigir_texto(a.get(k)) for k in ("selo", "titulo", "linha", "chamada")}
    spec["pecas"] = a.get("pecas") or []
    nov = a.get("novidade") or {}
    if nov.get("nome") and nov.get("preco_novidade"):
        # peça nova que ainda não está no site: preço da fala dela (ou da resposta), junto das peças do site
        spec["pecas"] = spec["pecas"] + [{"id": None, "nome": nov["nome"], "preco": float(nov["preco_novidade"]), "promo": None, "tamanhos": nov.get("tamanhos") or []}]
    produtos = [{"id": p["id"], "preco": p["preco"], "promo": p.get("promo")} for p in spec["pecas"] if p.get("id")]
    nome = info["id"]
    agendados = []
    if video:
        dur = sondar(orig)[0]
        com_fala = len(fala.split()) >= 6
        if a.get("formato") == "reel" and com_fala and dur >= 8:
            out = os.path.join(MIDIA, nome + "_reel.mp4")
            editar_video(orig, spec, out, dur, True, maximo=90, palavras=palavras)
            capa = os.path.join(MIDIA, nome + "_capa.jpg")
            capa_de(out, capa, spec)
            t = agendar({"tipo": "reel", "video": URL_MIDIA + os.path.basename(out), "capa": URL_MIDIA + os.path.basename(capa),
                         "legenda": a.get("legenda", ""), "produtos": produtos, "origem": info["id"]})
            agendados.append(("reel", t))
        out = os.path.join(MIDIA, nome + "_story.mp4")
        editar_video(orig, spec, out, dur, com_fala, maximo=45, palavras=palavras)
        t = agendar({"tipo": "story", "video": URL_MIDIA + os.path.basename(out), "produtos": produtos, "origem": info["id"]})
        agendados.append(("story", t))
    else:
        out = os.path.join(MIDIA, nome + "_story.jpg")
        posicoes = []
        posicoes += [("tela", None), "faixa", "faixa_noite"]
        aprovado, problemas = False, ""
        estilo = escolher_estilo()
        r["estilo"] = estilo
        for pos in posicoes:
            if isinstance(pos, tuple):
                if not tela_cheia(orig, spec, out, estilo, pes=bool(a.get("pes_visiveis")), corpo=a.get("corpo")):
                    continue
                r["modelo"] = "tela"
            else:
                editar_foto(orig, spec, out, "faixa", "noite" if pos == "faixa_noite" else estilo)
                r["modelo"] = pos
            rv = revisar(out, spec)
            if rv.get("ok"):
                aprovado = True
                break
            problemas = rv.get("problemas") or "não passou na revisão"
            log("REVISAO", info["id"], str(pos)[:60], problemas)
            if rv.get("foto_ruim"):
                break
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


def revisar(caminho, spec):
    """Confere a arte pronta como um diretor de arte: corte, enquadramento, texto tapando peça/rosto, nitidez, preço por peça."""
    try:
        return api("revisar", {"imagem": b64(Image.open(caminho).convert("RGB"), 1080),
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
            reg[info["id"]] = {"orig": orig, "info": info, "em": time.time(), "pendente": True, "erros": 0}
            gravar(os.path.join(DATA, "material.json"), reg)
            api("marcar", {"id": info["id"], "status": "na_vps", "apagarPartes": True})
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
