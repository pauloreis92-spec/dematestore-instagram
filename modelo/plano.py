"""Semana 14 a 20/12/2026 da @dematestore. Gera specs das artes, specs dos reels e a fila.
Preços e tamanhos vêm do site (Supabase) conferidos em 13/12/2026; o publicador confere de novo na hora."""
import json, os

S = json.load(open("/home/claude/sel.json"))
OUT = "/home/claude/dematestore-instagram"
FOT = "/home/claude/fotos/"

def p(slug):
    return S[slug]

SITE = "usedemate.com.br"
RODAPE = ("\n\nAtendimento personalizado e entrega grátis em Lages. Em Lages você ainda pode provar em casa com a malinha Dematé."
          "\nPeças no site " + SITE + " · direct ou WhatsApp (49) 99941-2908")
TAGS = "\n\n#dematestore #modafeminina #lagessc #lages #serracatarinense #lookdodia"

def brl(v):
    return "R$ " + (f"{v:,.0f}" if v == int(v) else f"{v:,.2f}").replace(",", "X").replace(".", ",").replace("X", ".")

def preco_txt(d):
    t = f"de {brl(d['preco'])} por {brl(d['promo'])}" if d["promo"] else brl(d["preco"])
    if d["tam"]:
        t += " · tam. " + " ".join(d["tam"])
    return t

artes, reels, fila = [], [], {}

def add(dia, item):
    fila.setdefault(dia, []).append(item)

def story(dia, hora, slug, foto_i, nome, n, **kw):
    d = p(slug)
    saida = f"artes/{dia}/s{n}.jpg"
    spec = {"tipo": "story", "foto": FOT + f"{slug}_{foto_i}.jpg", "saida": f"{OUT}/{saida}", "titulo": nome,
            "preco": kw.get("preco", d["preco"]), "promo": kw.get("promo", d["promo"]),
            "linha": kw.get("linha", ("Tamanho " + " · ".join(d["tam"])) if d["tam"] else "Tamanhos no direct"),
            "chamada": kw.get("chamada", "Responde aqui que a gente separa pra você"), "selo": kw.get("selo")}
    if kw.get("sem_preco"):
        spec["preco"] = spec["promo"] = None
    artes.append(spec)
    item = {"quando": f"{dia}T{hora}:00-03:00", "tipo": "story", "imagem": saida, "facebook": True}
    if not kw.get("sem_preco"):
        item["produtos"] = [{"id": d["id"], "preco": d["preco"], "promo": d["promo"]}]
    add(dia, item)

def carrossel(dia, hora, nome, titulo_capa, pecas, legenda):
    imgs, prods = [], []
    for i, (slug, fi) in enumerate(pecas):
        d = p(slug)
        saida = f"artes/{dia}/{nome}_{i+1}.jpg"
        artes.append({"tipo": "slide", "foto": FOT + f"{slug}_{fi}.jpg", "saida": f"{OUT}/{saida}", "nome": d["nome"],
                      "preco": d["preco"], "promo": d["promo"], "tam": d["tam"], "titulo_capa": titulo_capa if i == 0 else None})
        imgs.append(saida)
        prods.append({"id": d["id"], "preco": d["preco"], "promo": d["promo"], "imagem": saida})
    add(dia, {"quando": f"{dia}T{hora}:00-03:00", "tipo": "carrossel", "imagens": imgs, "produtos": prods,
              "legenda": legenda + RODAPE + TAGS, "facebook": True})

def reel(dia, hora, nome, slug_fotos, titulo, sub, trilha, legenda, prods):
    saida = f"videos/{dia}/{nome}.mp4"
    reels.append({"fotos": [FOT + f"{s}_{i}.jpg" for s, i in slug_fotos], "titulo": titulo, "sub": sub,
                  "trilha": trilha, "saida": f"{OUT}/{saida}", "capa": f"{OUT}/videos/{dia}/{nome}_capa.jpg"})
    add(dia, {"quando": f"{dia}T{hora}:00-03:00", "tipo": "reel", "video": saida, "capa": f"videos/{dia}/{nome}_capa.jpg",
              "produtos": [{"id": p(s)["id"], "preco": p(s)["preco"], "promo": p(s)["promo"]} for s in prods],
              "legenda": legenda + RODAPE + TAGS, "facebook": True})

TR = "/home/claude/autobrasil-instagram/trilhas/"

# ---------- Segunda 14/12 ----------
story("2026-12-14", "10:30", "blusa-larissa-z9i9", 0, "Blusa Larissa", 1, selo="Novidade")
story("2026-12-14", "15:30", "vestido-poa-0f7t", 1, "Prove em casa", 2, sem_preco=True, selo="Malinha Dematé · Lages",
      linha="Você escolhe, a gente leva, você prova com calma", chamada="Responde MALINHA que a gente te explica")
b, c, k = p("blazer-thhi"), p("calca-alfaiataria-ynmd"), p("camisa-qwfx")
carrossel("2026-12-14", "19:00", "alfaiataria", "Alfaiataria nova", [("blazer-thhi", 0), ("calca-alfaiataria-ynmd", 1), ("camisa-qwfx", 0)],
          "Chegou alfaiataria nova na Dematé.\n\n"
          f"Blazer cor vinho com faixa na cintura: {preco_txt(b)}\n"
          f"Calça de alfaiataria lilás, cintura alta e pernas amplas: {preco_txt(c)}\n"
          f"Camisa off-white com bordado e amarração: {preco_txt(k)}\n\n"
          "Peças que vão do trabalho ao jantar de fim de ano sem esforço. Qual delas você levaria primeiro?")

# ---------- Terça 15/12 ----------
story("2026-12-15", "10:30", "bermuda-couro-p-u-bt6n", 0, "Bermuda\nCouro P.U", 1, selo="Preço especial")
story("2026-12-15", "15:30", "calca-alfaiataria-reta-gj55", 3, "Calça Alfaiataria\nReta", 2)
o = p("camisa-oversized-2sog")
reel("2026-12-15", "19:00", "camisa_oversized", [("camisa-oversized-2sog", i) for i in (0, 1, 3, 2)], "Camisa Oversized",
     preco_txt(o), TR + "trilha3_premium_eletronica.mp3",
     f"Camisa oversized rosé, leve e fluida. Aberta por cima do vestido, fechada com calça de alfaiataria ou com amarração na cintura.\n\n{preco_txt(o)}",
     ["camisa-oversized-2sog"])

# ---------- Quarta 16/12 ----------
story("2026-12-16", "10:30", "vestido-estampado-ecv4", 0, "Vestido Estampado", 1, selo="Preço especial")
story("2026-12-16", "15:30", "vestido-longo-n59q", 0, "Longo ou midi\nna ceia?", 2, sem_preco=True, selo="Festas de fim de ano",
      linha="Conta pra gente qual é a sua", chamada="Responde aqui: LONGO ou MIDI")
vl, vp, vt, vc = p("vestido-longo-n59q"), p("vestido-poa-0f7t"), p("vestido-tule-estampado-3jln"), p("vestido-couro-p-u-4ze7")
carrossel("2026-12-16", "19:00", "festas", "Vestidos para as festas",
          [("vestido-longo-n59q", 0), ("vestido-poa-0f7t", 1), ("vestido-tule-estampado-3jln", 0), ("vestido-couro-p-u-4ze7", 1)],
          "Quatro vestidos para Natal e Ano-Novo, cada um com uma energia.\n\n"
          f"Vestido longo branco com barra de laise: {preco_txt(vl)}\n"
          f"Vestido poá gola alta: {preco_txt(vp)}\n"
          f"Vestido de tule estampado um ombro só: {preco_txt(vt)}\n"
          f"Vestido de couro P.U com faixa: {preco_txt(vc)}\n\n"
          "Arrasta e conta nos comentários: qual é o seu para a ceia?")

# ---------- Quinta 17/12 ----------
story("2026-12-17", "10:30", "blusa-fucsia-e6u2", 1, "Blusa Fúcsia", 1, selo="Preço especial")
story("2026-12-17", "15:30", "casaco-trench-coat-sgbt", 0, "Trench Coat", 2)
co = p("conjunto-off-b9uj")
reel("2026-12-17", "19:00", "conjunto_off", [("conjunto-off-b9uj", i) for i in (0, 2, 1, 5)], "Conjunto Off",
     preco_txt(co), TR + "trilha2_brasil_leve.mp3",
     f"Conjunto off-white de regata com cinto e calça ampla. Fresco para o verão e pronto para o Ano-Novo.\n\n{preco_txt(co)}",
     ["conjunto-off-b9uj"])

# ---------- Sexta 18/12 ----------
story("2026-12-18", "10:30", "regata-crepe-p0vp", 3, "Regata Crepe", 1)
story("2026-12-18", "15:30", "blusa-assimetrica-cetim-hlqx", 0, "Compre pelo site", 2, sem_preco=True, selo=SITE,
      linha="Frete grátis para SC a partir de R$ 199", chamada="Até 3x sem juros no cartão")
pr = [("bermuda-couro-p-u-bt6n", 0), ("blusa-fucsia-e6u2", 0), ("vestido-estampado-ecv4", 0), ("saia-pareo-midi-1m2a", 0)]
carrossel("2026-12-18", "19:00", "precos", "Preço especial", pr,
          "Peças com preço especial, enquanto durarem:\n\n" +
          "\n".join(f"{p(s)['nome']}: {preco_txt(p(s))}" for s, _ in pr) +
          "\n\nSão peças únicas ou com poucos tamanhos. Viu a sua? Chama no direct que a gente separa.")

# ---------- Sábado 19/12 ----------
story("2026-12-19", "11:00", "conjunto-alfaiataria-cinza-1tn8", 0, "Conjunto Alfaiataria\nCinza", 1)
story("2026-12-19", "16:00", "calca-jeans-2hoi", 0, "Calça Jeans", 2)
j1, j2, j3 = p("calca-jeans-rose-0bpy"), p("calca-jeans-acinzentada-nseo"), p("calca-jeans-2hoi")
reel("2026-12-19", "19:00", "jeans", [("calca-jeans-rose-0bpy", 0), ("calca-jeans-acinzentada-nseo", 0), ("calca-jeans-2hoi", 0), ("calca-jeans-rose-0bpy", 2)],
     "Jeans novos", "3 modelagens · R$ 330", TR + "trilha1_pop_animado.mp3",
     "Três jeans, três jeitos de usar.\n\n"
     f"Calça Jeans Rosê: {preco_txt(j1)}\nCalça Jeans Acinzentada: {preco_txt(j2)}\nCalça Jeans: {preco_txt(j3)}\n\nQual é a sua?",
     ["calca-jeans-rose-0bpy", "calca-jeans-acinzentada-nseo", "calca-jeans-2hoi"])

# ---------- Domingo 20/12 ----------
story("2026-12-20", "11:00", "vestido-couro-p-u-4ze7", 0, "Vestido\nCouro P.U", 1)
rv = [("vestido-longo-n59q", 1), ("conjunto-off-b9uj", 2), ("regata-crepe-p0vp", 2), ("blusa-ampla-nn5k", 0), ("camisa-qwfx", 1)]
carrossel("2026-12-20", "18:00", "reveillon", "Branco para o Ano-Novo", rv,
          "Separamos as peças claras da loja para a virada.\n\n" +
          "\n".join(f"{p(s)['nome']}: {preco_txt(p(s))}" for s, _ in rv) +
          "\n\nMonta o seu look e manda pra gente no direct.")

json.dump(artes, open("/home/claude/demate/artes.json", "w"), ensure_ascii=False, indent=1)
json.dump(reels, open("/home/claude/demate/reels.json", "w"), ensure_ascii=False, indent=1)
os.makedirs(f"{OUT}/fila", exist_ok=True)
for dia, itens in fila.items():
    os.makedirs(f"{OUT}/artes/{dia}", exist_ok=True)
    os.makedirs(f"{OUT}/videos/{dia}", exist_ok=True)
    json.dump(itens, open(f"{OUT}/fila/{dia}.json", "w"), ensure_ascii=False, indent=1)
print(len(artes), "artes", len(reels), "reels", sum(len(v) for v in fila.values()), "itens")
