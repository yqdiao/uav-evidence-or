# 原始资料与离线复现

2026-12-15 归档。实验基线为 [18c1314](https://github.com/yqdiao/uav-evidence-or/tree/18c1314)，本次补充只扩展数据与审计材料。引用时记录下载版本的完整 Git 提交号及 SHA256SUMS。原始资料保留各提供方署名与条款。

## 按归档版本复核

在全新目录执行。首次安装依赖需要联网，之后检查可离线运行。测试环境为 Python 3.13.4，macOS。

```sh
git clone https://github.com/yqdiao/uav-evidence-or.git
cd uav-evidence-or
git rev-parse HEAD
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-replay.txt
.venv/bin/python verify.py
.venv/bin/python replay_raw.py
```

第一项检查 SHA-256、开发情景及论文引用。第二项从 HTML 重新提取 16 篇正文，流式解压并校验路径原表和事件编号，从 NetCDF 读取风分量，逐条比对 1,625 个历史样本和 5 场各 6 个评价样本。分量误差的欧氏范数须小于 0.00001 m/s。成功时打印 Raw data replay passed。无需 DeepSeek、CDS 账号或商业求解器。此流程检验数据来源与处理结果，未重跑智能体或求解器。

如需重新生成索引，在独立副本按顺序执行下列命令。最后检查差异，避免用新快照覆盖旧实验。

```sh
.venv/bin/python build_catalog.py
.venv/bin/python replay_raw.py --build
.venv/bin/python verify.py
git diff -- catalog
```

## 扩展语料

[扩展版](corpus/README.md)另有逐事件统计、时点分流、原文与风场索引。运行 `python3 corpus/check.py` 校验扩展版。下述 16 篇仅指早期归档。

## 原开发通报

[逐篇入口](catalog/REPORTS.md)和[机器可读索引](catalog/report_files.csv)给出来源网址、获取时刻、HTML 与正文路径、提取选择器、哈希和原清单。按 id 与 [时间筛选表](catalog/official_reports.csv) 关联。早期四份网页保留全页文字及 .article.txt 正文。后续十一份使用文章区块文本。新闻局苏拉预警在原实验返回 403，2026-12-15 重新取得 HTTP 200 并单列于 [recovered](catalog/recovered)。它不回填原实验。页面版本只能证明抓取时所见，不能独立证明决策时点所见。

重新获取时从 report_files.csv 的 url 列读取官方入口，记录最终网址、UTC 抓取时刻、HTTP 状态与响应字节的 SHA-256。保存至新目录，采用 selector 列对应的正文区块和 replay_raw.py 中的文本处理规则。若正文、发布日期或页面结构不同，应登记新版本。HTML 不包含外链图片、附件及脚本资源的离线副本。

## IBTrACS

来源为 NOAA/NCEI [IBTrACS](https://www.ncei.noaa.gov/products/international-best-track-archive-for-climate-stewardship-ibtracs)，西太平洋 WP v04r01。[原始 CSV 的 gzip 包](typhoon_wind_pipeline/data/raw/ibtracs.WP.list.v04r01.csv.gz)解压后为 114,082,478 字节。以下命令在仓库根目录执行。

```sh
gzip -dc typhoon_wind_pipeline/data/raw/ibtracs.WP.list.v04r01.csv.gz > ibtracs.WP.list.v04r01.csv
shasum -a 256 -c typhoon_wind_pipeline/data/raw/ibtracs.sha256
```

要重新获取，请另存 [NOAA 在线 CSV](https://www.ncei.noaa.gov/data/international-best-track-archive-for-climate-stewardship-ibtracs/v04r01/access/csv/ibtracs.WP.list.v04r01.csv)。同一版本号的在线内容可能更新。复跑旧管道时将已核对的解压文件放到独立工作副本的 typhoon_wind_pipeline/data/raw 下，按 [管道说明](typhoon_wind_pipeline/README.md) 使用 build_signal_events.py 和目录模式。原缓存下载时刻未核实，以文件摘要锁定版本。

## ERA5

来源为 Copernicus Climate Change Service (C3S), Climate Data Store, [ERA5 hourly data on single levels](https://doi.org/10.24381/cds.adbb2d47)，CC BY。包含经处理的 Copernicus 气候变化服务信息。欧盟委员会及 ECMWF 不承担由本研究使用这些数据产生的责任。

[主缓存](typhoon_wind_pipeline/data/raw/era5)包含 86 个文件（含其他年份和旧窗口）。[韦帕补充缓存](output/next_stage_campaign_v4_20261009/data/raw/era5)另含 2 个文件与请求记录。[文件表](catalog/netcdf_files.csv)列出时间覆盖、格点及摘要。[逐小时对照](catalog/wind_lineage.csv)用表名、风暴编号和 UTC 时刻定位匹配文件。多个缓存有相同数值时用竖线并列，表示数值可复核，不推定当时读取的唯一文件。评价资料只在固定部署后使用。

重新下载需在 [CDS](https://cds.climate.copernicus.eu/datasets/reanalysis-era5-single-levels) 接受相应条款并在本机配置凭证。按 [配置](typhoon_wind_pipeline/config.yaml) 选择 reanalysis、10 m u/v、逐小时 UTC、NetCDF，区域按北西南东依次为 22.41、113.315、21.91、113.815。以 22.16°N、113.565°E 为查询点，实际最近格点为 22.25°N、113.5°E。事件参考时刻优先采用登陆时间，缺失则取最近接近时间，使用其后第 6 至 30 小时。详见 [下载与提取程序](typhoon_wind_pipeline/typhoon_pipeline/wind.py) 和 [补充请求](output/next_stage_campaign_v4_20261009/data/raw/era5/requests.json)。主缓存未保留完整成功请求日志，重新下载以时间、格点和分量核对。地面区域代理风未作航高与地形订正。

## 2026 年新增留出风的交叉核对

[CDS 逐小时时序](https://doi.org/10.24381/1cf1ad76) 保存为[原始下载包](studio/frontier/era5.zip)和[解包后的单点 NetCDF](studio/frontier/era5.nc)。[请求与逐小时索引](studio/frontier/cds.json)列出网格、时段、单位核对所用数据及文件摘要。5 个事件的全部 125 个留出小时由同一时序文件覆盖。原始区域切片与单格时序分开归档。另三个格点的压缩原件、NetCDF、对照结果以及 5 个派生区域切片见[四格索引](studio/frontier/grid.json)。[详细说明](studio/FRONTIER.md)。
