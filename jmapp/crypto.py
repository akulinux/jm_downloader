"""
加解密工具
- Token 签名: MD5(ts + secret)
- 响应解密: Base64 → AES-ECB → PKCS7 unpad → UTF-8
"""
import hashlib
import base64
from Crypto.Cipher import AES
from .config import APP_TOKEN_SECRET, APP_TOKEN_SECRET_2, APP_DATA_SECRET, APP_VERSION


def md5hex(s: str) -> str:
    """UTF-8 字符串 MD5 十六进制摘要"""
    return hashlib.md5(s.encode('utf-8')).hexdigest()


def make_token(ts: int, secret: str = None) -> tuple:
    """
    生成 API 请求的 token 和 tokenparam

    Args:
        ts: Unix 时间戳（秒）
        secret: 签名密钥，默认 APP_TOKEN_SECRET

    Returns:
        (token, tokenparam) 元组
    """
    if secret is None:
        secret = APP_TOKEN_SECRET
    token = md5hex(f'{ts}{secret}')
    tokenparam = f'{ts},{APP_VERSION}'
    return token, tokenparam


def make_scramble_token(ts: int) -> tuple:
    """/chapter_view_template 专用 token（使用 APP_TOKEN_SECRET_2）"""
    return make_token(ts, secret=APP_TOKEN_SECRET_2)


def decrypt_response(encrypted_data: str, ts: int) -> str:
    """
    解密 API 返回的 data 字段

    流程: Base64解码 → AES-ECB解密 → PKCS7去填充 → UTF-8解码

    Args:
        encrypted_data: API 响应中的 data 字段（Base64 密文）
        ts: 请求时使用的时间戳

    Returns:
        解密后的 JSON 字符串
    """
    import json
    # 先尝试直接解析（某些接口返回明文JSON）
    try:
        json.loads(encrypted_data)
        return encrypted_data
    except (json.JSONDecodeError, ValueError):
        pass

    key = md5hex(f'{ts}{APP_DATA_SECRET}').encode('utf-8')
    cipher = AES.new(key, AES.MODE_ECB)
    raw = base64.b64decode(encrypted_data)
    decrypted = cipher.decrypt(raw)
    # PKCS7 去填充: 最后一个字节的值 = 填充长度
    pad_len = decrypted[-1]
    if pad_len > 16:  # AES 块大小 16，填充不可能超过
        # 尝试无填充
        return decrypted.decode('utf-8', errors='replace')
    return decrypted[:-pad_len].decode('utf-8')
