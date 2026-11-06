"""Generate sharp squared .ico file for Anti Monitor."""

from PIL import Image, ImageDraw, ImageFont


def create_icon(output_path: str = 'icon.ico'):
    """Create a high-resolution multi-size squared .ico."""
    base_size = 256
    img = Image.new('RGBA', (base_size, base_size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Sharp rectangle (corner_radius=0)
    pad = 8
    draw.rectangle(
        [pad, pad, base_size - pad, base_size - pad],
        fill=(30, 30, 30, 255),
        outline=(110, 110, 110, 255),
        width=8,
    )

    center = base_size // 2

    # Clean letter 'A'
    try:
        font = ImageFont.truetype('segoeui.ttf', 120)
    except Exception:
        try:
            font = ImageFont.truetype('arial.ttf', 120)
        except Exception:
            font = ImageFont.load_default()

    bbox = draw.textbbox((0, 0), 'A', font=font)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]
    x = center - tw // 2 - bbox[0]
    y = center - th // 2 - bbox[1] - 8
    draw.text((x, y), 'A', fill=(220, 220, 220, 255), font=font)

    # Sharp green accent square in bottom-right
    draw.rectangle(
        [base_size - 44, base_size - 44, base_size - 18, base_size - 18],
        fill=(76, 175, 80, 255),
        outline=(200, 200, 200, 255),
        width=2,
    )

    sizes = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
    img.save(output_path, format='ICO', sizes=sizes)
    print(f'Generated squared multi-size icon: {output_path}')


if __name__ == '__main__':
    create_icon('icon.ico')
