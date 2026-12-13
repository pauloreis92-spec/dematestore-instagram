"""Reel com vídeos reais da Joseane: cada clipe tratado (luz, nitidez), fundo da própria cena desfocado nas laterais,
título de abertura, numeração e nome/preço finos, transições suaves, tela final com o site e trilha."""
import json, os, subprocess, sys, tempfile
from PIL import Image, ImageDraw
sys.path.insert(0, "/home/claude/demate")
from gerar_artes import serif, inter, espacado, brl, CREME, TINTA, CINZA

W, H = 1080, 1920
XF = 0.45


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(r.stderr[-800:])


def overlay_png(path, num, total, nome, preco, promo, tam, titulo=None, rotulo=True):
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    # degradê suave embaixo para leitura
    g = Image.new("L", (1, H))
    for y in range(H):
        t = max(0, (y - H * 0.70) / (H * 0.30))
        tt = max(0, (H * 0.10 - y) / (H * 0.10))
        g.putpixel((0, y), int(max(165 * t ** 1.5, 120 * tt ** 1.2)))
    sombra = Image.new("RGBA", (W, H), (10, 8, 7, 255))
    img = Image.composite(sombra, img, g.resize((W, H)))
    d = ImageDraw.Draw(img)
    branco = (255, 255, 255, 255)
    if rotulo:
        espacado(d, (W / 2, 70), f"LOOK {num} / {total}", inter(24, "Regular"), branco, gap=6)
    y = H - 300
    d.text((W / 2, y), nome, font=serif(86, "Light"), fill=branco, anchor="ma")
    y += 104
    if promo:
        a, b = "de " + brl(preco), "por " + brl(promo)
        f1, f2 = inter(32, "ExtraLight"), inter(40, "Light")
        la, lb = d.textlength(a, font=f1), d.textlength(b, font=f2)
        x0 = W / 2 - (la + 20 + lb) / 2
        d.text((x0, y + 7), a, font=f1, fill=(230, 230, 230, 255))
        d.line((x0 + d.textlength("de ", font=f1), y + 27, x0 + la, y + 27), fill=(230, 230, 230, 255), width=2)
        d.text((x0 + la + 20, y), b, font=f2, fill=branco)
    else:
        linha = brl(preco) + (("   ·   " + " ".join(tam)) if tam else "")
        d.text((W / 2, y), linha, font=inter(40, "Light"), fill=branco, anchor="ma")
    if promo and tam:
        d.text((W / 2, y + 56), "Tamanho " + " ".join(tam), font=inter(30, "ExtraLight"), fill=(240, 240, 240, 255), anchor="ma")
    img.save(path)


def titulo_png(path, l1, l2):
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    g = Image.new("L", (1, H))
    for y in range(H):
        t = max(0, (H * 0.16 - y) / (H * 0.16))
        g.putpixel((0, y), int(175 * t ** 1.2))
    img = Image.composite(Image.new("RGBA", (W, H), (10, 8, 7, 255)), img, g.resize((W, H)))
    d = ImageDraw.Draw(img)
    d.text((W / 2, 46), l1, font=serif(74, "Light"), fill=(255, 255, 255, 255), anchor="ma")
    d.text((W / 2, 128), l2, font=serif(74, "Light", italic=True), fill=(255, 255, 255, 255), anchor="ma")
    img.save(path)


def final_png(path):
    img = Image.new("RGB", (W, H), CREME)
    d = ImageDraw.Draw(img)
    espacado(d, (W / 2, 640), "DEMATÉ", serif(150, "Light"), TINTA, gap=22)
    espacado(d, (W / 2, 830), "STORE", inter(30, "Light"), TINTA, gap=16)
    d.line((W / 2 - 60, 920, W / 2 + 60, 920), fill=TINTA, width=1)
    d.text((W / 2, 975), "usedemate.com.br", font=inter(48, "Light"), fill=TINTA, anchor="ma")
    d.text((W / 2, 1060), "Responde no direct que a gente separa pra você", font=inter(32, "ExtraLight"), fill=TINTA, anchor="ma")
    d.text((W / 2, 1115), "Entrega grátis em Lages · malinha para provar em casa", font=inter(30, "ExtraLight"), fill=CINZA, anchor="ma")
    img.save(path)


def clipe(src, ini, dur, ov, saida, tit=None):
    """Fundo: a própria cena ampliada e desfocada. Frente: vídeo inteiro com pequeno corte vertical (6%), luz e nitidez."""
    f = (f"[0:v]trim={ini}:{ini+dur},setpts=PTS-STARTPTS,fps=30,eq=brightness=0.035:contrast=1.04:saturation=1.06,split[a][b];"
         f"[a]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},boxblur=30:2,eq=brightness=-0.02[bg];"
         f"[b]scale=-2:2050:flags=lanczos,crop=iw:{H},unsharp=5:5:0.7[fg];"
         f"[bg][fg]overlay=(W-w)/2:0[v0];[v0][1:v]overlay=0:0[v1]")
    inputs = ["-i", src, "-loop", "1", "-i", ov]
    if tit:
        inputs += ["-loop", "1", "-i", tit]
        f += f";[2:v]format=rgba,fade=t=out:st={dur-1.0}:d=0.6:alpha=1[t];[v1][t]overlay=0:0[v2]"
        last = "[v2]"
    else:
        last = "[v1]"
    run(["ffmpeg", "-y", "-loglevel", "error", *inputs, "-filter_complex", f, "-map", last, "-t", str(dur),
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", "-an", saida])


def montar(spec):
    tmp = tempfile.mkdtemp()
    n = len(spec["clipes"])
    partes = []
    for i, c in enumerate(spec["clipes"]):
        ov = f"{tmp}/ov{i}.png"
        overlay_png(ov, i + 1, n, c["nome"], c["preco"], c.get("promo"), c.get("tam"), rotulo=not (i == 0 and spec.get("titulo")))
        tit = None
        if i == 0 and spec.get("titulo"):
            tit = f"{tmp}/tit.png"; titulo_png(tit, *spec["titulo"])
        out = f"{tmp}/c{i}.mp4"
        clipe(c["src"], c["ini"], c["dur"], ov, out, tit)
        partes.append((out, c["dur"]))
    fim = f"{tmp}/fim.png"; final_png(fim)
    run(["ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-i", fim, "-t", "3", "-r", "30", "-c:v", "libx264", "-preset", "veryfast",
         "-pix_fmt", "yuv420p", f"{tmp}/fim.mp4"])
    partes.append((f"{tmp}/fim.mp4", 3))
    # transições suaves em cadeia
    ins, fc, off, prev = [], "", 0.0, "[0:v]"
    for i, (p, d) in enumerate(partes):
        ins += ["-i", p]
    acc = partes[0][1]
    for i in range(1, len(partes)):
        off = acc - XF
        lab = f"[x{i}]"
        fc += f"{prev}[{i}:v]xfade=transition=fade:duration={XF}:offset={off:.2f}{lab};"
        prev = lab
        acc = off + partes[i][1]
    dur = acc
    na = len(partes)
    fc += f"[{na}:a]atrim=0:{dur:.2f},afade=t=in:d=0.3,afade=t=out:st={dur-1.8:.2f}:d=1.8,volume=0.9[a]"
    run(["ffmpeg", "-y", "-loglevel", "error", *ins, "-i", spec["trilha"], "-filter_complex", fc, "-map", prev, "-map", "[a]",
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k",
         "-movflags", "+faststart", "-t", f"{dur:.2f}", spec["saida"]])
    run(["ffmpeg", "-y", "-loglevel", "error", "-ss", "0.3", "-i", spec["saida"], "-frames:v", "1", "-q:v", "2", spec["capa"]])
    print("ok", spec["saida"], f"{dur:.1f}s")


if __name__ == "__main__":
    for s in json.load(open(sys.argv[1])):
        montar(s)
