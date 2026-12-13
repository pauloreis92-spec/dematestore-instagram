"""Reels 1080x1920 da Dematé: fotos reais com movimento lento, peça visível desde o 1º quadro,
nome e preço na abertura, tela final clara com site e contato, trilha com fade."""
import json, subprocess, sys
import cv2, numpy as np
from PIL import Image, ImageDraw
sys.path.insert(0, "/home/claude/demate")
from gerar_artes import fundo_cheio, serif, inter, espacado, CREME, TINTA, CINZA

W, H, FPS = 1080, 1920, 30
SEG, XF, FIM = 3.4, 0.6, 2.6


def overlay(titulo, sub):
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    g = np.zeros((H, W), np.uint8)
    for y in range(H):
        t = max(0, (y - H * 0.62) / (H * 0.38))
        g[y, :] = int(200 * t ** 1.4)
    lay.putalpha(Image.fromarray(g))
    lay = Image.composite(Image.new("RGBA", (W, H), (12, 10, 9, 255)), Image.new("RGBA", (W, H), (0, 0, 0, 0)), Image.fromarray(g))
    d = ImageDraw.Draw(lay)
    linhas = titulo.split("\n")
    y = H - 150 - 96 * len(linhas) - 60
    for l in linhas:
        d.text((W / 2, y), l, font=serif(100, "Light"), fill=(255, 255, 255, 255), anchor="ma")
        y += 96
    d.text((W / 2, y + 10), sub, font=inter(40, "Light"), fill=(255, 255, 255, 255), anchor="ma")
    d.line((W / 2 - 40, y + 86, W / 2 + 40, y + 86), fill=(255, 255, 255, 255), width=1)
    espacado(d, (W / 2, y + 104), "DEMATÉ STORE", serif(30, "Regular"), (255, 255, 255, 255), gap=9)
    return np.array(lay)


def tela_final():
    img = Image.new("RGB", (W, H), CREME)
    d = ImageDraw.Draw(img)
    espacado(d, (W / 2, 690), "DEMATÉ", serif(140, "Light"), TINTA, gap=22)
    espacado(d, (W / 2, 870), "STORE", inter(30, "Light"), TINTA, gap=16)
    d.line((W / 2 - 60, 960, W / 2 + 60, 960), fill=TINTA, width=1)
    d.text((W / 2, 1010), "usedemate.com.br", font=inter(46, "Light"), fill=TINTA, anchor="ma")
    d.text((W / 2, 1090), "Direct ou WhatsApp (49) 99941-2908", font=inter(34, "ExtraLight"), fill=TINTA, anchor="ma")
    d.text((W / 2, 1150), "Entrega grátis em Lages", font=inter(34, "ExtraLight"), fill=CINZA, anchor="ma")
    return cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR)


def gerar(spec):
    bases = []
    for f in spec["fotos"]:
        b = fundo_cheio(f, W, H)
        bases.append(cv2.cvtColor(np.array(b), cv2.COLOR_RGB2BGR))
    ov = overlay(spec["titulo"], spec["sub"])
    ov_rgb = cv2.cvtColor(ov[:, :, :3], cv2.COLOR_RGB2BGR).astype(np.float32)
    ov_a = (ov[:, :, 3:4].astype(np.float32) / 255.0)
    fim = tela_final()
    n = len(bases)
    dur = n * SEG - (n - 1) * XF + FIM
    tot = int(dur * FPS)

    def quadro_foto(i, t_local):
        z = 1.0 + 0.06 * (t_local / SEG)
        M = cv2.getRotationMatrix2D((W / 2, H * 0.45), 0, z)
        return cv2.warpAffine(bases[i], M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)

    ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                           "-i", spec["trilha"], "-filter_complex", f"[1:a]atrim=0:{dur:.2f},afade=t=in:d=0.4,afade=t=out:st={dur-1.6:.2f}:d=1.6,volume=0.9[a]",
                           "-map", "0:v", "-map", "[a]", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
                           "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", "-t", f"{dur:.2f}", spec["saida"]], stdin=subprocess.PIPE)
    capa = None
    fim_ini = n * SEG - (n - 1) * XF
    for k in range(tot):
        t = k / FPS
        if t >= fim_ini:
            a = min(1, (t - fim_ini) / 0.5)
            ult = quadro_foto(n - 1, SEG)
            fr = cv2.addWeighted(ult, 1 - a, fim, a, 0)
        else:
            passo = SEG - XF
            i = min(int(t // passo), n - 1)
            tl = t - i * passo
            fr = quadro_foto(i, tl)
            if i + 1 < n and tl > passo:
                a = (tl - passo) / XF
                fr = cv2.addWeighted(fr, 1 - a, quadro_foto(i + 1, tl - passo), a, 0)
            # nome e preço visíveis desde o 1º quadro, somem suavemente no fim da 1ª foto
            va = 1.0 if t < passo - 0.3 else max(0.0, 1 - (t - (passo - 0.3)) / 0.5)
            if va > 0:
                a3 = ov_a * va
                fr = (fr.astype(np.float32) * (1 - a3) + ov_rgb * a3).astype(np.uint8)
        if k == 0:
            capa = fr.copy()
        ff.stdin.write(fr.tobytes())
    ff.stdin.close(); ff.wait()
    cv2.imwrite(spec["capa"], capa, [cv2.IMWRITE_JPEG_QUALITY, 92])
    print("ok", spec["saida"], f"{dur:.1f}s")


if __name__ == "__main__":
    for s in json.load(open(sys.argv[1])):
        gerar(s)
