"""Genera un pin vertical 2:3 (1000x1500) a partir de la portada de un artículo.

Arriba va la portada recortada; abajo, un panel con la sección, el titular
(lo que va antes de los dos puntos) y el subtítulo (lo que va después).
Colores y tipografía de DESIGN.md.
"""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

W, H = 1000, 1500
IMG_H = 860
MARGIN = 70

SURFACE = "#faf9f7"
PRIMARY = "#334537"
SECONDARY = "#8b4f35"
MUTED = "#434843"

FONT_PATH = Path(__file__).parent / "fonts" / "LibreCaslonText.ttf"


def _font(size: int, weight: int) -> ImageFont.FreeTypeFont:
    font = ImageFont.truetype(str(FONT_PATH), size)
    font.set_variation_by_axes([weight])
    return font


def _wrap(draw: ImageDraw.ImageDraw, text: str, font, max_width: int) -> list[str]:
    lines: list[str] = []
    current = ""
    for word in text.split():
        candidate = f"{current} {word}".strip()
        if draw.textlength(candidate, font=font) <= max_width:
            current = candidate
        else:
            if current:
                lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def _fit(draw, text, weight, sizes, max_width, max_lines):
    """Devuelve (fuente, líneas) con el mayor tamaño que quepa en max_lines."""
    for size in sizes:
        font = _font(size, weight)
        lines = _wrap(draw, text, font, max_width)
        if len(lines) <= max_lines:
            return font, lines
    font = _font(sizes[-1], weight)
    lines = _wrap(draw, text, font, max_width)[:max_lines]
    lines[-1] = lines[-1].rstrip(".,;:") + "…"
    return font, lines


def split_title(title: str) -> tuple[str, str]:
    head, sep, tail = title.partition(":")
    if sep and tail.strip():
        return head.strip(), tail.strip()
    return title.strip(), ""


def build_pin(cover: Image.Image, title: str, section: str) -> Image.Image:
    canvas = Image.new("RGB", (W, H), SURFACE)
    photo = ImageOps.fit(cover.convert("RGB"), (W, IMG_H), Image.LANCZOS, centering=(0.5, 0.5))
    canvas.paste(photo, (0, 0))

    draw = ImageDraw.Draw(canvas)
    text_w = W - 2 * MARGIN
    foot_y = H - 85

    head, sub = split_title(title)
    if sub:
        sub = sub[0].upper() + sub[1:]
    label_font = _font(26, 700)
    head_font, head_lines = _fit(draw, head, 700, range(72, 43, -4), text_w, 3 if sub else 4)
    head_lh = int(head_font.size * 1.18)
    sub_font, sub_lines = (_fit(draw, sub, 400, range(36, 27, -2), text_w, 2) if sub else (None, []))
    sub_lh = int(sub_font.size * 1.3) if sub_font else 0

    # Altura del bloque (sección + titular + subtítulo) para centrarlo en el panel
    block = 60 + head_lh * len(head_lines) + ((18 + sub_lh * len(sub_lines)) if sub_lines else 0)
    top, bottom = IMG_H + 50, foot_y - 40
    y = top + max(0, (bottom - top - block) // 2)

    # Sección en versalitas, color terracota
    draw.text((MARGIN, y), " ".join(section.upper()), font=label_font, fill=SECONDARY)
    y += 60
    for line in head_lines:
        draw.text((MARGIN, y), line, font=head_font, fill=PRIMARY)
        y += head_lh
    if sub_lines:
        y += 18
        for line in sub_lines:
            draw.text((MARGIN, y), line, font=sub_font, fill=MUTED)
            y += sub_lh

    # Pie: filete y dominio
    draw.line((MARGIN, foot_y, MARGIN + 80, foot_y), fill=SECONDARY, width=4)
    draw.text((MARGIN, foot_y + 18), "tucultivoencasa.com", font=_font(28, 700), fill=PRIMARY)
    return canvas
