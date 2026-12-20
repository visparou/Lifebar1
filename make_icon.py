# -*- coding: utf-8 -*-
"""Генерация app.ico (капсула) средствами PyQt6 — без PIL."""
import sys, struct
from PyQt6.QtWidgets import QApplication
from PyQt6.QtGui import QPixmap, QPainter, QColor, QPen, QPainterPath
from PyQt6.QtCore import Qt, QRectF


def render(s):
    pm = QPixmap(s, s)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    m = max(1.0, s * 0.09)
    capsule = QRectF(m, s * 0.32, s - 2 * m, s * 0.36)
    r = capsule.height() / 2
    path = QPainterPath()
    path.addRoundedRect(capsule, r, r)
    p.fillPath(path, QColor("#141414"))
    p.setPen(QPen(QColor("#6a6a78"), max(1.0, s * 0.03)))
    p.drawPath(path)
    p.setPen(Qt.PenStyle.NoPen)
    d = s * 0.15
    p.setBrush(QColor("#4CC2FF"))
    p.drawEllipse(QRectF(s * 0.40 - d / 2, s * 0.5 - d / 2, d, d))
    p.setBrush(QColor("#6CEE8B"))
    p.drawEllipse(QRectF(s * 0.60 - d / 2, s * 0.5 - d / 2, d, d))
    p.end()
    return pm


def write_ico(path, sizes=(16, 24, 32, 48, 64, 128, 256)):
    """Собираем корректный ICO из нескольких PNG (QPixmap.save('ICO') пишет
    только одно изображение — Windows показывает его размытым)."""
    imgs = []
    for s in sizes:
        pm = render(s)
        pm.save("_tmp.png")
        with open("_tmp.png", "rb") as f:
            imgs.append((s, f.read()))
    hdr = struct.pack("<HHH", 0, 1, len(imgs))
    entries, data = b"", b""
    offset = 6 + 16 * len(imgs)
    for s, blob in imgs:
        ss = 0 if s >= 256 else s
        entries += struct.pack("<BBBBHHII", ss, ss, 0, 0, 1, 32,
                               len(blob), offset)
        offset += len(blob)
        data += blob
    with open(path, "wb") as f:
        f.write(hdr + entries + data)
    print("ICO written:", path)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    write_ico("app.ico")
