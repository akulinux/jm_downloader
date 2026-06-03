"""
禁漫天堂 APP API 下载器 CLI

用法:
    jm DL 1443509                          # 下载章节
    jm DL https://18comic.vip/photo/1443509  # 从URL下载章节
    jm DL -a 123456                        # 下载整部漫画
    jm DL -s "关键词"                       # 搜索并下载
"""
import argparse
import re
import sys
import os
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from jmapp import JmClient, JmDownloader
from jmapp.config import DOWNLOAD_THREADS, IMAGE_DOMAINS, API_DOMAINS
from jmapp.client import log


def parse_url(url: str) -> tuple:
    """解析 URL 返回 (type, id)"""
    m = re.search(r'/photo/(\d+)', url)
    if m:
        return ('chapter', m.group(1))
    m = re.search(r'/album/(\d+)', url)
    if m:
        return ('album', m.group(1))
    return ('unknown', url)


def main():
    parser = argparse.ArgumentParser(
        description='禁漫天堂 APP API 下载器 - 无需浏览器，直接下载',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog='''
示例:
  python main.py 1443509                       下载章节 1443509
  python main.py https://18comic.vip/photo/1443509  从URL下载
  python main.py -a 123456                     下载整部漫画
  python main.py -s "关键词"                    搜索并下载第一部
  python main.py -o ./漫画 1443509              指定输出目录
  python main.py -t 12 1443509                  12线程下载
  python main.py -p http://127.0.0.1:7890 1443509  使用代理
        '''
    )

    parser.add_argument('target', nargs='?',
                        help='章节ID/URL')
    parser.add_argument('-a', '--album',
                        help='下载整部漫画（album ID）')
    parser.add_argument('-s', '--search',
                        help='按关键词搜索并下载')
    parser.add_argument('-o', '--output', default='./output',
                        help='输出目录 (默认: ./output)')
    parser.add_argument('-t', '--threads', type=int, default=DOWNLOAD_THREADS,
                        help=f'下载线程数 (默认: {DOWNLOAD_THREADS})')
    parser.add_argument('-p', '--proxy',
                        help='代理地址，如 http://127.0.0.1:7890')
    parser.add_argument('--no-proxy', action='store_true',
                        help='不使用代理（直连）')
    parser.add_argument('-v', '--version', action='store_true',
                        help='显示版本')

    args = parser.parse_args()

    if args.version:
        from jmapp import __version__
        print(f'jm_downloader v{__version__}')
        return

    # 决定代理
    proxy = None
    if args.no_proxy:
        proxy = None
        log('INFO', '直连模式（不使用代理）')
    elif args.proxy:
        proxy = args.proxy
    else:
        # 自动检测代理
        import requests as _r
        for port in [7890, 7891, 10809, 1080, 2080]:
            try:
                s = _r.Session()
                s.proxies = {'http': f'http://127.0.0.1:{port}',
                             'https': f'http://127.0.0.1:{port}'}
                s.head('https://www.cdnhjk.net', timeout=5)
                proxy = f'http://127.0.0.1:{port}'
                log('INFO', f'自动检测到代理: {proxy}')
                break
            except Exception:
                pass

    if not proxy and not args.no_proxy:
        log('INFO', '未检测到代理，尝试直连...')
        log('INFO', '如果 APP API 域名需要代理，请用 -p 指定')

    # 创建客户端
    client = JmClient(proxy=proxy)
    dl = JmDownloader(client, output_dir=args.output, threads=args.threads)

    # 确定操作
    start_time = time.time()

    if args.album:
        result = dl.download_album(args.album)
    elif args.search:
        result = dl.download_search(args.search)
    elif args.target:
        url_type, target_id = parse_url(args.target)
        if url_type == 'chapter':
            result = dl.download_chapter(target_id)
        elif url_type == 'album':
            result = dl.download_album(target_id)
        else:
            # 尝试作为章节 ID
            result = dl.download_chapter(args.target)
    else:
        parser.print_help()
        return

    # 输出结果
    elapsed = time.time() - start_time
    if result['success']:
        log('SUCCESS',
            f'完成! [{result["title"]}] '
            f'{result["count"]}页 '
            f'{result["size"]/1024/1024:.1f}MB '
            f'({elapsed:.1f}s)')
    else:
        log('ERROR', f'失败: {result["msg"]}')


if __name__ == '__main__':
    main()
