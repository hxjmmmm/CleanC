"""生成 CleanC 图标 app.ico — 纯 Python 标准库，无需 PIL"""

import struct
import math
import os

SIZE = 32  # 32x32 像素


def create_ico():
    """生成一个 32x32 的蓝底白字 C 图标"""

    # ── 构建 32x32 RGBA 像素数据 ──
    pixels = []
    center = SIZE / 2 - 0.5
    radius = 14
    radius_inner = 10

    for y in range(SIZE):
        for x in range(SIZE):
            dx = x - center
            dy = y - center
            dist = math.sqrt(dx * dx + dy * dy)

            if dist <= radius_inner:
                # 内部实心蓝色
                r, g, b, a = 74, 108, 247, 255  # #4a6cf7
            elif dist <= radius:
                # 圆环边缘，抗锯齿
                alpha = int(255 * (radius - dist) / (radius - radius_inner))
                r, g, b, a = 74, 108, 247, max(0, min(255, alpha))
            else:
                r, g, b, a = 0, 0, 0, 0

            # 画 C 字母（白色）
            if 8 <= x <= 24 and 10 <= y <= 22:
                # 上下横线
                if (10 <= y <= 12 or 20 <= y <= 22) and 10 <= x <= 24:
                    r, g, b, a = 255, 255, 255, 255
                # 左边竖线
                if 12 <= y <= 20 and 8 <= x <= 10:
                    r, g, b, a = 255, 255, 255, 255

            pixels.append((b, g, r, a))  # BMP 用 BGRA 顺序

    # ── 构建 BMP 数据（40 字节 DIB header + 像素） ──
    # BITMAPINFOHEADER
    bmp_header = struct.pack(
        "<IiiHHIIiiII",
        40,           # biSize
        SIZE,         # biWidth
        SIZE * 2,     # biHeight（ICO 中 = 2×height，含 AND mask）
        1,            # biPlanes
        32,           # biBitCount
        0,            # biCompression
        SIZE * SIZE * 4,  # biSizeImage
        0, 0, 0, 0    # 其余
    )

    pixel_data = b""
    for rgba in pixels:
        pixel_data += struct.pack("BBBB", *rgba)

    # AND mask（全 0 = 所有像素不透明）
    and_mask = b"\x00" * (SIZE * SIZE // 8)

    bmp_data = bmp_header + pixel_data + and_mask

    # ── 构建 ICO 文件 ──
    # ICO header
    ico_header = struct.pack("<HHH", 0, 1, 1)  # reserved, type=ICO, count=1

    # ICO directory entry
    bmp_total_size = len(bmp_data)
    entry = struct.pack(
        "<BBBBHHII",
        SIZE, SIZE,   # width, height (0 = 256)
        0,            # palette
        0,            # reserved
        1,            # color planes
        32,           # bits per pixel
        bmp_total_size,  # size of BMP data
        22,           # offset (6 + 16 = 22)
    )
    # 修正：如果 SIZE == 256，width/height 设为 0
    # 32x32 不需要修正

    ico_data = ico_header + entry + bmp_data

    # 写入文件
    output_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "app.ico")
    with open(output_path, "wb") as f:
        f.write(ico_data)

    print(f"Icon generated: {output_path}")
    return output_path


if __name__ == "__main__":
    create_ico()