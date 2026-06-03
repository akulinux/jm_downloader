"""
图片反扰乱模块

原理：服务端将原图水平切分为 N 块，反转顺序拼接。
还原：切成 N 块，反转顺序重新拼接。

分段数 N 由 MD5(aid + 文件名) 计算:
- aid < 220980: 无扰乱
- 220980 <= aid < 268850: N=10
- 268850 <= aid <= 421925: N = (ord(md5[-1]) % 10) * 2 + 2
- aid >= 421926: N = (ord(md5[-1]) % 8) * 2 + 2
"""
import hashlib
import io
from PIL import Image


def _basename(filename: str) -> str:
    """提取文件名（去扩展名），如 '00001.webp' → '00001'"""
    name = filename.rsplit('.', 1)[0] if '.' in filename else filename
    name = name.replace('\\', '/').rsplit('/', 1)[-1]
    return name


def get_segment_count(aid, filename: str) -> int:
    """计算图片被切分条带数 N。返回 0 表示无需处理。"""
    aid = int(aid)

    if aid < 220980:
        return 0
    if aid < 268850:
        return 10

    name = _basename(filename)
    md5_hash = hashlib.md5(f'{aid}{name}'.encode()).hexdigest()
    char_code = ord(md5_hash[-1])

    if aid <= 421925:  # 268850 ~ 421925
        n = char_code % 10
    else:  # >= 421926
        n = char_code % 8

    return n * 2 + 2


def descramble_image(image_data: bytes, aid, filename: str) -> bytes:
    """
    对乱序图片进行反扰乱

    Args:
        image_data: 原始乱序图片字节
        aid: album_id
        filename: 文件名（如 '00001.webp'）

    Returns:
        反扰乱后的图片字节（WebP）
    """
    num = get_segment_count(aid, filename)
    if num <= 1:
        return image_data

    img = Image.open(io.BytesIO(image_data))
    width, height = img.size

    if height < num:
        return image_data  # 太小无法分段

    # 切分 N 个水平条带
    strip_h = height // num
    rem = height % num
    strips = []
    y = 0
    for i in range(num):
        h = strip_h + (rem if i == num - 1 else 0)
        strips.append(img.crop((0, y, width, y + h)))
        y += h

    # 反转并拼接
    strips.reverse()
    dest = Image.new(img.mode, (width, height), (255, 255, 255))
    y = 0
    for strip in strips:
        dest.paste(strip, (0, y))
        y += strip.height

    output = io.BytesIO()
    dest.save(output, format='WEBP', quality=95)
    return output.getvalue()
