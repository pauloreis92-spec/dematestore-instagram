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


def limpar_simbolos(t):
    """A fonte do post não tem emoji (saía um quadradinho no lugar): tira só os símbolos que ela não desenha."""
    import unicodedata
    fora = lambda c: unicodedata.category(c) in ("So", "Cs", "Co", "Cn") or c in "\u200d\u20e3" or "\ufe00" <= c <= "\ufe0f" or "\U0001f3fb" <= c <= "\U0001f3ff"
    return "\n".join(" ".join("".join(c for c in l if not fora(c)).split()) for l in (t or "").split("\n")).strip()


# (22/12/2026) Padrão único de texto: sempre embaixo, sempre branco, sem caixa atrás. Nome maior, preço em destaque, detalhe leve.
LARG_TXT = W - 150
BASE_STORY, BASE_REEL = 1650, 1470        # fim do texto, acima dos botões do Instagram (no reel a legenda sobe mais)


def _fonte(linha, primeira):
    if "R$" in linha:
        return "Medium", 46
    return ("SemiBold", 54) if primeira else ("Regular", 42)


def medir_texto(texto):
    d = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    larg, alt, itens, primeira = 0, 0, [], True
    for l in [x.strip() for x in (texto or "").split("\n")]:
        if not l:
            itens.append(("", None, 24))
            alt, primeira = alt + 24, True
            continue
        peso, tam = _fonte(l, primeira)
        f = inter(tam, peso)
        while d.textlength(l, font=f) > LARG_TXT and tam > 28:
            tam -= 2
            f = inter(tam, peso)
        h = int(tam * 1.3)
        itens.append((l, f, h))
        larg, alt, primeira = max(larg, d.textlength(l, font=f)), alt + h, False
    return int(larg), int(alt), itens


def camada_texto(texto, mascara, fundo, reel=False):
    """Texto no rodapé, do lado (esquerdo ou direito) que cobre menos a roupa. Em vez de caixa, um escurecido suave
    e sem borda atrás da letra, só o bastante para ler."""
    import numpy as np
    vazio = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    texto = limpar_simbolos(texto)
    if not texto:
        return vazio, None
    bw, bh, itens = medir_texto(texto)
    pm = np.zeros((H, W), dtype=bool) if mascara is None else np.asarray(mascara.convert("L").resize((W, H))) > 90
    y0 = (BASE_REEL if reel else BASE_STORY) - bh
    lados = []
    for alinh, x0 in (("esq", 75), ("dir", W - 75 - bw)):
        lados.append((float(pm[y0:y0 + bh, max(0, x0 - 20):x0 + bw + 20].mean()) + (0.06 if alinh == "dir" else 0), alinh, x0))
    cobre, alinh, x0 = min(lados)
    g = np.asarray(fundo.convert("L").resize((W, H)), dtype=np.float32)[y0:y0 + bh, max(0, x0):x0 + bw]
    claro = float(np.percentile(g, 85)) if g.size else 128.0
    forca = min(0.62, max(0.24, 1 - 105 / max(claro, 1)))      # fundo claro pede mais sombra; escuro, quase nada
    nuvem = Image.new("L", (W // 4, H // 4), 0)                # borrão grande em 1/4 do tamanho: leve para a VPS
    ImageDraw.Draw(nuvem).rounded_rectangle([(x0 - 70) / 4, (y0 - 40) / 4, (x0 + bw + 70) / 4, (y0 + bh + 40) / 4], radius=24, fill=int(255 * forca))
    nuvem = np.asarray(nuvem.filter(ImageFilter.GaussianBlur(17)).resize((W, H), Image.BICUBIC), dtype=np.float32)
    rampa = np.clip((np.arange(H) - (y0 - 260)) / 420.0, 0, 1)
    veu = np.maximum(nuvem, (rampa * rampa * (3 - 2 * rampa) * 255 * forca * 0.42)[:, None])
    camada = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    camada.putalpha(Image.fromarray(veu.astype("uint8")))
    txt = Image.new("RGBA", (W, H), (255, 255, 255, 0))
    d, y = ImageDraw.Draw(txt), y0
    for l, f, h in itens:
        if f is not None:
            d.text((x0 if alinh == "esq" else x0 + bw - d.textlength(l, font=f), y), l, font=f, fill=(255, 255, 255, 255))
        y += h
    sombra = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sombra.putalpha(txt.getchannel("A").filter(ImageFilter.GaussianBlur(5)).point(lambda v: int(v * 0.6)))
    return Image.alpha_composite(Image.alpha_composite(camada, sombra), txt), {"alinh": alinh, "x": x0, "y": y0, "cobre": round(cobre, 3)}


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
    """(22/12/2026) Recorte do original o mais perto possível de 9:16 sem cortar cabeça, pés nem barra da roupa.
    Se ainda sobrar lado vazio, quem completa é encher_lados() com a continuação do próprio ambiente."""
    alvo = 9 / 16
    if abs(w / h - alvo) / alvo < 0.02:
        return 0, 0, w, h
    if w / h > alvo:                      # mais larga: corta os lados
        cw = int(h * alvo)
        cx = w / 2 if caixa is None else (caixa[0] + caixa[2]) / 2
        if caixa is not None and (caixa[2] - caixa[0]) > cw * 0.94 and w / h > alvo * 1.10:
            return 0, 0, w, h             # não cabe sem cortar a pessoa: vai inteira
        x = int(min(max(0, cx - cw / 2), w - cw))
        return x, 0, x + cw, h
    ch = int(w / alvo)                    # mais alta (tela cheia do celular): corta em cima/embaixo
    falta = h - ch
    if caixa is None:
        topo = int(falta * 0.4)
        return 0, topo, w, topo + ch
    topo = min(falta, max(0, caixa[1] - int(0.02 * h)))
    if caixa[3] < h - 4:                  # pés na foto: só tira o chão que sobra
        baixo = min(falta - topo, max(0, h - caixa[3] - int(0.012 * h)))
        if falta - topo - baixo <= 0.03 * h:
            baixo = falta - topo
    else:                                 # já vem cortada embaixo: dá para tirar mais um pouco
        baixo = min(falta - topo, int(0.14 * h))
    return 0, topo, w, h - baixo


def _feather(fw, fh):
    """Máscara do original sobre o fundo: borda esfumada nos lados que não encostam na tela (sem linha marcada)."""
    m = Image.new("L", (W, H), 0)
    ox, oy = (W - fw) // 2, (H - fh) // 2
    b = 22
    ImageDraw.Draw(m).rectangle((ox + b if ox > 0 else -99, oy + b if oy > 0 else -99, ox + fw - b if ox > 0 else W + 99, oy + fh - b if oy > 0 else H + 99), fill=255)
    return m.filter(ImageFilter.GaussianBlur(b / 2.6)) if ox > 0 or oy > 0 else Image.new("L", (W, H), 255)


def _medidas(cw, ch):
    esc = min(W / cw, H / ch)
    fw, fh = min(W, round(cw * esc / 2) * 2), min(H, round(ch * esc / 2) * 2)
    return (W if W - fw < 8 else fw), (H if H - fh < 8 else fh)


def encher_lados(fg):
    """Completa a tela espelhando a borda do próprio ambiente, com leve desfoque: parece que a foto continua."""
    if fg.size == (W, H):
        return fg
    ox, oy = (W - fg.width) // 2, (H - fg.height) // 2
    cheio = Image.new("RGB", (W, H))
    cheio.paste(fg, (ox, oy))
    if ox > 0:
        cheio.paste(ImageOps.mirror(fg.crop((0, 0, ox, fg.height))), (0, oy))
        cheio.paste(ImageOps.mirror(fg.crop((fg.width - ox, 0, fg.width, fg.height))), (W - ox, oy))
    if oy > 0:
        cheio.paste(ImageOps.flip(fg.crop((0, 0, fg.width, oy))), (ox, 0))
        cheio.paste(ImageOps.flip(fg.crop((0, fg.height - oy, fg.width, fg.height))), (ox, H - oy))
    return Image.composite(cheio, cheio.filter(ImageFilter.GaussianBlur(36)), _feather(*fg.size))


def _mascara_quadro(m, c, fw, fh):
    if m is None:
        return None
    mb = Image.new("L", (W, H), 0)
    mb.paste(m.convert("L").crop(c).resize((fw, fh)), ((W - fw) // 2, (H - fh) // 2))
    return mb


def story_foto(orig):
    """Devolve (imagem 1080x1920 do ORIGINAL, máscara da pessoa no mesmo enquadramento)."""
    im = ImageOps.exif_transpose(Image.open(orig)).convert("RGB")
    m = mascara_pessoa(im)
    c = corte_916(im.width, im.height, _caixa_pessoa(m, im.width, im.height))
    fw, fh = _medidas(c[2] - c[0], c[3] - c[1])
    fg = im.crop(c).resize((fw, fh), Image.LANCZOS)
    if c[2] - c[0] > fw * 1.3:            # foto grande reduzida: devolve a nitidez que a redução tira
        fg = fg.filter(ImageFilter.UnsharpMask(radius=1.1, percent=45, threshold=2))
    return encher_lados(fg), _mascara_quadro(m, c, fw, fh)


def montar_foto(orig, texto, saida):
    base, m = story_foto(orig)
    cam, pos = camada_texto(texto, m, base)
    Image.alpha_composite(base.convert("RGBA"), cam).convert("RGB").save(saida, quality=95, subsampling=0)
    return pos


# ---------------- som: limpar a voz dela, música de fundo e escolhas (22/12/2026) ----------------
TRILHAS = {1: ("pop animado", "trilha1_pop_animado.mp3"), 2: ("violão leve", "trilha2_brasil_leve.mp3"),
           3: ("eletrônica elegante", "trilha3_premium_eletronica.mp3"), 4: ("alegre", "trilha4_alegre.mp3")}
ORDEM_TRILHAS = [3, 2, 1, 4]
RNN = os.path.join(REPO, "modelo", "ruido.rnnn")


def separar_comandos(texto):
    """A Joseane pode escrever, numa linha do texto, 'música: 2' (1 a 4, 'sem' ou 'original') e 'horário: 15h30'.
    Devolve (texto sem essas linhas, escolhas)."""
    import re
    fica, esc = [], {}
    for l in (texto or "").split("\n"):
        m = re.match(r"^\s*m[uú]sica\s*[:\-]?\s*(\d|sem\b.*|nenhuma|original|pop\b.*|viol[aã]o\b.*|eletr[oô]nica\b.*|alegre)\s*$", l, re.I)
        h = re.match(r"^\s*(?:hor[aá]rio|hora)\s*[:\-]?\s*(?:[aà]s\s*)?(\d{1,2})\s*(?:h|:)?\s*(\d{2})?\s*(?:h|min)?\s*$", l, re.I)
        if m:
            v = m.group(1).lower()
            if v.isdigit() and int(v) in TRILHAS:
                esc["musica"] = int(v)
            elif not v.isdigit():
                esc["musica"] = "original" if v == "original" else "sem" if v[:3] in ("sem", "nen") else {"p": 1, "v": 2, "e": 3, "a": 4}[v[0]]
        elif h and int(h.group(1)) < 24 and int(h.group(2) or 0) < 60:
            esc["hora"] = (int(h.group(1)), int(h.group(2) or 0))
        else:
            fica.append(l)
    return "\n".join(fica).strip(), esc


def tem_fala(orig, transcricao):
    """Fala de verdade: a transcrição tem palavras E sobra voz depois de limpar o ruído (passos e chiado não contam;
    transcrição às vezes inventa frase em vídeo mudo)."""
    import re
    t = (transcricao or "").strip()
    if len(t.split()) < 6 or re.search(r"amara\.org|legendas? pela|legendad[oa] por|inscreva-se|obrigad[oa] por assistir", t, re.I):
        return False
    r = subprocess.run(["ffmpeg", "-hide_banner", "-i", orig, "-vn", "-af", f"highpass=f=90,arnndn=m={RNN},ebur128", "-f", "null", "-"], capture_output=True, text=True).stderr
    m = re.findall(r"I:\s+(-?[\d.]+) LUFS", r)
    return not m or float(m[-1]) > -37


def escolher_musica(mid, r, reg):
    """Mantém a escolha dela; sem escolha, reveza para não sair sempre a mesma."""
    if r.get("musica") is None:
        ult = max((o for k, o in reg.items() if k != mid and isinstance(o.get("musica"), int)), key=lambda o: o.get("em", 0), default=None)
        i = ORDEM_TRILHAS.index(ult["musica"]) + 1 if ult and ult["musica"] in ORDEM_TRILHAS else 0
        r["musica"] = ORDEM_TRILHAS[i % len(ORDEM_TRILHAS)]
    return r["musica"]


def publicar_amostras():
    """As 4 músicas ficam em .../dm/musica_N.mp3 para ela ouvir antes de escolher."""
    import shutil
    for n, (_, arq) in TRILHAS.items():
        dest, fonte = os.path.join(MIDIA, f"musica_{n}.mp3"), os.path.join(REPO, "trilhas", arq)
        if os.path.exists(fonte) and not os.path.exists(dest):
            shutil.copy(fonte, dest)


def som(tem_audio, fala, musica, dur, idx):
    """(entradas extras, filtro, mapas) do áudio. Com fala: voz limpa na frente e música baixinha, que abaixa mais
    quando ela fala. Sem fala: sai o barulho e fica só a música."""
    trilha = os.path.join(REPO, "trilhas", TRILHAS[musica][1]) if musica in TRILHAS else None
    if musica == "original":
        return [], "", (["-map", "0:a:0"] if tem_audio else [])
    fim = max(0, dur - 1.2)
    voz = f"[0:a:0]highpass=f=90,arnndn=m={RNN},afftdn=nr=8:nf=-45,loudnorm=I=-15:TP=-1.5:LRA=9,aresample=48000,aformat=channel_layouts=stereo"
    if tem_audio and fala:
        if not trilha:
            return [], f";{voz}[som]", ["-map", "[som]"]
        return (["-stream_loop", "-1", "-i", trilha],
                f";{voz},apad,atrim=0:{dur:.2f},asplit[vz][sc];[{idx}:a]aresample=48000,aformat=channel_layouts=stereo,atrim=0:{dur:.2f},volume=0.17,"
                f"afade=t=in:d=0.6,afade=t=out:st={fim:.2f}:d=1.2[mus];[mus][sc]sidechaincompress=threshold=0.03:ratio=5:attack=40:release=600[mb];"
                f"[vz][mb]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.89:level=0,aresample=48000[som]", ["-map", "[som]"])
    if not trilha:
        return [], "", []
    return (["-stream_loop", "-1", "-i", trilha],
            f";[{idx}:a]aresample=48000,aformat=channel_layouts=stereo,atrim=0:{dur:.2f},volume=0.7,afade=t=in:d=0.4,afade=t=out:st={fim:.2f}:d=1.2[som]", ["-map", "[som]"])


def acompanhar(orig, w, h, dur, ch):
    """(22/12/2026) Vídeo mais alto que a tela (celular em tela cheia): em vez de encolher e deixar faixa nos lados,
    a janela 9:16 acompanha a pessoa, subindo e descendo devagar. Cabeça tem prioridade; pés entram quando cabem.
    Devolve (expressão da posição para o ffmpeg, máscara da pessoa já dentro da janela)."""
    import numpy as np
    n = int(min(40, max(4, round(dur / 0.6))))
    passo, folga, alvos, masc = dur / n, h - ch, [], []
    for i in range(n):
        b = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{passo * (i + 0.5):.2f}", "-i", orig, "-frames:v", "1", "-vf", "scale=360:-2", "-f", "image2", "-c:v", "mjpeg", "-"], capture_output=True).stdout
        m = mascara_pessoa(Image.open(io.BytesIO(b)).convert("RGB")) if b else None
        cx = _caixa_pessoa(m, w, h)
        masc.append(m)
        if cx is None:
            alvos.append(None)
            continue
        topo = max(0, cx[1] - 0.025 * h)                      # onde a janela pode começar sem cortar a cabeça
        pes = cx[3] + 0.015 * h - ch if cx[3] < h - 4 else topo * 0.5   # onde precisa começar para mostrar os pés
        alvos.append(float(min(folga, max(0, min(topo, max(pes, topo * 0.5))))))
    validos = [(i, a) for i, a in enumerate(alvos) if a is not None]
    if not validos:
        return str(int(folga * 0.4)), None
    y = np.interp(range(n), [i for i, _ in validos], [a for _, a in validos])
    y = np.array([np.median(y[max(0, i - 1):i + 2]) for i in range(n)])      # tira erro isolado do recorte
    k = np.exp(-0.5 * (np.arange(-4, 5) * passo / 0.7) ** 2)
    y = np.convolve(np.pad(y, 4, mode="edge"), k / k.sum(), mode="valid")
    soma, nm = None, 0                                        # média: o texto vai para o lado onde ela passa menos tempo
    for m, y0 in zip(masc, y):
        if m is not None:
            q = m.convert("L").resize((W // 4, round(h * W / w / 4))).crop((0, round(y0 * W / w / 4), W // 4, round(y0 * W / w / 4) + H // 4))
            q = np.asarray(q.resize((W // 4, H // 4)), dtype=np.float32)
            soma, nm = (q if soma is None else soma + q), nm + 1
    mu = Image.fromarray((soma / nm).astype("uint8")) if nm else None
    expr = f"{y[0]:.1f}" + "".join(f"+({y[i + 1] - y[i]:.1f})*clip((t-{passo * (i + 0.5):.3f})/{passo:.3f},0,1)" for i in range(n - 1) if abs(y[i + 1] - y[i]) >= 0.05)
    return expr, (mu.resize((W, H)) if mu is not None else None)


def montar_video(orig, texto, saida, maximo, reel=False, fala=False, musica=None):
    """Vídeo ORIGINAL preenchendo a tela sem cortar a pessoa, com a voz limpa e música de fundo (ver som())."""
    from PIL import ImageChops
    dur, w, h, tem_audio = sondar(orig)
    dur_out = min(dur, maximo)
    segue = None
    if h / w > 16 / 9 * 1.02:
        ch = int(w * 16 / 9) // 2 * 2
        segue, mq = acompanhar(orig, w, h, dur_out, ch)
        fw, fh, qs = W, H, quadros(orig, dur_out, 1)
        meio = (h - ch) // 2
        fundo = qs[0].resize((w, h)).crop((0, meio, w, meio + ch)).resize((W, H)) if qs else Image.new("RGB", (W, H), (120, 120, 120))
        corta = f"[0:v]setpts=PTS-STARTPTS,fps=30,format=yuv444p,crop={w}:{ch}:0:'{segue}',scale={W}:{H}:flags=lanczos,setsar=1"
    else:
        qs, mu = quadros(orig, dur_out, 5), None
        for q in qs:
            m1 = mascara_pessoa(q)
            if m1 is not None:
                m1 = m1.convert("L").resize((w, h))
                mu = m1 if mu is None else ImageChops.lighter(mu, m1)
        c = corte_916(w, h, _caixa_pessoa(mu, w, h))
        fw, fh = _medidas(c[2] - c[0], c[3] - c[1])
        mq = _mascara_quadro(mu, c, fw, fh)
        fundo = encher_lados(qs[len(qs) // 2].resize((w, h)).crop(c).resize((fw, fh))) if qs else Image.new("RGB", (W, H), (120, 120, 120))
        corta = f"[0:v]setpts=PTS-STARTPTS,fps=30,crop={c[2] - c[0]}:{c[3] - c[1]}:{c[0]}:{c[1]},scale={fw}:{fh}:flags=lanczos,setsar=1"
    ox, oy = (W - fw) // 2, (H - fh) // 2
    temp = [saida + ".txt.png"]
    if ox > 0 or oy > 0:
        if ox > 0:
            borda = (f"[a]crop={ox}:{fh}:0:0,hflip[e];[c]crop={ox}:{fh}:{fw - ox}:0,hflip[d];[e][m][d]hstack=3")
        else:
            borda = (f"[a]crop={fw}:{oy}:0:0,vflip[e];[c]crop={fw}:{oy}:0:{fh - oy},vflip[d];[e][m][d]vstack=3")
        temp.append(saida + ".masc.png")
        _feather(fw, fh).save(temp[1])
        vf = (f"{corta},split=3[a][m][c];{borda},split[x][z];[z]gblur=sigma=36[bg];"
              f"[2:v]format=gray[k];[x]format=yuva420p[xa];[xa][k]alphamerge[fa];[bg][fa]overlay=0:0[b]")
    else:
        vf = corta + "[b]"
    cam, pos = camada_texto(texto, mq, fundo, reel=reel)
    cam.save(temp[0])
    cmd = ["ffmpeg", "-y", "-v", "error", "-t", f"{dur_out:.2f}", "-i", orig]
    for p in temp:
        cmd += ["-loop", "1", "-framerate", "30", "-t", f"{dur_out:.2f}", "-i", p]
    entra, filtro, mapa = som(tem_audio, fala, musica, dur_out, len(temp) + 1)
    cmd += entra + ["-filter_complex", vf + ";[b][1:v]overlay=0:0,format=yuv420p[v]" + filtro, "-map", "[v]"] + mapa
    if mapa:
        cmd += ["-c:a", "aac", "-b:a", "192k", "-ar", "48000"]
    cmd += ["-t", f"{dur_out:.2f}", "-c:v", "libx264", "-preset", "fast", "-crf", "17", "-maxrate", "20M", "-bufsize", "30M", "-pix_fmt", "yuv420p",
            "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-r", "30", "-movflags", "+faststart", saida]
    try:
        run(cmd)
    finally:
        for p in temp:
            if os.path.exists(p):
                os.remove(p)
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
    antes = dict(r.get("agendados") or r.get("antes") or [])     # horários já marcados (mantém se ela só editou o texto)
    r["antes"] = list(antes.items())          # se a montagem falhar, a nova tentativa não perde o horário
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
    manual, aviso_hora = info.get("texto_manual"), ""
    if manual is not None:
        bruto = manual
        manual, esc = separar_comandos(bruto)
        if esc and not manual:            # ela só mudou a música ou o horário: o texto continua o que estava
            manual = r.get("texto_post", "")
        if "musica" in esc:
            r["musica"] = esc["musica"]
        if "hora" in esc:
            agora = datetime.now(BRT)
            novo = agora.replace(hour=esc["hora"][0], minute=esc["hora"][1], second=0, microsecond=0)
            ja_foi = any(t and t[:16] <= agora.isoformat()[:16] for t in antes.values())
            if dia_de(r) == agora.date() and novo > agora + timedelta(minutes=4) and not ja_foi:
                antes = {"story": novo.isoformat(timespec="minutes"), "reel": novo.isoformat(timespec="minutes")}
                r["hora_dela"] = True
            else:
                aviso_hora = "esse horário já passou" if not ja_foi else "esse post já foi ao ar"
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
    r["texto_post"] = texto
    produtos = [{"id": p["id"], "preco": p["preco"], "promo": p.get("promo")} for p in pecas if p.get("id")]
    agendados, previa = [], None
    if video:
        falou = tem_audio and tem_fala(orig, r.get("fala_txt"))
        musica = escolher_musica(mid, r, reg)
        dica = info.get("dica") or {}
        formato = dica.get("formato") if dica.get("formato") in ("story", "reel") else a.get("formato")
        if formato == "reel" and dur >= 8 and (dica.get("formato") == "reel" or falou):
            out = os.path.join(MIDIA, mid + "_reel.mp4")
            montar_video(orig, texto, out, REEL_MAX, reel=True, fala=falou, musica=musica)
            capa = os.path.join(MIDIA, mid + "_capa.jpg")
            run(["ffmpeg", "-y", "-v", "error", "-ss", "1", "-i", out, "-frames:v", "1", "-q:v", "2", capa])
            t = agendar_em({"tipo": "reel", "video": URL_MIDIA + os.path.basename(out), "capa": URL_MIDIA + os.path.basename(capa),
                            "legenda": legenda, "produtos": produtos, "origem": mid}, antes.get("reel"), r)
            agendados.append(("reel", t))
            previa = URL_MIDIA + os.path.basename(out)
        if not previa:   # (15/12/2026) um material vira UM post só: reel OU story (antes saía o mesmo vídeo duas vezes)
            out = os.path.join(MIDIA, mid + "_story.mp4")
            montar_video(orig, texto, out, STORY_MAX, fala=falou, musica=musica)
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
    r.pop("antes", None)
    r["pecas"] = [p["id"] for p in pecas if p.get("id")]
    r["pendente"] = False
    quando = ", ".join(f"{'Reel' if k == 'reel' else 'Story'} {t:%d/%m às %H:%M}" for k, t in agendados if t) or "não coube hoje (só posto no dia em que você manda)"
    if video:
        nome_mus = f"música {r['musica']} ({TRILHAS[r['musica']][0]})" if r["musica"] in TRILHAS else "som original" if r["musica"] == "original" else "sem música"
        quando += f" · {nome_mus}"
    if any(t for _, t in agendados):
        quando += " · para mudar, escreva no texto: horário: 15h30" + (" ou música: 1 pop, 2 violão, 3 eletrônica, 4 alegre, sem" if video else "")
    if aviso_hora:
        quando += f" · {aviso_hora}"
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
                if st and ps and all(st.get(p, {}).get("status") not in ("disponivel",) for p in ps):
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


ESPERAS = [2, 5, 10, 20, 40, 60, 60, 60, 60, 60]     # minutos entre uma tentativa e outra


def main():
    reg = ler(os.path.join(DATA, "material.json"), {})
    avisos = ler(os.path.join(DATA, "material_avisos.json"), {})
    try:
        pend = api("pendentes")
    except Exception as e:
        log("sem conexão com o app:", e)
        return
    try:
        publicar_amostras()
    except Exception as e:
        log("aviso amostras:", e)
    # 1) traz os originais para cá e libera o espaço no app; texto editado por ela -> refaz
    for info in pend:
        r = reg.get(info["id"])
        if info.get("status") == "respondido" and r and r.get("orig") and os.path.exists(r["orig"]):
            r.update({"info": info, "pendente": True, "erros": 0, "tentar_em": 0})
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
        if not r.get("pendente") or time.time() < r.get("tentar_em", 0):
            continue
        try:
            processar(r["info"], reg)
        except Exception as e:
            log("ERRO", mid, e)
            r["erros"] = r.get("erros", 0) + 1
            # (22/12/2026) falha do servidor ou da IA costuma passar: tenta de novo com espera crescente, por até umas 6 horas
            r["tentar_em"] = time.time() + ESPERAS[min(r["erros"], len(ESPERAS)) - 1] * 60
            if r["erros"] > len(ESPERAS):
                r["pendente"] = False
                try:
                    api("marcar", {"id": mid, "status": "erro", "motivo": str(e)[:200]})
                except Exception:
                    pass
        gravar(os.path.join(DATA, "material.json"), reg)
    try:
        # (22/12/2026) a cada 15 min basta: antes ia a cada 90 s e gastava chamadas da Netlify à toa
        marca = os.path.join(DATA, "metricas_em.json")
        if time.time() - ler(marca, {}).get("em", 0) >= 900:
            gravar(marca, {"em": time.time()})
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
