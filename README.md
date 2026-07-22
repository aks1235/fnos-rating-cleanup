# TMDB 评分清理工具

按 TMDB 评分批量清理飞牛挂载网盘(夸克)上的低分影视资源。
扫描 → 生成「确认删除 / 待人工确认」两栏清单 → 审清单 → 删除整目录。

定位:低频、手动触发、删除前必须过目清单。不可逆操作走 scan → execute 两步走,
误删兜底依赖夸克网盘自带回收站(10-15 天可恢复)。

## 特性

- 扫描 `/media/cloud/影视` 下「电影 / 剧集 / 动漫」三类目录
- 优先从目录名 `{tmdb=xxx}` 提取 ID 直接查评分(置信度高,零误差)
- 无 ID 目录用清理后片名搜 TMDB,匹配明确进入中置信度,模糊则进待确认栏
- 清单分两栏:「确认删除」(高/中置信度且评分 < 阈值)、「待人工确认」(低置信度)
- 两步走:`--scan` 只生成清单,`--execute` 才删
- TMDB 查询 5 天缓存,限频 0.3s/请求,429 退避重试一次
- 纯本地文件系统操作(`shutil.rmtree`),不调用任何网盘官方 API

## 部署

### 直接 uv 运行(开发/调试)

```bash
cd /home/yuan/github/fnos-rating-cleanup
uv sync

export TMDB_API_KEY=你的key
export MEDIA_ROOT=/vol02/1000-1-0519e45a/影视   # 宿主直连路径
export OUTPUT_DIR=./output
export CACHE_DIR=./data

uv run python cleanup.py --scan
```

### Docker 运行(生产)

1. 在项目目录创建 `.env`(或导出环境变量):

    ```
    TMDB_API_KEY=你的key
    ```

2. 修改 `docker-compose.yml` 中 volumes 左侧路径以匹配你飞牛的实际挂载点(默认 `/vol02/1000-1-0519e45a`)。

3. 扫描:

    ```bash
    docker compose run --rm rating-cleanup --scan
    # 审 ./output/cleanup_list.txt
    ```

4. 删除:

    ```bash
    docker compose run --rm rating-cleanup --execute           # 会 input yes 二次确认
    # 或非交互(脚本场景,慎用):
    docker compose run --rm rating-cleanup --execute --confirm
    ```

## 配置项

| 环境变量 | 默认值 | 说明 |
|---|---|---|
| `TMDB_API_KEY` | (必填) | TMDB API Key,TgtoDrive 在用的同一把即可 |
| `MEDIA_ROOT` | `/media/cloud/影视` | 影视根目录 |
| `SCAN_CATEGORIES` | `电影,剧集,动漫` | 扫描的分类子目录,逗号分隔 |
| `MIN_RATING` | `7.0` | TMDB 评分阈值,低于此值进确认删除栏 |
| `CACHE_DIR` | `/data` | TMDB 缓存目录(`tmdb_cache.json`) |
| `OUTPUT_DIR` | `/output` | 清单与日志输出目录 |

分类→媒体类型映射硬编码在 `config.py`:`电影→movie`,`剧集/动漫→tv`。

## 用法示例

### scan(只生成清单,不删)

```bash
uv run python cleanup.py --scan
```

输出:
- `./output/cleanup_list.txt` — 两栏纯文本清单,格式 `评分 | 置信度 | 片名 | 路径`
- 控制台打印汇总:确认删除 N 部、待确认 M 部

### execute(按清单删除整目录)

```bash
uv run python cleanup.py --execute
# 打印待删清单 → input yes 确认 → 逐个 rmtree + 记日志
```

`--execute --confirm` 跳过 `yes` 交互(脚本场景慎用)。

## 输出文件

| 文件 | 说明 |
|---|---|
| `output/cleanup_list.txt` | 两栏清单,人工审核 |
| `output/cleanup.log` | 运行日志(stdout 同步),含 `[DELETE]`/`[SKIP]` 删除记录,可追溯删了什么 |
| `data/tmdb_cache.json` | TMDB 查询缓存,5 天 TTL |

## 置信度分级

| 情况 | 置信度 | 去向 |
|---|---|---|
| 目录带 `{tmdb=xxx}`,按 ID 查到评分 | high | 评分 < 阈值 → 确认删除 |
| 无 ID,片名搜索唯一且标题匹配(包含或相似度 > 0.7) | medium | 评分 < 阈值 → 确认删除 |
| 无 ID,搜索模糊或多个候选 | low | 待人工确认栏(不自动删) |
| TMDB 查询失败/无结果 | low | 待人工确认栏 |

## 风险与回滚

- **误删好片**:带 ID 零误差 + 无 ID 模糊进待确认 + 清单过目 + yes 确认,四道防线
- **误删恢复**:夸克网盘自带回收站 10-15 天,工具层不重复备份
- **TMDB 限频**:0.3s 限频 + 429 退避 2s 重试一次 + 缓存兜底
- **片名解析漏**:clean_name 正则覆盖常见格式,漏的进待确认不自动删
- **rmtree 权限失败**:跳过 + WARNING + 记日志,不中断
- **挂载只读**:rmtree 失败时日志提示检查挂载 `rw`
- **代码回滚**:本目录不是 git 仓库(开发期),出错重建即可

## 完成前自检(api/design 一致性)

- 无任何网盘 SDK(`p115client`/`quark` 全程未引入,纯 `os`/`shutil` + `requests` 调 TMDB)
- 必填 env 缺失有明确报错退出(见 `config.load_config`)
- 带 ID 的目录置信度 high 且评分按 ID 直接查
- 无 ID 模糊的进待确认栏不自动删
- `--execute` 必须 `yes` 确认(或带 `--confirm` 才跳过)
- 删除日志记录完整(片名评分路径时间)

## TODO(后置特性,本期不做)

- 豆瓣双源评分对照
- 自动定时清理(cron / 守护进程)
- TG Bot / Web UI 交互
- 自建回收站备份(目前依赖网盘回收站)
- 评分趋势统计
- 多管理员多库管理
- 并发查询(目前串行,限频下无收益)
