"""アイコンPNGを生成するスクリプト（Pillow不要）"""
import struct, zlib, pathlib

def png(size, r, g, b):
    def chunk(name, data):
        c = zlib.crc32(name + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + name + data + struct.pack(">I", c)
    raw = b"".join(b"\x00" + bytes([r, g, b] * size) for _ in range(size))
    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw))
            + chunk(b"IEND", b""))

out = pathlib.Path(__file__).parent
for size in (192, 512):
    (out / f"icon-{size}.png").write_bytes(png(size, 26, 26, 46))
print("アイコン生成完了: icon-192.png, icon-512.png")
