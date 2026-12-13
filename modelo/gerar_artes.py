"""Gera stories (1080x1920) e slides de carrossel (1080x1350) da Dematé Store.
Visual: claro, editorial, foto protagonista inteira (nada cortado), textos finos."""
import json, sys
from PIL import Image, ImageDraw, ImageFilter, ImageFont

F = "/home/claude/fonts/"
SERIF = F + "Cormorant.ttf"
SERIF_I = F + "CormorantItalic.ttf"
INTER = "/usr/share/fonts/opentype/inter/"
CREME = (246, 242, 237)
TINTA = (26, 24, 22)
CINZA = (110, 104, 98)


def serif(sz, w="Light", italic=False):
    f = ImageFont.truetype(SERIF_I if italic else SERIF, sz)
    f.set_variation_by_name(w + (" Italic" if italic and w != "Regular" else ("Italic" if italic else "")) if italic else w)
    return f


def inter(sz, w="Light"):
    return ImageFont.truetype(INTER + f"Inter-{w}.otf", sz)


def brl(v):
    return "R$ " + (f"{v:,.0f}" if v == int(v) else f"{v:,.2f}").replace(",", "X").replace(".", ",").replace("X", ".")


def espacado(d, xy, txt, font, fill, gap=6, anchor_center=True):
    larg = sum(d.textlength(c, font=font) for c in txt) + gap * (len(txt) - 1)
    x, y = xy
    if anchor_center:
        x -= larg / 2
    for c in txt:
        d.text((x, y), c, font=font, fill=fill)
        x += d.textlength(c, font=font) + gap


def fundo_cheio(foto, W, H):
    """Foto ocupa a tela toda. Se a proporção for muito diferente, mostra a foto inteira sobre ela mesma desfocada."""
    im = Image.open(foto).convert("RGB")
    r_im, r_tela = im.width / im.height, W / H
    if abs(r_im - r_tela) / r_tela < 0.06:  # quase igual: preenche com corte mínimo
        esc = max(W / im.width, H / im.height)
        im2 = im.resize((round(im.width * esc), round(im.height * esc)), Image.LANCZOS)
        x, y = (im2.width - W) // 2, (im2.height - H) // 2
        return im2.crop((x, y, x + W, y + H))
    esc = max(W / im.width, H / im.height)
    bg = im.resize((round(im.width * esc), round(im.height * esc))).crop((0, 0, W, H)).filter(ImageFilter.GaussianBlur(40))
    bg = Image.blend(bg, Image.new("RGB", (W, H), CREME), 0.25)
    esc = min(W / im.width, H / im.height)
    fg = im.resize((round(im.width * esc), round(im.height * esc)), Image.LANCZOS)
    bg.paste(fg, ((W - fg.width) // 2, (H - fg.height) // 2))
    return bg


def degrade(img, de=0.55, alpha=170, topo=False):
    W, H = img.size
    g = Image.new("L", (1, H))
    for y in range(H):
        if topo:
            t = max(0, (H * 0.16 - y) / (H * 0.16))
        else:
            t = max(0, (y - H * de) / (H * (1 - de)))
        g.putpixel((0, y), int(alpha * (t ** 1.4)))
    g = g.resize((W, H))
    preto = Image.new("RGB", (W, H), (12, 10, 9))
    return Image.composite(preto, img, g)


def story(spec, saida):
    """Texto compacto no rodapé (máx. ~20% da tela) para não tapar a peça; marca discreta no fim."""
    W, H = 1080, 1920
    img = fundo_cheio(spec["foto"], W, H)
    titulos = spec["titulo"].split("\n")
    altura = 60 + 52 + (46 if spec.get("chamada") else 0) + (44 if spec.get("linha") else 0) \
        + (60 if (spec.get("preco") or spec.get("promo")) else 0) + 86 * len(titulos) + (48 if spec.get("selo") else 0)
    img = degrade(img, max(0.45, (H - altura - 260) / H), 200)
    d = ImageDraw.Draw(img)
    y = H - altura - 40
    if spec.get("selo"):
        espacado(d, (W / 2, y), spec["selo"].upper(), inter(24, "Regular"), (255, 255, 255), gap=6)
        y += 48
    for linha in titulos:
        d.text((W / 2, y), linha, font=serif(88, "Light"), fill=(255, 255, 255), anchor="ma")
        y += 86
    y += 6
    if spec.get("promo"):
        f1, f2 = inter(34, "ExtraLight"), inter(44, "Light")
        a, b = "de " + brl(spec["preco"]), "por " + brl(spec["promo"])
        la, lb = d.textlength(a, font=f1), d.textlength(b, font=f2)
        x0 = W / 2 - (la + 24 + lb) / 2
        d.text((x0, y + 8), a, font=f1, fill=(225, 225, 225))
        d.line((x0 + d.textlength("de ", font=f1), y + 29, x0 + la, y + 29), fill=(225, 225, 225), width=2)
        d.text((x0 + la + 24, y), b, font=f2, fill=(255, 255, 255))
        y += 60
    elif spec.get("preco"):
        d.text((W / 2, y), brl(spec["preco"]), font=inter(44, "Light"), fill=(255, 255, 255), anchor="ma")
        y += 60
    if spec.get("linha"):
        d.text((W / 2, y), spec["linha"], font=inter(30, "ExtraLight"), fill=(240, 240, 240), anchor="ma")
        y += 44
    if spec.get("chamada"):
        d.text((W / 2, y + 6), spec["chamada"], font=inter(30, "Light"), fill=(255, 255, 255), anchor="ma")
        y += 46
    d.line((W / 2 - 40, y + 18, W / 2 + 40, y + 18), fill=(255, 255, 255), width=1)
    espacado(d, (W / 2, y + 36), "DEMATÉ STORE", serif(30, "Regular"), (255, 255, 255), gap=9)
    img.save(saida, quality=93)


def slide(spec, saida):
    """Carrossel 1080x1350: fundo creme, foto inteira, nome e preço embaixo."""
    W, H = 1080, 1350
    img = Image.new("RGB", (W, H), CREME)
    d = ImageDraw.Draw(img)
    topo = 118 if spec.get("titulo_capa") else 70
    area_h = H - topo - 190
    im = Image.open(spec["foto"]).convert("RGB")
    esc = min((W - 160) / im.width, area_h / im.height)
    im = im.resize((round(im.width * esc), round(im.height * esc)), Image.LANCZOS)
    x = (W - im.width) // 2
    img.paste(im, (x, topo + (area_h - im.height) // 2))
    if spec.get("titulo_capa"):
        espacado(d, (W / 2, 40), spec["titulo_capa"].upper(), inter(24, "Regular"), TINTA, gap=8)
    yb = H - 158
    d.text((W / 2, yb), spec["nome"], font=serif(58, "Regular"), fill=TINTA, anchor="ma")
    info = []
    if spec.get("promo"):
        info.append(("de " + brl(spec["preco"]), True))
        info.append(("  por " + brl(spec["promo"]), False))
    elif spec.get("preco"):
        info.append((brl(spec["preco"]), False))
    if spec.get("tam"):
        info.append(("   ·   " + " ".join(spec["tam"]), False))
    f = inter(30, "Light")
    larg = sum(d.textlength(t, font=f) for t, _ in info)
    xx = W / 2 - larg / 2
    for t, riscado in info:
        d.text((xx, yb + 78), t, font=f, fill=CINZA if riscado else TINTA)
        if riscado:
            lt = d.textlength(t, font=f)
            d.line((xx + d.textlength("de ", font=f), yb + 97, xx + lt, yb + 97), fill=CINZA, width=2)
        xx += d.textlength(t, font=f)
    espacado(d, (W - 92, H - 44), "DEMATÉ", serif(22, "Regular"), CINZA, gap=6)
    img.save(saida, quality=93)


if __name__ == "__main__":
    specs = json.load(open(sys.argv[1]))
    for s in specs:
        (story if s["tipo"] == "story" else slide)(s, s["saida"])
        print("ok", s["saida"])
