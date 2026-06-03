"""
禁漫 APP API 配置常量
所有密钥来自公开逆向分析，供研究学习使用。
"""
import random

# ---- APP 版本 ----
APP_VERSION = '2.0.21'

# ---- 密钥 ----
APP_TOKEN_SECRET = '18comicAPP'           # 普通接口 Token 签名密钥
APP_TOKEN_SECRET_2 = '18comicAPPContent'  # /chapter_view_template 专用
APP_DATA_SECRET = '185Hcomic3PAPP7R'      # 响应数据 AES 解密密钥

# ---- 移动端 API 域名 (不走 Cloudflare) ----
API_DOMAINS = [
    'www.cdnhjk.net',
    'www.cdngwc.cc',
    'www.cdngwc.net',
    'www.cdngwc.club',
    'www.cdnhjk.cc',
]
random.shuffle(API_DOMAINS)  # 启动随机打乱

# ---- 图片 CDN 域名 ----
IMAGE_DOMAINS = [
    'cdn-msp.jmapiproxy1.cc',
    'cdn-msp.jmapiproxy2.cc',
    'cdn-msp2.jmapiproxy2.cc',
    'cdn-msp3.jmapiproxy2.cc',
    'cdn-msp.jmapinodeudzn.net',
    'cdn-msp3.jmapinodeudzn.net',
]
random.shuffle(IMAGE_DOMAINS)

# ---- API 端点 ----
ENDPOINTS = {
    'setting':   '/setting',
    'login':     '/login',
    'search':    '/search',
    'album':     '/album',
    'chapter':   '/chapter',
    'scramble':  '/chapter_view_template',
    'favorite':  '/favorite',
}

# ---- 请求头 ----
API_HEADERS = {
    'Accept-Encoding': 'gzip, deflate',
    'user-agent': (
        'Mozilla/5.0 (Linux; Android 9; V1938CT Build/PQ3A.190705.11211812; wv) '
        'AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/91.0.4472.114 '
        'Mobile Safari/537.36'
    ),
    'X-Requested-With': 'com.JMComic3.app',
}

IMAGE_HEADERS_TEMPLATE = {
    'Accept': 'image/avif,image/webp,image/*,*/*;q=0.8',
    'X-Requested-With': 'com.JMComic3.app',
}

# ---- 扰乱算法阈值 ----
SCRAMBLE_220980 = 220980
SCRAMBLE_268850 = 268850
SCRAMBLE_421926 = 421926

# ---- 下载配置 ----
DOWNLOAD_THREADS = 6
REQUEST_TIMEOUT = 30
MAX_RETRIES = 3
RETRY_DELAY = 1.0

# ---- 搜索 ----
PAGE_SIZE_SEARCH = 80
