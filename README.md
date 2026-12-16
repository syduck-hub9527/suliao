# 塑胶原料进货价格查询系统

供采购人员在电脑或手机上查找塑胶原料、核对每公斤进货价并维护货品。第一次打开正式系统时，目录应已有来自《塑胶原料价目表.xlsx》的 **105 项货品**。后续新增、调价、更名和删除都在系统里完成。

**当前交付阶段：可运行首版。** 本分支已包含 Python 服务（`app/`、`wsgi.py`）、原生前端（`templates/`、`static/`）、部署文件（`deploy/`）、示例数据包（`seeds/seed.example.json`）与验收测试（`tests/`）。正式 105 项数据包按 6.3 节私下提供，不进入公开仓库。

**运行形态约束：不使用容器。** 应用直接以 Python 虚拟环境 + systemd 常驻在 Ubuntu 主机上，由宿主机 Nginx 终止 HTTPS。部署不安装 Docker、不安装 Node.js、不引入 Redis、PostgreSQL 或消息队列。

## 0. 目标硬件与前后端开发语言

### 0.1 目标主机

| 项 | 实测规格 | 对本项目的影响 |
| --- | --- | --- |
| CPU | 2 核 | WSGI 单进程多线程足够，不做多 worker 并行 |
| 内存 | 2 GiB（部署前已用约 0.68 GiB） | 常驻服务必须控制在 200 MiB 内，禁用重型运行时 |
| 系统盘 | 40 GiB（部署前已用约 5 GiB） | 代码、虚拟环境、数据库、备份合计不超过 1 GiB |
| 峰值带宽 | 200 Mbps | 页面与接口均为文字，无图片带宽压力 |
| 操作系统 | Ubuntu（22.04 LTS 或 24.04 LTS） | 使用发行版自带的 python3.12、nginx、sqlite3 包 |

### 0.2 后端开发语言

| 项 | 选型 |
| --- | --- |
| 语言 | **Python 3.12**（CPython，发行版自带） |
| Web 框架 | **Flask 3.x**（Jinja2 模板 + 路由） |
| WSGI 服务器 | **waitress**（纯 Python，单进程多线程，常驻内存低于 gunicorn 多 worker） |
| 数据库 | **SQLite 3**，通过标准库 `sqlite3` 直连，不引入 ORM |
| 拼音检索 | `pypinyin`（纯 Python，无编译依赖） |
| 依赖总量 | 4 个包（Flask、waitress、pypinyin、itsdangerous 传递依赖），虚拟环境约 60–90 MiB |

后端不写 TypeScript、不写 Go、不写 Java，也不提供独立的 Node 服务。

### 0.3 前端开发语言

| 项 | 选型 |
| --- | --- |
| 标记 | **HTML5**，由 Jinja2 在服务端渲染首屏 |
| 样式 | **CSS3** 原生手写，单文件 `app.css`，不使用 Tailwind、Sass、PostCSS 等编译链 |
| 脚本 | **JavaScript（ES2020）原生浏览器 API**：`fetch`、`URLSearchParams`、`Intl.NumberFormat`、`AbortController` |
| 框架 | 无。不使用 React、Vue、Svelte，因此不装 Node.js、不装 npm、无打包器、无 `node_modules` |
| 资源 | 无外部字体、无 CDN、无第三方脚本；首屏静态资源合计目标 < 100 KB |

前端只通过同源 JSON 接口与后端通信，页面刷新与接口调用共用同一套数据口径。金额格式化与单位展示在浏览器侧完成，业务校验以服务端为准。

**本系统为单用户自用，不含登录、会话与权限模型。** 打开页面即可查询和维护，访问控制交由网络层：云安全组限制来源 IP、或反向代理加 `allow`/`deny` 白名单。

### 0.4 本地运行（开发与验收）

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
python -m app.seed --source seeds/seed.example.json     # 写入示例数据（20 条）
python wsgi.py                                          # 打开 http://127.0.0.1:8000，无需登录
python -m unittest discover -s tests -v                 # 接口与检索测试
```

示例数据包只有 20 条，仅用于联调、演示与测试，价格均为示例值；正式数据包固定 105 条，导入时用 `--expect-count 105` 校验。

## 1. 初始数据从哪里来

已核对原始工作簿。工作表名为 **销售登记明细**，其中同时存放货品报价、库存及销售登记数据。按本项目约定，读取“价格（元/公斤）”作为初始进货价，统一使用人民币元/公斤。

| 原表位置 | 已核实的内容 | 系统处理方式 |
| --- | --- | --- |
| 第 1–2 行 | 标题和辅助信息 | 跳过 |
| 第 3 行 | 业务表头 | 核对 B3 为“品名”、C3 为“价格（元/公斤）” |
| A 列 | 原表序号，空白模板行也有序号 | 使用 B、C 两列判定有效货品，序号仅用于核对 |
| B4:B108 | 105 个非空品名 | 保留原有中文、字母、数字、括号和型号 |
| C4:C108 | 与品名逐行对应的 105 个价格 | 以十进制解析并校验精度 |
| 第 109–162 行 | 54 行模板，品名和价格均为空 | 跳过 |
| D 列及后续列 | 公库库存、数量、金额等 | 本系统只使用货品和报价字段 |

**价格类型是最容易漏数的地方。** 105 个价格单元格中，70 个是文本型数字，35 个是 Excel 数值。两种类型均能解析为有效价格，原表最多两位小数。若只读取数值型单元格，会遗漏 70 项。经过首尾空白、全半角和大小写归一化核对，本批次有 105 个不同品名。

### 一次性准备与首次启动

1. 开发交付时从指定工作表提取品名、价格和来源行号，生成首版初始化数据包。文本型价格先去除首尾空白，再用十进制数解析。遇到缺失、重复或格式异常时按源行号报告，便于回查。
2. 核对初始数据包恰有 **105 条**，逐条比较 B 列品名与 C 列价格。初始数据包随部署私下交付，公开仓库无需存放原始工作簿或逐项进货价。
3. 新数据库首次启动时，在同一个事务内建表、写入全部货品并登记初始化版本。任何一步失败都回滚，修复后可安全重试。
4. 后续启动只检查初始化版本。即使用户已主动删除所有货品，也应保留空目录。旧库若已有货品但缺少初始化标记，应先核对迁移状态，避免覆盖人工数据。

**运行期间没有 Excel 上传页面、导入按钮或导入 API。** 服务器完成初始化后，日常查询和维护只依赖数据库。

## 2. 如何查到一项货品

打开目录后直接输入关键词，结果显示原表品名和当前进货价。下列示例取自原表品名，仅用于说明检索行为。

| 输入或操作 | 预期结果 |
| --- | --- |
| `半透明` | 找到“ABS半透明增韧” |
| `ABS 增韧` | 同时匹配两个关键词，覆盖“ABS增韧剂”和“ABS半透明增韧” |
| `uv531` 或 `ＵＶ－５３１` | 都能定位原表中的“UV-531”，结果仍显示原始型号 |
| `chuweiji` 或 `cwj` | 以全拼或拼音首字母检索“除味剂” |
| 输入关键词 | 在命中结果中查看原表品名与当前进货价 |

搜索采用以下约定。

- **组合匹配。** 空格分词，各词均须命中，词的输入顺序不影响结果。中文品名支持局部匹配，字母忽略大小写；搜索索引兼容全半角、型号中的空格和常见连字符。归一化只作用于检索。
- **相关度。** 完整品名或完整型号优先，其次为品名前缀、普通包含匹配、拼音匹配。同分时按稳定的货品 ID 排序，翻页时维持顺序。
- **交互。** 输入停止片刻后刷新结果，较早发出的请求不可覆盖新查询。列表显示命中数，支持翻页、清除条件；按 `/` 聚焦搜索框。编辑文字时保留斜杠的正常输入行为。
- **默认视图与排序。** 空搜索展示全部货品，按**最近更新**排序（`updated_at` 降序，同刻按货品 ID 降序）。**一旦输入关键词，结果自动按相关度排序**（完整品名/型号优先，其次前缀、包含、拼音）。排序规则写死，页面上没有排序切换，接口的 `sort` 参数会被忽略。调整关键词后回到第一页。

## 3. 日常维护

| 操作 | 操作者看到的流程 | 保存规则 |
| --- | --- | --- |
| 新增货品 | 点击“新增货品”，填写品名和进货价 | 校验通过后分配独立 ID，并使新记录立即可检索 |
| 修改品名 | 在结果中打开编辑，修改名称并保存 | 保留 ID，同步更新文字、型号及拼音索引 |
| 调整价格 | 编辑目标货品，核对“元/公斤”后提交 | 更新当前报价及修改时间，立即反映到列表与价格显示 |
| 删除货品 | 点击“删除”，在确认框再次核对品名 | 取消时保留原记录；确认后从数据库和结果中移除 |
| 两人同时修改 | 后提交者收到版本冲突提示 | 要求重新加载当前记录后决定如何修改，保护先前已保存的内容 |

**字段约定。** 品名和进货价必填。品名去除首尾空白后不能为空；**同一商家下**规范化品名重复时提示编辑已有货品，不同商家之间可以同名。价格允许显式填写零，最多两位小数；空白、负值、非法字符或超出精度的输入必须提示原因。手机数字键盘在部分区域用逗号做小数点，`1,8` 按 1.80 接受、`1,000` 按 1000.00 接受；全角写法与欧式 `1.234,56` 同样兼容。**商家必选**：新增货品时必须从下拉框指定一张商家卡片，未选择时前端提示「请选择商家」、接口返回 `400`；编辑时不允许改回「未指定」。货品 ID 独立于名称、Excel 行号和页面顺序，改名后仍引用同一项货品。

## 4. 页面与视觉设计

前端参考 Apple 系统界面的排版、控件和反馈方式，采用中文界面。桌面端优先保证价格易扫读，移动端优先保证搜索和编辑按钮易点击。**配色与图标**采用淡蓝到淡紫的柔和渐变背景、半透明白色面板与靛蓝主色（`#4a58a0`）；图标为内联 SVG：顶栏书本、搜索放大镜、新增加号、列表行烧瓶/包装盒（奇偶交替紫、绿底色）、商家卡片店铺图标。

交互与动效遵循 Emil Kowalski 的 `emil-design-eng` / `apple-design` 规范：按钮按下立即 `scale(0.97)`（140ms 强 `ease-out`，不等释放）；弹窗保持居中、以 `scale(0.96) + opacity` 入场（180ms）；hover 效果只在 `(hover: hover) and (pointer: fine)` 下生效，避免触屏残留高亮；价格与时间统一 `tabular-nums`，秒数变化不抖动；`prefers-reduced-motion` 下保留透明度过渡、去掉位移与缩放。时间一律显示绝对时间（`YYYY-MM-DD HH:mm:ss`），不用“几天前”。

| 页面或状态 | 布局与交互 |
| --- | --- |
| 桌面目录 | 顶部搜索框和新增入口；列表为“品名 / 价（元/公斤） / 时间 / 操作”，价格与时间用等宽数字对齐 |
| 手机目录 | 每行两行：第一行品名与价格左右对齐，第二行「编辑 / 删除」按钮各占一半；时间在手机上隐藏，进编辑弹窗查看；长品名换行 |
| 商家卡片 | 搜索框上方「商家」区，标题旁的箭头可折叠/展开卡片网格并记住状态；点击卡片改名，卡片下方可删除；窄屏自动两列 |
| 编辑 | 桌面弹窗、窄屏表单；字段有明确标签，底部只读显示“添加时间 / 最近更新”；保存期间避免重复提交，失败时保留输入 |
| 删除确认 | 显示目标品名，取消和删除动作可区分；默认焦点放在取消按钮上 |
| 加载、空库、无匹配及故障 | 单独呈现各自状态；空库提供新增入口，无匹配提供清除条件，故障提供重试 |

使用系统字体栈（`-apple-system`、`PingFang SC`、`Noto Sans CJK` 等本机字体）、浅灰背景、白色内容面板、细分隔线和蓝色主操作。表单支持键盘操作、可见焦点和明确的文本反馈。单位、错误及删除后果通过文字表达，避免仅靠颜色区分。样式与脚本各为单个静态文件，由 Nginx 直接下发并启用缓存头，不经模板渲染。

## 5. Python 后端与持久化设计

首版采用 **Python 3.12 + Flask 3.x + waitress + SQLite**，运行在 /opt/suliao 的虚拟环境中，由 systemd 托管。浏览器与 Python 服务同源通信（Nginx 反向代理到 `127.0.0.1:8000`），面向单台服务器部署。

| 数据字段 | 用途 |
| --- | --- |
| `id` | 稳定的货品主键 |
| `name` | 展示与编辑使用的原始品名 |
| `name_key` | 规范化品名，与 `merchant_id` 组成唯一约束：同一商家内不重名，不同商家可同名 |
| `price_fen_per_kg` | 整数形式的“分/公斤”。界面以“元/公斤”展示 |
| `search_text` | 原名、规范化型号、全拼和首字母等检索内容 |
| `version` | 记录版本，编辑和删除时参与并发校验 |
| `created_at` | 首次入库时间，服务端以 UTC 保存；界面按设备本地时区显示到秒 |
| `updated_at` | 最近保存时间，服务端以 UTC 保存 |
| `merchant_id` | 关联的商家卡片 ID，**新增必填**；写入时校验该商家存在，编辑时不可清空 |
| `seed_version` | 在独立元数据表中记录一次性初始化版本 |

商家卡片单独一张表（`migrations/002_merchants.sql`），首次建表时预置三张卡片：

| 数据字段 | 用途 |
| --- | --- |
| `merchants.name` | 卡片名称，可随时修改；规范化后唯一，重名返回 `409` |
| `merchants.name_key` | 规范化名称，唯一约束 |
| `merchants.sort_order` | 卡片顺序，新增时追加到末尾 |
| `merchants.version` | 改名与删除的并发校验版本 |
| `merchants.created_at` / `updated_at` | 与货品一致，UTC 保存 |

金额输入以十进制转换成整数分。API 对外统一返回两位小数的价格字符串；排序、范围筛选和相等比较在整数列上执行。写操作使用参数化 SQL 和事务。修改时同时维护报价、检索文本、更新时间和版本号。首版数据规模很小，优先验证匹配准确度；数据增长后可根据实测增加全文索引。

**连接与内存基线。** 每个请求从同一进程的连接池取用连接，启动时统一设置：`journal_mode=WAL`、`synchronous=NORMAL`、`cache_size=-16000`（约 16 MiB 页缓存）、`mmap_size=0`、`busy_timeout=5000`。禁用 mmap 以免 2 GiB 机器上 RSS 随页面访问虚增。

### 建议接口契约

以下接口用于后续前后端联调。清单中没有文件上传接口。

| 方法 | 路径 | 作用 |
| --- | --- | --- |
| `GET` | `/api/products` | 接收 `q`、`page`、`per_page`，返回货品、命中总数及分页信息；无关键词按最近更新、有关键词按相关度，`sort` 参数被忽略 |
| `POST` | `/api/products` | 新增品名和进货价，返回货品 ID |
| `PUT` | `/api/products/{id}` | 按版本更新品名或价格 |
| `DELETE` | `/api/products/{id}` | 按版本删除指定货品 |
| `GET` | `/health` | 检查服务和数据库可用性 |
| `GET` | `/api/merchants` | 按 `sort_order` 返回全部商家卡片 |
| `POST` | `/api/merchants` | 新增卡片，名称必填、规范化后唯一 |
| `PUT` | `/api/merchants/{id}` | 按版本改名 |
| `DELETE` | `/api/merchants/{id}` | 按版本删除卡片 |

输入错误返回 `400` 并标记对应字段，不存在的货品返回 `404`。重复品名或版本冲突返回 `409`。系统不设登录，所有接口直接可访问；如需限制来源，在反向代理层做 IP 白名单。

列表与写入响应都带 `created_at`、`updated_at`，格式为 ISO 8601（UTC）。前端按设备本地时区渲染成 `YYYY-MM-DD HH:mm:ss`，精确到秒；**列表只显示一个时间**：改过的货品显示最近更新时间，没改过的显示添加时间，鼠标悬停可看到完整的「添加于 / 最近更新」。编辑弹窗仍分别列出“添加时间”和“最近更新”。

## 6. 自有服务器部署方案（不使用容器）

**适用阶段：部署可运行首版。** 本分支已包含 `requirements.txt`、`wsgi.py` 入口、`deploy/suliao.service`、`deploy/nginx-suliao.conf`、`.env.example`、`deploy/backup.sh` 与 `deploy/suliao-backup.cron`，按 6.3 顺序执行即可上线。正式 105 项数据包仍需私下提供。

### 6.1 为什么不用 Docker

| 对比项 | 容器方案 | 本机方案 |
| --- | --- | --- |
| 常驻内存 | dockerd + containerd 约 100–150 MiB | 0 |
| 磁盘 | 镜像层与构建缓存常占 1 GiB 以上 | 虚拟环境 60–90 MiB |
| 启动 | 依赖容器引擎先就绪 | systemd 直接拉起，秒级 |
| 单服务单机 | 无隔离收益 | 无额外复杂度 |

2 核 2 GiB 的机器上，容器引擎的开销已接近应用本身的十倍，因此不引入容器。也不需要 Kubernetes、Compose 或独立数据库进程。

### 6.2 组件与资源预算

| 组件 | 安装方式 | 常驻内存 | 磁盘 |
| --- | --- | --- | --- |
| Python 3.12 + venv | `apt install python3.12 python3.12-venv` | — | 约 40 MiB |
| Flask / waitress 应用 | `pip install -r requirements.txt` | 70–110 MiB | 约 30 MiB |
| SQLite 数据库 | 标准库 + `sqlite3` 命令行 | ≤ 16 MiB 页缓存 | < 5 MiB |
| Nginx（单 worker） | `apt install nginx` | 8–15 MiB | 约 5 MiB |
| systemd + journald | 系统自带，`SystemMaxUse=100M` | — | ≤ 100 MiB 日志 |

合计常驻 < 200 MiB、磁盘占用 < 1 GiB，在 2 GiB / 40 GiB 上留足余量。不安装 Node.js、Docker、Redis、PostgreSQL。

### 6.3 首次上线顺序

1. 安装系统依赖并建立专用用户与目录。

   ```bash
   sudo apt update
   sudo apt install -y python3.12 python3.12-venv nginx sqlite3 certbot python3-certbot-nginx
   sudo useradd --system --home /opt/suliao --shell /usr/sbin/nologin suliao
   sudo mkdir -p /opt/suliao/app /var/lib/suliao /var/backups/suliao
   sudo chown -R suliao:suliao /opt/suliao /var/lib/suliao /var/backups/suliao
   ```

2. 取出可运行版本，记录提交号，建立虚拟环境并安装依赖。

   ```bash
   sudo -u suliao git clone [REPO_URL] /opt/suliao/app
   git -C /opt/suliao/app rev-parse HEAD
   sudo -u suliao python3.12 -m venv /opt/suliao/venv
   sudo -u suliao /opt/suliao/venv/bin/pip install -r /opt/suliao/app/requirements.txt
   ```

3. 写入环境文件。系统不需要密码或会话密钥，只需指定数据库路径；权限 600，归 `suliao` 用户。

   ```bash
   sudo -u suliao sh -c 'umask 077; printf "SULIAO_DB=/var/lib/suliao/suliao.sqlite3\n" > /opt/suliao/app/.env'
   ```

4. 放置私有初始化数据包并首次建库，确认 105 条入库。

   ```bash
   sudo -u suliao /opt/suliao/venv/bin/python -m app.seed --source /opt/suliao/seed.json --expect-count 105
   sudo -u suliao sqlite3 /var/lib/suliao/suliao.sqlite3 "select count(*) from products;"
   ```

5. 写入 systemd 单元 `/etc/systemd/system/suliao.service`（仓库中的 `deploy/suliao.service` 即为此文件，可直接复制），限制内存上限并禁止提权。

   ```ini
   [Unit]
   Description=Suliao price service
   After=network.target

   [Service]
   User=suliao
   Group=suliao
   WorkingDirectory=/opt/suliao/app
   EnvironmentFile=/opt/suliao/app/.env
   ExecStart=/opt/suliao/venv/bin/waitress-serve --host=127.0.0.1 --port=8000 --threads=4 wsgi:app
   Restart=always
   RestartSec=3
   MemoryMax=256M
   NoNewPrivileges=true
   PrivateTmp=true
   ProtectSystem=strict
   ProtectHome=true
   ReadWritePaths=/var/lib/suliao

   [Install]
   WantedBy=multi-user.target
   ```

   ```bash
   sudo systemctl daemon-reload
   sudo systemctl enable --now suliao
   curl -fsS http://127.0.0.1:8000/health
   ```

6. 配置 Nginx 反向代理与 HTTPS（站点配置见 `deploy/nginx-suliao.conf`）。应用端口只绑回环，公网仅开放 80/443。

   ```nginx
   server {
       listen 80;
       server_name [DOMAIN];

       location /static/ {
           alias /opt/suliao/app/static/;
           expires 7d;
           add_header Cache-Control "public";
       }

       location / {
           proxy_pass http://127.0.0.1:8000;
           proxy_set_header Host $host;
           proxy_set_header X-Real-IP $remote_addr;
           proxy_set_header X-Forwarded-Proto $scheme;
           proxy_read_timeout 30s;
           client_max_body_size 1m;
       }
   }
   ```

   ```bash
   sudo ln -s /etc/nginx/sites-available/suliao /etc/nginx/sites-enabled/suliao
   sudo nginx -t && sudo systemctl reload nginx
   sudo certbot --nginx -d [DOMAIN]
   ```

7. 限制日志占用，避免 40 GiB 盘被日志吃掉。

   ```bash
   sudo sed -i 's/^#\?SystemMaxUse=.*/SystemMaxUse=100M/' /etc/systemd/journald.conf
   sudo systemctl restart systemd-journald
   ```

8. 核对验收：打开首页确认目录 **105 项**；从原表开头、中间、末尾各取一项，分别抽查文本型与数值型报价；手机与桌面各完成一次搜索和取消编辑，再开放给采购人员。

### 6.4 更新、备份与恢复

- **更新。** 先备份数据库并记下当前提交号。`git fetch && git checkout [COMMIT]` → `pip install -r requirements.txt` → 执行迁移脚本（无框架迁移工具，使用带版本号的 SQL 脚本）→ `systemctl restart suliao` → `curl -fsS http://127.0.0.1:8000/health`。失败时切回上一提交号并恢复备份。
- **备份。** 用 SQLite 在线备份接口生成一致快照，不使用 `cp`：库开启 WAL 时直接复制主文件会遗漏最新事务。

  ```bash
  sqlite3 /var/lib/suliao/suliao.sqlite3 ".backup '/var/backups/suliao/$(date +%F).sqlite3'"
  find /var/backups/suliao -name '*.sqlite3' -mtime +7 -delete
  ```

  仓库中的 `deploy/backup.sh` 已封装上述两步并带 `integrity_check`，`deploy/suliao-backup.cron` 为 cron.d 样例：复制到 `/etc/cron.d/suliao-backup` 后每日 03:00 以 `suliao` 用户执行；快照保留 7 天，占用不超过 50 MiB。
- **恢复。** 在临时目录恢复快照并校验 `PRAGMA integrity_check`、记录数和最近修改的报价，确认后在维护窗口内替换 `/var/lib/suliao/suliao.sqlite3` 并重启服务。
- **排查。** 服务起不来先看 `journalctl -u suliao -n 100 --no-pager`；重启后价格还原，检查 `EnvironmentFile` 里的数据库路径与挂载；只有部分初始货品，检查文本型报价解析；能按品名查到但价格排序异常，检查价格列是否为整数分。内存告警时先看 `systemctl status suliao` 的 Memory 峰值与 Nginx `access.log` 是否被扫描流量打满。

## 7. 交付验收

| 编号 | 验证步骤 | 通过条件 |
| --- | --- | --- |
| 01 | 用全新数据库启动，与原表逐行核对 | 105 项全部入库，70 个文本价格及 35 个数值价格均正确；54 个空白模板行未生成货品 |
| 02 | 修改一项报价、删除另一项，然后重启 | 新价格保留，已删除的货品仍不存在，初始数据未再次写入 |
| 03 | 在测试库删除全部货品后重启 | 目录保持为空，可正常新增 |
| 04 | 使用 `UV-531`、`uv531`、全角型号和中文片段搜索 | 均能命中对应记录，并保留原表显示名称 |
| 05 | 用组合关键词、全拼和首字母分别搜索 | 符合条件的结果可找到，无关项不因单个词命中而混入组合查询 |
| 06 | 无关键词与有关键词各查一次，再翻页 | 无关键词按 `updated_at` 降序（同刻按 ID 降序）；有关键词按相关度，每页结果保持稳定 |
| 07 | 提交空品名、空报价、负数、超过两位小数及重复品名 | 提示具体错误，数据库保留原有效记录 |
| 08 | 新增、改名、调价，再取消和确认删除 | 各次保存后均能查到最新结果，取消删除不改变数据 |
| 09 | 两个会话编辑同一货品 | 后提交的旧版本收到冲突提示，不覆盖先提交的修改 |
| 10 | 直接访问首页与 API；访问 `/login` | 无需登录即可查询与维护；`/login` 302 跳回首页，旧书签不会打不开 |
| 11 | 在手机和键盘操作场景完成查询与编辑 | 单位清楚、价格易读、按钮可达、错误信息可见 |
| 12 | 审查页面入口与 API 路由；从备份恢复测试库 | 无 Excel 导入功能；恢复后能查到备份时的货品及报价 |
| 13 | 在未安装 Docker 的主机执行完整部署流程 | 无 docker、dockerd、containerd 进程，部署、重启、更新均成功 |
| 14 | 空闲 1 小时后查看资源占用 | `suliao` 进程 RSS < 200 MiB，无持续增长；磁盘增量 < 1 GiB |
| 15 | 执行 `systemctl kill -s KILL suliao` | 10 秒内自动拉起，`/health` 恢复 ok，数据无丢失 |
| 16 | 查看前端资源与第三方请求 | 静态资源合计 < 100 KB，无 CDN、无外部字体、无第三方脚本请求 |
| 17 | 新增一项货品后查看列表与编辑弹窗 | 新增时列表显示添加时间；改价后列表只显示修改后的时间；编辑弹窗里“添加时间”不变、“最近更新”变化 |
| 18 | 新增、改名、删除商家卡片 | 卡片即时刷新且保留顺序；重名提示 `409`；重启服务或多设备访问后卡片仍在 |
| 19 | 新增货品时不选商家直接保存 | 前端提示「请选择商家」，接口返回 `400`；选定商家后保存成功，列表显示商家标签 |
| 20 | 两个商家各建一条同名货品，再在同一商家重复建 | 两条都保存成功并用标签区分；同商家重复建返回 `409 该商家下已存在同名货品` |

首版交付的判定点是：首次部署得到原表的 105 项报价，采购人员能快速查准价格，日常维护的结果经重启和备份恢复仍可核对，且整套服务在 2 核 2 GiB 主机上常驻内存低于 200 MiB。


## 8. 商家卡片

货品目录的搜索框上方用卡片表示商家，首次建库预置「商家 1 / 商家 2 / 商家 3」三张，名称可随时修改。

| 操作 | 方式 |
|---|---|
| 新增 | 点「新增商家」→ 输入名称 → 保存，卡片追加到末尾 |
| 改名 | 点卡片（或卡片里的「点击改名」）→ 修改名称 → 保存；卡片 ID 与顺序不变 |
| 删除 | 卡片下方「删除」→ 在确认框核对名称后确认 |
| 并发 | 两个页面同时改同一张卡片，后提交者收到「卡片已被修改」，列表自动刷新后再改 |

名称按规范化结果唯一：`商家 1` 与 `商家1` 视为同名，重复时返回 `409 duplicate_name`；空白名称返回 `400`。**删除仍有货品的商家会被拒绝**（`409 merchant_in_use`），先把货品改到其他商家或删除，再删卡片。卡片保存在 `merchants` 表，随数据库一起备份与恢复（`deploy/backup.sh` 与每日 cron 均覆盖）。

**与货品的关联。** 新增/编辑货品时，编辑弹窗里有「商家」下拉框（标签带红色 `*`），列出全部卡片；新增未选择时前端直接拦截并提示「请选择商家」，接口返回 `400`，编辑时也不允许改回「未指定商家」。保存后列表在品名右侧显示商家标签。**不同商家可以存在同名货品**，重复检查只在同一商家内进行。卡片改名后，货品列表与下拉框会一起刷新（`merchants:changed` 事件），不需要手动改货品。
