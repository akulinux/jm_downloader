"""
禁漫 APP API 客户端

Token 签名 → 请求 → AES 解密 → 返回结构化数据
纯 requests 实现，无需浏览器。
"""
import json
import time
import requests
from urllib.parse import urljoin

from .config import (
    API_DOMAINS, IMAGE_DOMAINS, ENDPOINTS, API_HEADERS,
    REQUEST_TIMEOUT, MAX_RETRIES, RETRY_DELAY, PAGE_SIZE_SEARCH,
    SCRAMBLE_220980, SCRAMBLE_268850, SCRAMBLE_421926,
)
from .crypto import make_token, make_scramble_token, decrypt_response

# ---- 日志 ----
def log(level, msg):
    print(f'[{time.strftime("%H:%M:%S")}] [{level}] {msg}')


class JmClient:
    """禁漫 APP API 客户端"""

    def __init__(self, proxy: str = None, api_domain: str = None):
        """
        Args:
            proxy: 代理地址，如 'http://127.0.0.1:7890' 或 'socks5://127.0.0.1:7890'
            api_domain: 指定 API 域名，留空自动选择
        """
        self.proxy = proxy
        self.api_domain = api_domain or API_DOMAINS[0]
        self.api_base = f'https://{self.api_domain}'
        self.session = requests.Session()

        if proxy:
            self.session.proxies = {'http': proxy, 'https': proxy}

        self.session.headers.update(API_HEADERS)
        self.session.headers['Referer'] = self.api_base

        # 获取初始 cookies（/setting 端点返回）
        self._init_cookies()

        # 缓存
        self._scramble_cache = {}  # photo_id → scramble_id

    # ---- 初始化 ----

    def _init_cookies(self):
        """从 /setting 端点获取 APP 所需 cookies"""
        for attempt in range(3):
            try:
                resp = self.session.get(
                    f'{self.api_base}{ENDPOINTS["setting"]}',
                    timeout=15
                )
                if resp.status_code == 200:
                    cookie_count = len(self.session.cookies)
                    if cookie_count > 0:
                        log('INFO', f'获取初始 cookies 成功 ({cookie_count} 个)')
                        return
                    log('WARNING', '/setting 未返回 cookies，可能影响后续请求')
                    return
                log('WARNING', f'/setting HTTP {resp.status_code} (尝试 {attempt+1})')
            except Exception as e:
                if attempt < 2:
                    self._switch_domain()
                    time.sleep(1)
                else:
                    log('WARNING', f'获取初始 cookies 失败: {e}，继续尝试')

    # ---- 核心请求 ----

    def _raw_get(self, path: str, params: dict = None, headers: dict = None,
                 timeout: int = None, **kwargs):
        """发送原始 GET 请求"""
        url = urljoin(self.api_base, path)
        merged_headers = {**self.session.headers}
        if headers:
            merged_headers.update(headers)
        return self.session.get(
            url, params=params, headers=merged_headers,
            timeout=timeout or REQUEST_TIMEOUT, **kwargs
        )

    def _api_call(self, path: str, params: dict = None,
                  use_scramble_token: bool = False) -> dict:
        """
        调用 API 并解密响应。

        Args:
            path: API 路径，如 '/album'
            params: 查询参数
            use_scramble_token: 是否使用 scramble 专用 token

        Returns:
            解密后的 JSON dict
        """
        ts = int(time.time())

        if use_scramble_token:
            token, tokenparam = make_scramble_token(ts)
        else:
            token, tokenparam = make_token(ts)

        headers = {
            'token': token,
            'tokenparam': tokenparam,
        }

        last_error = None
        for attempt in range(MAX_RETRIES):
            try:
                resp = self._raw_get(path, params=params, headers=headers)

                if resp.status_code == 403:
                    log('WARNING', f'403 [{path}] (尝试 {attempt+1}/{MAX_RETRIES})，刷新 cookies...')
                    self._init_cookies()
                    time.sleep(RETRY_DELAY * (attempt + 1))
                    continue

                if resp.status_code != 200:
                    log('WARNING',
                        f'HTTP {resp.status_code} [{path}] (尝试 {attempt+1}/{MAX_RETRIES})')
                    time.sleep(RETRY_DELAY)
                    continue

                # 解析响应
                try:
                    resp_json = resp.json()
                except json.JSONDecodeError:
                    log('WARNING', f'响应非 JSON [{path}]')
                    time.sleep(RETRY_DELAY)
                    continue

                code = resp_json.get('code', -1)
                if code != 200:
                    msg = resp_json.get('msg', resp_json.get('message', 'unknown'))
                    log('ERROR', f'API 返回错误 [{path}]: code={code}, msg={msg}')
                    return None

                # 解密 data 字段
                data = resp_json.get('data', '')
                if isinstance(data, str) and data:
                    decrypted = decrypt_response(data, ts)
                    try:
                        resp_json['data'] = json.loads(decrypted)
                    except json.JSONDecodeError:
                        # 解密后不是 JSON（如 scramble 接口返回 HTML）
                        resp_json['data'] = decrypted

                return resp_json

            except requests.exceptions.Timeout:
                log('WARNING', f'请求超时 [{path}] (尝试 {attempt+1}/{MAX_RETRIES})')
                time.sleep(RETRY_DELAY * (attempt + 1))
                last_error = 'timeout'
            except requests.exceptions.ConnectionError as e:
                # 域名可能不可用，尝试切换
                log('WARNING', f'连接失败 [{self.api_domain}]: {e}')
                self._switch_domain()
                time.sleep(RETRY_DELAY)
                last_error = 'connection'
            except Exception as e:
                log('ERROR', f'请求异常 [{path}]: {e}')
                time.sleep(RETRY_DELAY)
                last_error = str(e)

        log('ERROR', f'API 调用最终失败 [{path}]: {last_error}')
        return None

    def _switch_domain(self):
        """切换到下一个 API 域名"""
        current = self.api_domain
        for d in API_DOMAINS:
            if d != current:
                self.api_domain = d
                self.api_base = f'https://{d}'
                self.session.headers['Referer'] = self.api_base
                log('INFO', f'切换 API 域名: {current} → {d}')
                return
        log('ERROR', '所有 API 域名均已尝试，无可用域名')

    # ---- 高层 API ----

    def search(self, keyword: str, page: int = 1, tag: int = 0) -> list:
        """
        搜索漫画

        Returns:
            [{'id': 'xxx', 'name': 'xxx', 'author': 'xxx'}, ...]
        """
        resp = self._api_call(ENDPOINTS['search'], params={
            'search_query': keyword,
            'page': page,
            'main_tag': tag,
            'o': 'mr',  # 最新排序
            't': 'a',   # 全部时间
        })
        if not resp or not resp.get('data'):
            return []

        data = resp['data']

        # 检查重定向
        if isinstance(data, dict) and data.get('redirect_aid'):
            aid = data['redirect_aid']
            album = self.get_album(aid)
            return [album] if album else []

        # 解析搜索列表
        results = []
        content = data.get('content') or data.get('list') or data
        if isinstance(content, list):
            for item in content:
                results.append({
                    'id': str(item.get('id', '')),
                    'name': item.get('name', ''),
                    'author': item.get('author', ''),
                })
        return results

    def get_album(self, album_id) -> dict:
        """
        获取漫画专辑详情

        Returns:
            {
                'id': 'xxx',
                'name': '漫画名',
                'author': '作者',
                'chapters': [{'id': 'xxx', 'name': '第1话', 'index': 1}, ...]
            }
        """
        album_id = str(album_id)
        resp = self._api_call(ENDPOINTS['album'], params={'id': album_id})
        if not resp or not resp.get('data'):
            return None

        data = resp['data']
        album = {
            'id': str(data.get('id', album_id)),
            'name': data.get('name', ''),
            'author': data.get('author', ''),
            'description': data.get('description', ''),
        }

        # 解析章节列表
        chapters = []
        # APP API 中章节在 series 字段，每个 item: {id, name, ...}
        series = data.get('series') or data.get('chapters') or data.get('episodes') or []
        for i, ch in enumerate(series):
            ch_id = str(ch.get('id', ''))
            ch_name = ch.get('name', '') or f'第{ch_id}话'
            chapters.append({
                'id': ch_id,
                'name': ch_name,
                'index': i + 1,
            })

        album['chapters'] = chapters
        return album

    def get_chapter(self, photo_id, fetch_scramble=True) -> dict:
        """
        获取章节详情（含图片列表）

        APP API /chapter 返回结构:
        {
            'id': 1443509,
            'name': '[Waligner]xxx',
            'series': [],          # 所属系列列表（空=单话）
            'series_id': 0,        # 所属专辑ID（0=无）
            'images': ['00001.webp', ...],
            'tags': '...',
        }

        Returns:
            {
                'id': 'xxx',
                'name': '章节名',
                'album_id': 'xxx',        # 用于 descramble 的 aid
                'album_name': '漫画名',    # 可能为空
                'images': ['00001.webp', '00002.webp', ...],
                'scramble_id': '220980',
            }
        """
        photo_id = str(photo_id)
        resp = self._api_call(ENDPOINTS['chapter'], params={'id': photo_id})
        if not resp or not resp.get('data'):
            return None

        data = resp['data']

        # album_id: 优先 series_id（非0时），否则用 photo_id 自身
        sid = data.get('series_id', 0)
        if sid and str(sid) not in ('0', ''):
            album_id = str(sid)
        else:
            album_id = str(data.get('id', photo_id))

        # album_name: 从 series 列表取第一个的名称
        series_list = data.get('series', [])
        if series_list and len(series_list) > 0:
            album_name = series_list[0].get('name', '')
        else:
            album_name = ''

        chapter = {
            'id': str(data.get('id', photo_id)),
            'name': data.get('name', '') or f'章节 {photo_id}',
            'album_id': album_id,
            'album_name': album_name,
        }

        # 图片列表
        images = data.get('images', [])
        if not images:
            images = data.get('photo_list', data.get('photos', []))
        if images and isinstance(images[0], dict):
            images = [img.get('name', img.get('img_name', '')) for img in images]
        chapter['images'] = [str(img) for img in images]

        # 扰乱算法 ID
        if fetch_scramble:
            chapter['scramble_id'] = self._get_scramble_id(photo_id, album_id)
        else:
            chapter['scramble_id'] = None

        return chapter

    def _get_scramble_id(self, photo_id, album_id=None) -> str:
        """
        获取扰乱算法版本号（基于 aid 推算，无需调用 API）

        规律:
        - aid < 220980: 无扰乱
        - 220980 <= aid < 268850: N=10
        - 268850 <= aid <= 421925: N=(ord(md5[-1]) % 10)*2+2
        - aid >= 421926: N=(ord(md5[-1]) % 8)*2+2

        返回版本号字符串，供缓存使用。
        """
        if photo_id in self._scramble_cache:
            return self._scramble_cache[photo_id]
        if album_id and album_id in self._scramble_cache:
            return self._scramble_cache[album_id]

        aid_str = album_id or photo_id
        try:
            aid = int(aid_str)
        except (ValueError, TypeError):
            aid = int(photo_id) if photo_id else 0

        if aid < SCRAMBLE_220980:
            scramble_id = str(aid)
        elif aid < SCRAMBLE_268850:
            scramble_id = '220980'
        elif aid < SCRAMBLE_421926:
            scramble_id = '268850'
        else:
            scramble_id = '421926'

        self._scramble_cache[photo_id] = scramble_id
        if album_id:
            self._scramble_cache[album_id] = scramble_id

        return scramble_id

    def get_photo_urls(self, photo_id, image_names: list, cdn_domain: str = None) -> list:
        """根据图片文件名列表构建完整 URL"""
        cdn = cdn_domain or IMAGE_DOMAINS[0]
        urls = []
        for name in image_names:
            # 格式: https://cdn-msp.jmapiproxy1.cc/media/photos/{photo_id}/{filename}
            urls.append(f'https://{cdn}/media/photos/{photo_id}/{name}')
        return urls
