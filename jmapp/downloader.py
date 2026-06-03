"""
多线程图片下载器 + 反扰乱 + 输出打包
"""
import os
import re
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from threading import Lock

from .config import (
    IMAGE_DOMAINS, IMAGE_HEADERS_TEMPLATE,
    DOWNLOAD_THREADS, REQUEST_TIMEOUT, MAX_RETRIES, RETRY_DELAY,
)
from .descramble import descramble_image
from .client import log


def _sanitize(name: str) -> str:
    """清理文件名中的非法字符"""
    return re.sub(r'[\\/:*?"<>|]', '_', name).strip().rstrip('.')


class JmDownloader:
    """禁漫下载器：章节下载 + 整部下载 + 搜索下载"""

    def __init__(self, client, output_dir: str = './output',
                 threads: int = None, cdn_domain: str = None):
        """
        Args:
            client: JmClient 实例
            output_dir: 输出目录
            threads: 下载线程数
            cdn_domain: 图片 CDN 域名
        """
        self.client = client
        self.output_dir = output_dir
        self.threads = threads or DOWNLOAD_THREADS
        self.cdn_domain = cdn_domain or IMAGE_DOMAINS[0]

    # ---- 章节下载 ----

    def download_chapter(self, photo_id, output_dir=None):
        """
        下载单个章节

        Returns:
            {'success': bool, 'title': str, 'path': str, 'count': int, 'size': int, 'msg': str}
        """
        photo_id = str(photo_id)
        out_dir = output_dir or self.output_dir
        os.makedirs(out_dir, exist_ok=True)

        log('INFO', f'获取章节信息: {photo_id}')
        chapter = self.client.get_chapter(photo_id)
        if not chapter or not chapter.get('images'):
            return {
                'success': False, 'title': photo_id, 'path': '',
                'count': 0, 'size': 0, 'msg': '获取章节信息失败'
            }

        title = chapter['name']
        album_name = chapter.get('album_name', '')
        album_id = chapter.get('album_id', photo_id)
        images = chapter['images']

        log('SUCCESS', f'{title} ({len(images)} 张)')

        # 输出子目录：漫画名/章节名
        if album_name:
            chapter_dir = os.path.join(out_dir, _sanitize(album_name), _sanitize(title))
        else:
            chapter_dir = os.path.join(out_dir, _sanitize(title))
        os.makedirs(chapter_dir, exist_ok=True)

        # 检查已存在
        zip_path = os.path.join(chapter_dir, f'{_sanitize(title)}.zip')
        if os.path.exists(zip_path):
            file_size = os.path.getsize(zip_path)
            log('INFO', f'文件已存在，跳过: {os.path.basename(zip_path)}')
            return {
                'success': True, 'title': title, 'path': zip_path,
                'count': len(images), 'size': file_size, 'msg': '已存在，跳过'
            }

        # 多线程下载 + 反扰乱
        downloaded = self._download_images(images, chapter_dir, album_id, photo_id)
        if not downloaded:
            return {
                'success': False, 'title': title, 'path': '',
                'count': 0, 'size': 0, 'msg': '图片全部下载失败'
            }

        # 打包为 ZIP
        try:
            with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zf:
                for fp in downloaded:
                    zf.write(fp, os.path.basename(fp))
            file_size = os.path.getsize(zip_path)
            log('SUCCESS', f'打包完成: {os.path.basename(zip_path)} ({file_size / 1024 / 1024:.1f} MB)')
        except Exception as e:
            log('ERROR', f'打包失败: {e}')
            return {
                'success': True, 'title': title, 'path': chapter_dir,
                'count': len(downloaded), 'size': 0,
                'msg': f'图片已下载，打包失败: {e}'
            }

        # 清理原始图片
        for fp in downloaded:
            try:
                os.remove(fp)
            except Exception:
                pass

        return {
            'success': True, 'title': title, 'path': zip_path,
            'count': len(images), 'size': file_size, 'msg': '下载成功'
        }

    # ---- 整部下载 ----

    def download_album(self, album_id, output_dir=None):
        """下载整部漫画（所有章节）"""
        album_id = str(album_id)
        out_dir = output_dir or self.output_dir

        log('INFO', f'获取漫画信息: {album_id}')
        album = self.client.get_album(album_id)
        if not album:
            return {
                'success': False, 'title': album_id, 'path': '',
                'count': 0, 'size': 0, 'msg': '获取漫画信息失败'
            }

        chapters = album.get('chapters', [])
        if not chapters:
            return {
                'success': False, 'title': album['name'], 'path': '',
                'count': 0, 'size': 0, 'msg': '无章节'
            }

        log('SUCCESS', f'{album["name"]} - 共 {len(chapters)} 话')

        success = 0
        total_size = 0
        for i, ch in enumerate(chapters, 1):
            log('INFO', f'[{i}/{len(chapters)}] {ch["name"]}')
            result = self.download_chapter(ch['id'], out_dir)
            if result['success']:
                success += 1
                total_size += result['size']
            if i < len(chapters):
                time.sleep(1)

        return {
            'success': success > 0, 'title': album['name'], 'path': out_dir,
            'count': success, 'size': total_size,
            'msg': f'成功 {success}/{len(chapters)} 话'
        }

    # ---- 搜索下载 ----

    def download_search(self, keyword: str, output_dir=None,
                        top_n: int = 1) -> dict:
        """搜索并下载第一个匹配结果"""
        results = self.client.search(keyword)
        if not results:
            return {
                'success': False, 'title': keyword, 'path': '',
                'count': 0, 'size': 0, 'msg': f'未找到 "{keyword}"'
            }

        # 尝试精确匹配
        target = None
        kw_lower = keyword.lower()
        for r in results:
            if r['name'].lower() == kw_lower:
                target = r
                break
        if not target:
            target = results[0]

        log('SUCCESS', f'找到: {target["name"]} (共 {len(results)} 个结果)')
        return self.download_album(target['id'], output_dir)

    # ---- 内部图片下载 ----

    def _download_images(self, image_names, temp_dir, album_id, photo_id):
        """多线程下载 + 反扰乱 + CDN 切换"""
        total = len(image_names)
        downloaded = {}
        lock = Lock()

        threads = max(1, min(self.threads, total))
        log('INFO', f'下载图片: {total} 张 ({threads} 线程)')

        def _download_one(idx, img_name):
            img_path = os.path.join(temp_dir, f'{idx:03d}.webp')

            # 依次尝试所有 CDN 域名
            for cdn_idx, cdn in enumerate([self.cdn_domain] +
                                          [d for d in IMAGE_DOMAINS if d != self.cdn_domain]):
                url = f'https://{cdn}/media/photos/{photo_id}/{img_name}'
                raw = self._download_single(url, img_name, idx)
                if raw is not None:
                    if cdn_idx > 0:
                        log('INFO', f'CDN 切换成功 [{img_name}]: {cdn}')

                    # 反扰乱
                    try:
                        raw = descramble_image(raw, album_id, img_name)
                    except Exception as e:
                        log('WARNING', f'反扰乱跳过 [{img_name}]: {e}')

                    with open(img_path, 'wb') as f:
                        f.write(raw)

                    with lock:
                        downloaded[idx] = img_path
                    return img_path

            log('ERROR', f'最终下载失败 [{img_name}]')
            return None

        with ThreadPoolExecutor(max_workers=threads) as executor:
            futures = {
                executor.submit(_download_one, i + 1, name): i
                for i, name in enumerate(image_names)
            }
            for future in as_completed(futures):
                try:
                    future.result()
                except Exception as e:
                    idx = futures[future]
                    log('ERROR', f'线程异常 [{idx+1}]: {e}')

        log('SUCCESS', f'下载完成: {len(downloaded)}/{total}')
        return [downloaded[i] for i in sorted(downloaded.keys())]

    def _download_single(self, url, img_name, page_num):
        """下载单张图片（含重试）"""
        for attempt in range(MAX_RETRIES + 2):
            try:
                headers = {
                    **IMAGE_HEADERS_TEMPLATE,
                    'Referer': f'https://{self.client.api_domain}/',
                }
                resp = self.client.session.get(
                    url, headers=headers, timeout=REQUEST_TIMEOUT
                )
                if resp.status_code == 200 and len(resp.content) > 2000:
                    return resp.content
                log('WARNING',
                    f'HTTP {resp.status_code} [{img_name}] (尝试 {attempt+1})')
                time.sleep(RETRY_DELAY * (attempt + 1))
            except Exception as e:
                log('WARNING',
                    f'下载失败 [{img_name}] (尝试 {attempt+1}): {e}')
                time.sleep(RETRY_DELAY * (attempt + 1))
        return None
