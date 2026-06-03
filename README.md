# jm_downloader - 禁漫天堂 APP API 下载器

纯 Python 实现，**无需浏览器、不用过 Cloudflare**。

利用禁漫 APP 移动端接口直接下载，一行命令搞定。

## 安装

```bash
pip install -r requirements.txt
```

依赖：`requests` + `pycryptodome` + `Pillow`，全部纯 Python，无需 Chromium。

## 用法

### 下载章节

```bash
# 直接用章节 ID
python main.py 1443509

# 从禁漫 URL
python main.py https://18comic.vip/photo/1443509

# 指定输出目录
python main.py -o ./我的漫画 1443509
```

### 下载整部漫画

```bash
python main.py -a 123456
```

### 搜索并下载

```bash
python main.py -s "关键词"
```

### 使用代理

```bash
# 自动检测本地代理 (localhost:7890/7891/10809...)
python main.py 1443509

# 手动指定代理
python main.py -p http://127.0.0.1:7890 1443509

# 直连（不使用代理）
python main.py --no-proxy 1443509
```

### 调整线程

```bash
python main.py -t 12 1443509   # 12 线程下载
```

## 完整参数

| 参数 | 说明 | 默认值 |
|------|------|--------|
| `target` | 章节 ID / URL | - |
| `-a, --album` | 下载整部漫画 | - |
| `-s, --search` | 搜索关键词 | - |
| `-o, --output` | 输出目录 | `./output` |
| `-t, --threads` | 下载线程数 | 6 |
| `-p, --proxy` | 代理地址 | 自动检测 |
| `--no-proxy` | 不使用代理 | - |

## 原理

禁漫 APP 接口部署在独立域名（`cdnhjk.net` 等），不经过 Cloudflare。

请求时携带 MD5 签名的 Token：
```
token = MD5(时间戳 + "18comicAPP")
tokenparam = "时间戳,2.0.21"
```

响应数据用 AES-ECB 加密，解密后得到 JSON 数据。

## 输出

下载完成后打包为 ZIP，存放在 `输出目录/漫画名/章节名.zip`。
