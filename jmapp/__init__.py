"""
jmapp - 禁漫天堂 APP API 下载器
纯 Python requests 实现，无需浏览器、无需过 Cloudflare

用法:
    from jmapp import JmClient, JmDownloader
    client = JmClient()
    dl = JmDownloader(client)
    dl.download_chapter('1443509', output_dir='./output')
"""
from .client import JmClient
from .downloader import JmDownloader
from .config import API_DOMAINS

__version__ = '1.0.0'
__all__ = ['JmClient', 'JmDownloader', 'API_DOMAINS']
