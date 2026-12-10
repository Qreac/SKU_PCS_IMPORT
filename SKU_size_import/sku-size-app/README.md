# SKU 单PCS尺寸录入（Streamlit）

手机浏览器可用的 SKU 单PCS长宽高录入工具。SKU 清单支持**上传 Excel 累积**，首次运行以 `skus.csv`（240 个型号）为底表。

## 功能

- **上传 SKU 清单**（页面顶部「📥 上传 SKU 清单」，手机也能直接选文件）
  - 支持 `.xlsx` / `.xls` / `.csv`，**只读取 A 列**，**第一行按数据读取**（不做表头）
  - 每次上传都自动过滤已存在的 SKU（忽略大小写），只把新的并入清单
  - 导入前先显示「文件内共 N 个：新增 X 个，已存在跳过 Y 个」，确认后才写入
  - 空单元格、文件内重复的 SKU 自动忽略；纯数字 SKU（如 12345）按文本保留，不会变成 12345.0
  - 可选勾选「首行是表头，跳过首行」，默认不勾（按你的要求首行算数据）
- **待填写页**：搜索框输入 / 粘贴 SKU → 命中后弹出弹窗填写「长 L / 宽 W / 高 H」→ 保存
  - 支持精确匹配、包含匹配（匹配多个时下拉选择）
  - 保存时实时显示单PCS体积（cm³）
  - 页面下方只列出**尚未填写单PCS长宽高**的 SKU
- **已填写完成页**：只展示已填写的 SKU（卡片形式，含尺寸、体积、更新时间），支持关键字筛选、导出 CSV
- **修改 / 删除**：已填写的记录可重新打开弹窗改尺寸，或删除后回到待填写
- 顶部显示总体进度（已完成 X / 总数）

## 启动

```bash
pip install -r requirements.txt
streamlit run app.py
```

浏览器打开 http://localhost:8501 。

### 手机访问

- 电脑和手机连同一个 Wi-Fi，启动后终端会打印 `Network URL`（如 `http://192.168.1.5:8501`），手机浏览器直接打开
- 或部署到服务器后访问公网地址（Streamlit Community Cloud / 内网服务器均可）
- 页面已按移动端适配：单列布局、输入框 17px、按钮 44px 高、弹窗全宽

## 数据存储

两个本地文件（都在 `data/` 下，均为临时文件 + `os.replace` 原子写入，多人同时保存不会写坏）：

| 文件 | 内容 |
| --- | --- |
| `data/skus.json` | SKU 清单（字符串数组，按上传顺序）。首次运行由 `skus.csv` 播种，之后上传的 SKU 追加进去 |
| `data/sku_dimensions.json` | 单PCS尺寸 |

```json
{
  "RCK06WS-POT": { "length": 30.0, "width": 20.0, "height": 10.0, "unit": "cm", "updated_at": "2026-12-10 13:07:22" }
}
```

想清空重来：删掉 `data/skus.json` 会重新用 `skus.csv` 播种；删掉 `data/sku_dimensions.json` 会清空所有已填尺寸。

## 换成真实数据库

只需要改 `storage.py`，`app.py` 一行都不用动。保持这 6 个函数的签名：

| 函数 | 作用 |
| --- | --- |
| `load_skus() -> list[str]` | 返回 SKU 清单 |
| `merge_skus(items) -> (added, skipped)` | 并入新 SKU（忽略大小写去重），返回新增列表与跳过数量 |
| `get_all() -> dict` | 返回 `{sku: {length, width, height, unit, updated_at}}` |
| `get(sku)` | 返回单条或 `None` |
| `upsert(sku, length, width, height, unit)` | 新增或覆盖 |
| `delete(sku)` | 删除一条 |

SQLite 示例：

```python
import sqlite3

DB = Path(__file__).parent / "data" / "sku.db"

def _conn():
    conn = sqlite3.connect(DB)
    conn.execute("CREATE TABLE IF NOT EXISTS sku(sku TEXT PRIMARY KEY, seq INTEGER)")
    conn.execute("""CREATE TABLE IF NOT EXISTS dims(
        sku TEXT PRIMARY KEY, length REAL, width REAL, height REAL,
        unit TEXT, updated_at TEXT)""")
    return conn

def load_skus():
    with _conn() as c:
        return [r[0] for r in c.execute("SELECT sku FROM sku ORDER BY seq")]

def merge_skus(items):
    added, skipped = [], 0
    with _conn() as c:
        for value in items:
            value = str(value).strip()
            if not value:
                continue
            try:
                # 统一存大写，靠主键实现忽略大小写去重
                c.execute("INSERT INTO sku(sku, seq) VALUES (?, (SELECT IFNULL(MAX(seq),0)+1 FROM sku))",
                          (value.upper(),))
                added.append(value)
            except sqlite3.IntegrityError:
                skipped += 1
    return added, skipped

def get_all():
    with _conn() as c:
        rows = c.execute("SELECT sku,length,width,height,unit,updated_at FROM dims").fetchall()
    return {r[0]: {"length": r[1], "width": r[2], "height": r[3], "unit": r[4], "updated_at": r[5]} for r in rows}

def upsert(sku, length, width, height, unit):
    with _conn() as c:
        c.execute("INSERT OR REPLACE INTO dims VALUES (?,?,?,?,?,?)",
                  (sku, length, width, height, unit, datetime.now().strftime("%Y-%m-%d %H:%M:%S")))

def delete(sku):
    with _conn() as c:
        c.execute("DELETE FROM dims WHERE sku=?", (sku,))
```

换成 MySQL / PostgreSQL / 飞书多维表格同理：把 `storage.py` 里的读写换成对应驱动即可，`app.py` 不用改。

## 替换 SKU 清单

两种方式：

1. 页面顶部上传 Excel / CSV（推荐，随时追加，自动去重）
2. 直接改 `skus.csv`（只留一列 `sku`，首行表头）——**仅在 `data/skus.json` 不存在时才生效**，要重新播种得先删掉 `data/skus.json`

## 目录

```
sku-size-app/
├── app.py                     # 页面逻辑（上传 + 两个页签 + 弹窗）
├── storage.py                 # 存储层，换数据库只改这里
├── sku_import.py              # 上传文件解析（只读 A 列，首行按数据）
├── db_pg.py                   # PostgreSQL 连接模板（填 CONFIG 即可用）
├── skus.csv                   # 初始 SKU 清单（240 个，用于首次播种）
├── data/skus.json             # SKU 清单（运行后生成）
├── data/sku_dimensions.json   # 已填写尺寸（运行后生成）
├── requirements.txt
├── railway.json               # Railway 启动命令 / 重启策略
├── .python-version            # 固定 Python 3.12
├── .gitignore
└── .streamlit/config.toml     # 主题色 / headless
```

## 接入 PostgreSQL 数据库（已给模板 `db_pg.py`）

`db_pg.py` 是一个可直接填写的模板：内置建表、写入、读取、删除，以及 SKU 清单的合并去重，
函数签名和 `storage.py` 完全一致，切换只改一行 import。

### 1. 填连接信息

编辑 `db_pg.py` 顶部：

```python
CONFIG = {
    "host": "gateway01.ap-southeast-1.prod.aws.tidbcloud.com",
    "port": 4000,          # PostgreSQL 默认 5432，TiDB Cloud 常见 4000
    "dbname": "test",
    "user": "xxxxxxxx.root",
    "password": "********",
    "sslmode": "require",  # 云库一般强制 TLS；本地开发可 disable
}
```

不想把密码写进代码，就留空 CONFIG、改用环境变量（Railway 里配 Variables 更合适）：
`PGHOST` / `PGPORT` / `PGDATABASE` / `PGUSER` / `PGPASSWORD` / `PGSSLMODE`。

### 2. 自检

```bash
python db_pg.py
```

会依次建表 → 写入一条测试行 → 读回 → 删除，打印「连接与表结构正常 ✅」即可。

### 3. 表结构（脚本自动创建，也可手动执行）

```sql
CREATE TABLE IF NOT EXISTS "SKU单PCS规格" (
    sku        TEXT PRIMARY KEY,
    length     NUMERIC(10,2) NOT NULL,
    width      NUMERIC(10,2) NOT NULL,
    height     NUMERIC(10,2) NOT NULL,
    unit       VARCHAR(8)   NOT NULL DEFAULT 'cm',
    updated_at TIMESTAMPTZ  NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS "SKU清单" (
    sku        TEXT PRIMARY KEY,
    seq        BIGSERIAL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
```

写入用的是 `INSERT ... ON CONFLICT (sku) DO UPDATE`，同一个 SKU 重复填会覆盖旧值，不会报主键冲突。

### 4. 搬到数据库

- 页面切换：把 `app.py` 里 `import storage` 改成 `import db_pg as storage`（其余代码不动）
- 一次性迁移本机已有数据：`python db_pg.py --from-local`（把 `data/skus.json`、`data/sku_dimensions.json` 写进库）

### 5. 两个坑

- 表名是中文，**查询时必须加双引号**：`SELECT * FROM "SKU单PCS规格";`，不加会报 `relation does not exist`
- `psycopg` 只走 PostgreSQL 协议。如果报 `invalid response` / 握手失败，说明你连的其实是 **MySQL 协议的 TiDB**（默认 4000 端口），需要换 `pymysql`：表名改反引号、`ON CONFLICT` 换 `ON DUPLICATE KEY UPDATE`

## 部署到 Railway

项目里已经放好三个部署文件：

| 文件 | 作用 |
| --- | --- |
| `railway.json` | 指定启动命令 `streamlit run app.py --server.port $PORT --server.address 0.0.0.0 --server.headless true`，失败自动重启 |
| `.python-version` | 固定 Python 3.12 |
| `.gitignore` | 排除 `.venv`、`__pycache__`、`data/*.json` |

### 方式一：GitHub 自动部署（推荐）

1. 把 `sku-size-app` 推到 GitHub 仓库（`data/*.json` 已被忽略，首次启动会用 `skus.csv` 播种 240 个 SKU）
2. Railway → **New Project** → **Deploy from GitHub repo** → 选这个仓库
3. 构建完成后，进服务 → **Settings → Networking → Generate Domain** 拿到公网地址
4. 手机打开这个地址即可使用

### 方式二：本地 CLI 直传（不用 GitHub）

```bash
npm i -g @railway/cli
railway login
railway init
railway up
```

### ⚠️ 必做：挂 Volume，否则数据会丢

Railway 容器的文件系统是**临时**的，每次重新部署或重启都会回到初始状态，`data/skus.json`、`data/sku_dimensions.json` 会一起消失。

进服务 → **Volumes → Add Volume**，Mount Path 填：

```
/app/data
```

挂上之后，上传的 SKU 清单和已填尺寸都会持久化。注意首次挂载时卷是空的，应用会自动用 `skus.csv` 重新播种，不会报错。

### 其他注意点

- **端口**：Railway 用环境变量 `$PORT` 注入，`railway.json` 已处理，不要在代码里写死 8501；Settings 里的 Target Port 留空即可
- **只能单实例**：JSON 文件存储不支持多副本并发写，Replicas 保持 1；要横向扩容必须先换数据库（改 `storage.py`）
- **区域**：新建项目时选 Singapore，国内手机访问延迟更低
- **HTTPS**：Railway 域名自带 HTTPS，Streamlit 直接可用，不需要额外配置

### 常见报错

| 现象 | 原因 |
| --- | --- |
| Deploy failed | 看 Deploy Logs，多为依赖安装失败；确认 `requirements.txt` 在仓库根目录 |
| 502 / Application failed to respond | 启动命令没带 `$PORT`，或端口与 Target Port 不一致 |
| 页面能开但重启后数据清空 | 没挂 Volume（见上） |
| 上传 `.xls` 报错 | 依赖 `xlrd` 未装，或文件另存为 `.xlsx` |

## 说明

- 弹窗使用 `st.dialog`，需要 Streamlit ≥ 1.50（requirements 已指定）
- 长宽高必须大于 0 才能保存，单位可选 cm / mm / inch，体积统一折算为 cm³
- `.xls` 老格式依赖 `xlrd`（已写进 requirements）；读不出来时把文件另存为 `.xlsx` 即可
