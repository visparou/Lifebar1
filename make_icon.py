# -*- coding: utf-8 -*-
"""Генератор app.ico — иконка capsule (Top Island) для сборки .exe."""
from PIL import Image, ImageDraw

def make(size):
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    s = size / 64.0
    # capsule
    x0, y0, x1, y1 = 6 * s, 22 * s, 58 * s, 42 * s
    r = (y1 - y0) / 2
    d.rounded_rectangle([x0, y0, x1, y1], radius=r,
                        fill=(18, 18, 18, 255),
                        outline=(90, 90, 100, 255), width=max(1, int(1.5 * s)))
    # «линзы»
    cy = (y0 + y1) / 2
    d.ellipse([24 * s, 27 * s, 34 * s, 37 * s], fill=(76, 194, 255, 255))
    d.ellipse([36 * s, 27 * s, 46 * s, 37 * s], fill=(108, 238, 139, 255))
    return img

if __name__ == "__main__":
    base = make(256)
    base.save("app.ico", format="ICO",
              sizes=[(16, 16), (24, 24), (32, 32), (48, 48),
                     (64, 64), (128, 128), (256, 256)])
    print("app.ico created")
