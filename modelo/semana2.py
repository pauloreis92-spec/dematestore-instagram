"""Semana 14-20/12 refeita: reels com vídeos reais editados, stories em vídeo com pergunta, carrosséis e stories de peça."""
import json, os, subprocess, sys
sys.path.insert(0, "/home/claude/demate")
from reel_videos import montar, clipe, W, H
from gerar_artes import serif, inter, espacado, brl
from PIL import Image, ImageDraw

REPO = "/home/claude/dematestore-instagram"
V = "/home/claude/vids/"
TR = "/home/claude/autobrasil-instagram/trilhas/"
P = {p["slug"]: p for p in json.load(open("/home/claude/dl/products.json"))}
SITE = "usedemate.com.br"
RODAPE = ("\n\nEm Lages a entrega é grátis e você pode provar em casa com a malinha Dematé. "
          "Para todo SC, compra pelo site com frete grátis acima de R$ 199 e até 3x sem juros.\n"
          "usedemate.com.br · direct ou WhatsApp (49) 99941-2908")
TAGS = "\n\n#dematestore #modafeminina #lagessc #lages #serracatarinense #lookdodia"
SO_GERAR_FILA = "--fila" in sys.argv


def nome(s):
    return P[s]["name"].replace("  ", " ")


def ptxt(s):
    p = P[s]
    t = f"de {brl(p['price'])} por {brl(p['promo_price'])}" if p["promo_price"] else brl(p["price"])
    return t + (" · tam. " + " ".join(p["sizes"]) if p["sizes"] else "")


def prod(*slugs):
    return [{"id": P[s]["id"], "preco": P[s]["price"], "promo": P[s]["promo_price"]} for s in slugs]


def c(slug, ini, dur=3.4, rot=None):
    p = P[slug]
    return {"src": V + slug + ".mp4", "ini": ini, "dur": dur, "nome": rot or nome(slug), "preco": p["price"], "promo": p["promo_price"], "tam": p["sizes"]}


fila = {}
reels = []
def add(dia, it):
    fila.setdefault(dia, []).append(it)


def reel(dia, hora, arq, titulo, clipes, trilha, legenda, slugs):
    saida = f"videos/{dia}/{arq}.mp4"
    os.makedirs(f"{REPO}/videos/{dia}", exist_ok=True)
    reels.append({"titulo": titulo, "clipes": clipes, "trilha": trilha, "saida": f"{REPO}/{saida}", "capa": f"{REPO}/videos/{dia}/{arq}_capa.jpg"})
    add(dia, {"quando": f"{dia}T{hora}:00-03:00", "tipo": "reel", "video": saida, "capa": f"videos/{dia}/{arq}_capa.jpg",
              "produtos": prod(*slugs), "legenda": legenda + RODAPE + TAGS, "facebook": True})


story_videos = []
def story_video(dia, hora, arq, slug, ini, dur, selo, l1, l2, chamada, trilha, mostrar_preco=True):
    saida = f"videos/{dia}/{arq}.mp4"
    os.makedirs(f"{REPO}/videos/{dia}", exist_ok=True)
    story_videos.append(dict(slug=slug, ini=ini, dur=dur, selo=selo, l1=l1, l2=l2, chamada=chamada, trilha=trilha,
                             linha=(nome(slug) + " · " + ptxt(slug)) if mostrar_preco else "", saida=f"{REPO}/{saida}"))
    add(dia, {"quando": f"{dia}T{hora}:00-03:00", "tipo": "story", "video": saida, "produtos": prod(slug) if mostrar_preco else [], "facebook": True})


def foto_story(dia, hora, img, slug=None):
    it = {"quando": f"{dia}T{hora}:00-03:00", "tipo": "story", "imagem": img, "facebook": True}
    if slug:
        it["produtos"] = prod(slug)
    add(dia, it)


def carrossel(dia, hora, base, slugs, legenda):
    imgs = sorted(f"artes/{dia}/{f}" for f in os.listdir(f"{REPO}/artes/{dia}") if f.startswith(base + "_"))
    prods = [dict(x, imagem=im) for x, im in zip(prod(*slugs), imgs)]
    add(dia, {"quando": f"{dia}T{hora}:00-03:00", "tipo": "carrossel", "imagens": imgs, "produtos": prods,
              "legenda": legenda + RODAPE + TAGS, "facebook": True})


def render_story_video(s):
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    g = Image.new("L", (1, H))
    for y in range(H):
        t = max(0, (y - H * 0.64) / (H * 0.36)); g.putpixel((0, y), int(180 * t ** 1.4))
    img = Image.composite(Image.new("RGBA", (W, H), (10, 8, 7, 255)), img, g.resize((W, H)))
    d = ImageDraw.Draw(img); b = (255, 255, 255, 255)
    espacado(d, (W / 2, H - 440), s["selo"].upper(), inter(26, "Regular"), b, gap=7)
    d.text((W / 2, H - 390), s["l1"], font=serif(88, "Light"), fill=b, anchor="ma")
    d.text((W / 2, H - 292), s["l2"], font=serif(88, "Light", italic=True), fill=b, anchor="ma")
    if s["linha"]:
        d.text((W / 2, H - 170), s["linha"], font=inter(34, "Light"), fill=b, anchor="ma")
    espacado(d, (W / 2, H - 100), s["chamada"].upper(), inter(24, "Regular"), b, gap=5)
    img.save("/tmp/sv_ov.png")
    clipe(V + s["slug"] + ".mp4", s["ini"], s["dur"], "/tmp/sv_ov.png", "/tmp/sv.mp4")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", "/tmp/sv.mp4", "-i", s["trilha"], "-filter_complex",
                    f"[1:a]atrim=0:{s['dur']},afade=t=in:d=0.3,afade=t=out:st={s['dur']-1.5}:d=1.5[a]", "-map", "0:v", "-map", "[a]",
                    "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", "-shortest", s["saida"]], check=True)
    print("ok", s["saida"])


T1, T2, T3, T4, T5 = (TR + x for x in ("trilha3_premium_eletronica.mp3", "trilha2_brasil_leve.mp3", "trilha1_pop_animado.mp3",
                                         "trilha5_familia_alegre.mp3", "trilha4_rock_aventura.mp3"))

# ---------------- Segunda 14 ----------------
D = "2026-12-14"
story_video(D, "11:00", "sv_jeans", "calca-jeans-acinzentada-nseo", 0.6, 7, "Enquete do dia", "Jeans reto", "ou wide leg?",
            "Responde aqui: reto ou wide", T2)
carrossel(D, "15:30", "alfaiataria", ["blazer-thhi", "calca-alfaiataria-ynmd", "camisa-qwfx"],
          "Chegou alfaiataria nova na Dematé.\n\n"
          f"Blazer vinho com faixa na cintura: {ptxt('blazer-thhi')}\n"
          f"Calça de alfaiataria lilás, cintura alta: {ptxt('calca-alfaiataria-ynmd')}\n"
          f"Camisa off-white bordada com amarração: {ptxt('camisa-qwfx')}\n\n"
          "Do trabalho ao jantar de fim de ano. Qual delas você levaria primeiro?")
reel(D, "18:30", "jeans", ["Quatro jeans,", "quatro jeitos de usar"],
     [c("calca-jeans-2hoi", 3.4), c("calca-jeans-acinzentada-nseo", 0.8), c("calca-jeans-sarja-mde5", 3.2), c("calca-jeans-rose-0bpy", 1.0)], T3,
     "Quatro modelagens de jeans para você achar a sua.\n\n"
     f"Calça Jeans: {ptxt('calca-jeans-2hoi')}\nCalça Jeans Acinzentada: {ptxt('calca-jeans-acinzentada-nseo')}\n"
     f"Calça Jeans Sarja: {ptxt('calca-jeans-sarja-mde5')}\nCalça Jeans Rosê: {ptxt('calca-jeans-rose-0bpy')}\n\n"
     "Qual é a sua: a 1, a 2, a 3 ou a 4? Comenta o número.",
     ["calca-jeans-2hoi", "calca-jeans-acinzentada-nseo", "calca-jeans-sarja-mde5", "calca-jeans-rose-0bpy"])
foto_story(D, "20:30", f"artes/{D}/s2.jpg")  # malinha Lages

# ---------------- Terça 15 ----------------
D = "2026-12-15"
foto_story(D, "09:30", f"artes/{D}/s1.jpg", "bermuda-couro-p-u-bt6n")
story_video(D, "12:30", "sv_estampa", "vestido-estampado-ecv4", 3.0, 7, "Para a ceia", "Estampa", "ou liso?", "Responde aqui: estampa ou liso", T4)
foto_story(D, "15:00", f"artes/{D}/s2.jpg", "calca-alfaiataria-reta-gj55")
reel(D, "18:30", "achados", ["Achados de", "até R$ 80"],
     [c("blusa-fucsia-e6u2", 1.0), c("saia-pareo-midi-1m2a", 3.4), c("blusa-manga-longa-npjz", 3.6), c("calca-crepe-pobc", 0.8), c("vestido-estampado-ecv4", 3.4)], T3,
     "Achados de até R$ 80, enquanto durarem. Muitas são peças únicas.\n\n"
     f"Blusa Fúcsia: {ptxt('blusa-fucsia-e6u2')}\nSaia Pareô Midi: {ptxt('saia-pareo-midi-1m2a')}\n"
     f"Blusa Manga Longa: {ptxt('blusa-manga-longa-npjz')}\nCalça Crepe: {ptxt('calca-crepe-pobc')}\nVestido Estampado: {ptxt('vestido-estampado-ecv4')}\n\n"
     "Viu a sua? Chama no direct que a gente separa.",
     ["blusa-fucsia-e6u2", "saia-pareo-midi-1m2a", "blusa-manga-longa-npjz", "calca-crepe-pobc", "vestido-estampado-ecv4"])

# ---------------- Quarta 16 ----------------
D = "2026-12-16"
foto_story(D, "09:30", f"artes/{D}/s1.jpg", "vestido-estampado-ecv4")
story_video(D, "12:30", "sv_saia_jeans", "saia-longa-jeans-ut73", 3.2, 7, "Pergunta de estilo", "Saia longa jeans", "com tênis?", "Responde aqui: sim ou não", T2)
carrossel(D, "15:00", "festas", ["vestido-longo-n59q", "vestido-poa-0f7t", "vestido-tule-estampado-3jln", "vestido-couro-p-u-4ze7"],
          "Quatro vestidos para Natal e Ano-Novo, cada um com uma energia.\n\n"
          f"Vestido longo branco com barra bordada: {ptxt('vestido-longo-n59q')}\nVestido poá gola alta: {ptxt('vestido-poa-0f7t')}\n"
          f"Vestido de tule estampado, um ombro só: {ptxt('vestido-tule-estampado-3jln')}\nVestido de couro P.U com faixa: {ptxt('vestido-couro-p-u-4ze7')}\n\n"
          "Arrasta e conta nos comentários: qual é o seu para a ceia?")
reel(D, "18:30", "alfaiataria_reel", ["Do trabalho", "à confraternização"],
     [c("calca-alfaiataria-reta-gj55", 3.4), c("camisa-oversized-2sog", 3.6), c("blusa-ampla-nn5k", 3.4), c("body-poliamida-qdzj", 0.6, 3.0)], T1,
     "Peças que vão do expediente à confraternização sem trocar de roupa.\n\n"
     f"Calça Alfaiataria Reta: {ptxt('calca-alfaiataria-reta-gj55')}\nCamisa Oversized: {ptxt('camisa-oversized-2sog')}\n"
     f"Blusa Ampla: {ptxt('blusa-ampla-nn5k')}\nBody Poliamida: {ptxt('body-poliamida-qdzj')}\n\nSalva para lembrar na hora de montar o look.",
     ["calca-alfaiataria-reta-gj55", "camisa-oversized-2sog", "blusa-ampla-nn5k", "body-poliamida-qdzj"])
foto_story(D, "20:30", f"artes/{D}/s2.jpg")  # longo ou midi

# ---------------- Quinta 17 ----------------
D = "2026-12-17"
foto_story(D, "09:30", f"artes/{D}/s1.jpg", "blusa-fucsia-e6u2")
story_video(D, "12:30", "sv_oversized", "camisa-oversized-2sog", 3.0, 7, "Como você usa?", "Camisa aberta", "ou amarrada?", "Responde aqui: aberta ou amarrada", T4)
foto_story(D, "15:00", f"artes/{D}/s2.jpg", "casaco-trench-coat-sgbt")
reel(D, "18:30", "saias", ["Saias longas:", "a peça do verão"],
     [c("saia-longa-0reb", 3.6), c("saia-longa-jeans-ut73", 3.4), c("saia-longa-vo62", 4.0, rot="Saia Longa"), c("saia-longa-oyxd", 3.6, rot="Saia Longa")], T2,
     "Saia longa é leveza, conforto e elegância no calor.\n\n"
     f"Saia Longa off-white: {ptxt('saia-longa-0reb')}\nSaia Longa Jeans: {ptxt('saia-longa-jeans-ut73')}\n"
     f"Saia Longa bege: {ptxt('saia-longa-vo62')}\nSaia Longa rosê: {ptxt('saia-longa-oyxd')}\n\nQual combina mais com você?",
     ["saia-longa-0reb", "saia-longa-jeans-ut73", "saia-longa-vo62", "saia-longa-oyxd"])

# ---------------- Sexta 18 ----------------
D = "2026-12-18"
foto_story(D, "09:30", f"artes/{D}/s1.jpg", "regata-crepe-p0vp")
story_video(D, "12:30", "sv_body", "body-poliamida-qdzj", 2.6, 3.0, "Detalhe que encanta", "Costas", "à mostra?", "Responde aqui: sim ou não", T1)
carrossel(D, "15:00", "precos", ["bermuda-couro-p-u-bt6n", "blusa-fucsia-e6u2", "vestido-estampado-ecv4", "saia-pareo-midi-1m2a"],
          "Peças com preço especial, enquanto durarem:\n\n" + "\n".join(f"{nome(s)}: {ptxt(s)}" for s in ["bermuda-couro-p-u-bt6n", "blusa-fucsia-e6u2", "vestido-estampado-ecv4", "saia-pareo-midi-1m2a"]) +
          "\n\nPeças únicas ou com poucos tamanhos. Viu a sua? Chama no direct.")
reel(D, "18:30", "branco", ["Branco", "para o Ano-Novo"],
     [c("vestido-longo-n59q", 4.4), c("blusa-assimetrica-muscle-a7m7", 6.0), c("regata-crepe-p0vp", 3.2), c("blusa-ampla-nn5k", 6.2)], T1,
     "Branco para a virada, do jeito Dematé.\n\n"
     f"Vestido Longo: {ptxt('vestido-longo-n59q')}\nBlusa Assimétrica Muscle: {ptxt('blusa-assimetrica-muscle-a7m7')}\n"
     f"Regata Crepe: {ptxt('regata-crepe-p0vp')}\nBlusa Ampla: {ptxt('blusa-ampla-nn5k')}\n\nJá escolheu o seu?",
     ["vestido-longo-n59q", "blusa-assimetrica-muscle-a7m7", "regata-crepe-p0vp", "blusa-ampla-nn5k"])
foto_story(D, "20:30", f"artes/{D}/s2.jpg")  # compre pelo site

# ---------------- Sábado 19 ----------------
D = "2026-12-19"
foto_story(D, "10:00", f"artes/{D}/s1.jpg", "conjunto-alfaiataria-cinza-1tn8")
foto_story(D, "13:00", f"artes/{D}/s2.jpg", "calca-jeans-2hoi")
reel(D, "18:00", "cores_natal", ["As cores", "do Natal"],
     [c("blusa-crepe-laco-kom3", 3.6, rot="Blusa Crepe Laço"), c("blusa-manga-longa-npjz", 3.4), c("saia-longa-oyxd", 3.4, rot="Saia Longa"), c("blusa-fucsia-e6u2", 3.4)], T4,
     "Vermelho, verde e bordô: as cores do Natal em peças que você usa o ano inteiro.\n\n"
     f"Blusa Crepe Laço: {ptxt('blusa-crepe-laco-kom3')}\nBlusa Manga Longa: {ptxt('blusa-manga-longa-npjz')}\n"
     f"Saia Longa rosê: {ptxt('saia-longa-oyxd')}\nBlusa Fúcsia: {ptxt('blusa-fucsia-e6u2')}\n\nQual cor você vai usar na ceia?",
     ["blusa-crepe-laco-kom3", "blusa-manga-longa-npjz", "saia-longa-oyxd", "blusa-fucsia-e6u2"])

# ---------------- Domingo 20 ----------------
D = "2026-12-20"
foto_story(D, "11:00", f"artes/{D}/s1.jpg", "vestido-couro-p-u-4ze7")
carrossel(D, "18:00", "reveillon", ["vestido-longo-n59q", "conjunto-off-b9uj", "regata-crepe-p0vp", "blusa-ampla-nn5k", "camisa-qwfx"],
          "Separamos as peças claras da loja para a virada.\n\n" + "\n".join(f"{nome(s)}: {ptxt(s)}" for s in ["vestido-longo-n59q", "conjunto-off-b9uj", "regata-crepe-p0vp", "blusa-ampla-nn5k", "camisa-qwfx"]) +
          "\n\nMonta o seu look e manda pra gente no direct.")

for dia, itens in fila.items():
    itens.sort(key=lambda x: x["quando"])
    json.dump(itens, open(f"{REPO}/fila/{dia}.json", "w"), ensure_ascii=False, indent=1)
print(sum(len(v) for v in fila.values()), "itens;", len(reels), "reels;", len(story_videos), "stories em vídeo")
if not SO_GERAR_FILA:
    for s in story_videos:
        render_story_video(s)
    for r in reels:
        montar(r)
