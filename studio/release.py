"""Assemble a reproducible offline source bundle by explicit allowlist."""
import hashlib, zipfile, sys, csv
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]

def selected():
    paths=['studio/ADVANCES.md','studio/advances/REPORT.md','docs/images/field.png','studio/PARALLEL.md','studio/parallel/REPORT.md','docs/images/parallel.png','studio/FRONTIER.md','studio/frontier/REPORT.md','docs/images/frontier.png','启动巡检研究台.command','studio/README.md','studio/EXPERIMENTS.md',
        'studio/EXTENSION.md','studio/extra-requirements.txt','studio/extension/REPORT.md',
        'typhoon_wind_pipeline/data/stations.csv','docs/images/expansion.png','studio/results/REPORT.md',
        'corpus/v1/events.csv','corpus/v1/documents.csv','catalog/hourly_wind.csv',
        'output/next_stage_campaign_v4_20261009/data/geography_registry.json',
        'typhoon_wind_pipeline/data/targets.csv','studio/requirements.txt','studio/windows_r.csv',
        'studio/macau/README.md','docs/images/roads.png','studio/macau/source.json','studio/macau/gazetteer.json','studio/macau/network.json',
        'studio/macau/basemap.json','studio/vendor/LICENSE','studio/vendor/leaflet.js',
        'studio/vendor/leaflet.css','studio/reproduce.py']
    for pattern in ('studio/advances/*.json','studio/advances/*.csv','studio/parallel/*.json','studio/parallel/*.csv','studio/frontier/*.json','studio/frontier/*.csv','studio/frontier/*.zip','studio/frontier/*.nc',
        'studio/*.py','studio/*.cpp','studio/*.html','studio/*.css','studio/*.js',
        'studio/extension/*.json','studio/extension/*.csv','studio/extension/cold/*.json',
        'studio/extension/warm/*.json','studio/extension/matched/*.json','studio/extension/data/*.csv',
        'studio/extension/data/*.json','studio/extension/data/*.nc','studio/extension/data/*.gz',
        'studio/macau/*.py','studio/results/*.json','studio/results/*.csv',
        'studio/results/pilot/*.json','corpus/v1/text/**/*.txt','output/experiment_campaign_20261007/src/*.py'):
        paths.extend(str(p.relative_to(ROOT)) for p in ROOT.glob(pattern))
    with (ROOT/'corpus/v1/documents.csv').open(encoding='utf-8-sig') as stream:
        for r in csv.DictReader(stream):
            rel=Path(r['text'])
            if rel.suffix!='.txt' or '..' in rel.parts or rel.is_absolute():raise ValueError('invalid relative text path')
            paths.append(str(rel))
    return sorted(set(paths))

def pack(out):
    prefix='WindTrace/'
    def put(z,k,v,mode=0o644):
        h=zipfile.ZipInfo(prefix+k,(2026,12,15,0,0,0))
        h.external_attr=(0o100000|mode)<<16
        z.writestr(h,v,compress_type=zipfile.ZIP_DEFLATED)
    sums=[]
    with zipfile.ZipFile(out,'w') as z:
        for p in selected():
            path=ROOT/p
            if path.is_symlink() or not path.resolve().is_relative_to(ROOT):raise ValueError('outside package')
            data=path.read_bytes()
            if (b'/Use'+b'rs/') in data or (b'Bearer '+b'sk-') in data or (b'DEEPSEEK_API_KEY='+b'sk-') in data:
                raise ValueError('inspect '+p)
            sums.append(hashlib.sha256(data).hexdigest()+'  '+p)
            put(z,p,data,0o755 if p.endswith('.command') else 0o644)
        put(z,'README.md',('''# 风迹 · 无人机巡检研究台

使用 Python 3.13。在此目录打开终端，运行以下命令。

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r studio/requirements.txt
python -B studio/verify_lab.py
python -B studio/server.py --open
```

进入 [实验中心](http://127.0.0.1:8765/lab)。默认地图和归档数据均在本地，不需要密钥。当前机器已有依赖时，macOS 可以双击「启动巡检研究台.command」。Windows 可用 `.venv\\Scripts\\python.exe` 代替激活后的 python。

[并行求解](http://127.0.0.1:8765/lab#parallel) 包含异质机队与五种子完整归档。见[报告](studio/parallel/REPORT.md)和[复现说明](studio/PARALLEL.md)。重新求解需 C++17 及 studio/extra-requirements.txt 中的依赖。

[风险实验](http://127.0.0.1:8765/lab#frontier) 提供可交互的参数对照、异质机队和精确定价重算。详见[前期报告](studio/frontier/REPORT.md)与[复现说明](studio/FRONTIER.md)。

[扩容回测](http://127.0.0.1:8765/lab#scaleup) 提供逐时航线与风暴敏感性分析。[本轮结果](studio/extension/REPORT.md) 和 [重算说明](studio/EXTENSION.md) 可直接离线阅读。重算强化下界需 C++17，完整重跑还需安装 studio/extra-requirements.txt。

详见 [实验协议与结果](studio/EXPERIMENTS.md)。开发用的在线 S/M 需要另配密钥并产生费用。包内不含私人配置和付费请求缓存。公开原始网页、ERA5、IBTrACS、论文和其余归档位于 [完整仓库](https://github.com/yqdiao/uav-evidence-or)。地图及派生数据 © OpenStreetMap 贡献者，ODbL 1.0。仅用于历史条件仿真。
''').encode())
        put(z,'CHECKSUMS.txt',('\n'.join(sums)+'\n').encode())
    print(out,len(sums),out.stat().st_size,hashlib.sha256(out.read_bytes()).hexdigest())

if __name__=='__main__':pack(Path(sys.argv[1]))
