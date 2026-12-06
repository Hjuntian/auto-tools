# Ozon 全自动选品-本地化-修图-定价-上架客户端开发文档

> 文件路径：`docs/ozon-automation-pipeline.md`  
> 版本：v3.0（全自动闭环 · 插件化高灵活架构版）  
> 最终交付物：Windows 10/11 桌面安装包（`OzonHelper_Setup.exe`）+ 可热分发的业务策略包（`*.ozonprofile`）  
> 核心目标：**尽可能自动**（打通脏数据清洗、俄语本地化、修图质检、图床公网直链、文件夹监听全闭环，默认零人工干预）；**尽可能灵活**（流水线步骤可插拔、AI 模型/图床协议通用化、多物流自动比价、双利润口径切换、改规则免重装客户端）。

---

## 1. 架构审视：为什么要升级到 v3.0？

在真实跨境铺货场景下，半吊子的自动化会在以下 5 个地方卡死，导致工具沦为摆设。v3.0 针对性地在架构层一次性解决：

| 真实落地痛点（反例） | v3.0 自动化与灵活性解法 |
| --- | --- |
| **痛点 1：1688 导出表全是脏数据與缺省值**<br>价格写 `"¥22.5-39.0"`、重量写 `"约0.4kg"` 或干脆没写重量，传统脚本一跑一半报错待人工补填。 | **脏数据自适应清洗 + AI 重量兜底估算**：正则自动拆解区间价（可配取最高价保守核算）、单位自动换算；缺失重量时可调用轻量文本模型按品类常识估算并乘安全冗余系数（如 `×1.25`），不断流。 |
| **痛点 2：关键词死板误杀 & 漏杀**<br>黑名单词 `"刀"` 把 `"剃须刀架（不含刀头）"` 误杀；而 `"USB 暖手宝"` 没写 `"锂电池"` 却漏网违规。 | **白名单豁免 + 单次轻量 LLM 多合一增强**：支持正则与豁免词（如含 `收纳盒|支架|不含` 豁免）；通过初筛后，用**同一次**极低成本文本 API 调用同时完成：**① 语义合规复核 + ② 俄语标题翻译去牛皮癣 + ③ 动态生成贴合品类的场景图 Prompt**。 |
| **痛点 3：本地图片传不上 Ozon**<br>Ozon 的 `.xlsx` 模板与 API 均要求填**公网可访问图片 URL**，只生成本地 `.jpg` 等于留了一半手工活给运营。 | **内置 S3 通用图床自动上传器**：兼容火山引擎 TOS、阿里云 OSS、腾讯云 COS、Cloudflare R2 等任意 S3 协议存储；修图质检通过后自动上传并把 `https://` 直链回填到导出表与 API。 |
| **痛点 4：定价公式单一，换个说法就全军覆没**<br>卖家说的“50% 利润”常指成本回报率（ROI），按售价净利率算会全部无解；且真实跨境有多条物流线比价与体积重。 | **双利润口径 + 多物流渠道自动择优引擎**：一键切换 `售价净利率` / `成本利润率(ROI)` + `最低单件保底利润`；内置多物流渠道（轻小件/标准件/大件、实重 vs 体积重），系统为每个 SKU 自动挑出**合规且最便宜**的渠道。 |
| **痛点 5：改个模板、换个 AI 模型就要重发安装包**<br>Ozon 不同类目 `.xlsx` 表头不同；未来可能从豆包切到 Flux / OpenAI / DeepSeek。 | **Provider 插件化 + `.ozonprofile` 热配置包**：文本接口统一走 OpenAI-Compatible 协议，图像与图床走标准 Adapter；Ozon 模板自动嗅探表头并存为类目预设；所有业务规则可导出为几 KB 的 `.ozonprofile` 文件，拖入软件即刻生效，**免重新编译打包 `.exe`**。 |

---

## 1.5 甲方选品需求基准与类目防坑拆解（默认预装策略）

客户端出厂默认预装甲方确认的选品策略（`presets/client_default.ozonprofile.json`），安装后无需手动配置即可按此标准执行：

### 1.5.1 甲方明确需求基线

- **目标类目（共 7 类）**：`积木`、`装饰品`、`户外`、`家居`、`模型`、`树脂品`、`工艺品`
- **货源时效**：1688 **最新上架**产品（采集/筛选按“新品/最新上架”排序，并支持按上架天数阈值如 `max_listed_days = 60` 二次校验）
- **采购成本**：`20 ~ 200 元`（人民币）
- **物理红线**：包装单边尺寸 `≤ 2 米（200 cm）`、含包装重量 `≤ 10 kg（10000 g）`
- **一票否决禁售项**：
  - 插电 / 带电产品；
  - 化妆品；
  - 带液体的产品；
  - 适用年龄 3 岁以下的产品；
  - 零食 / 食品；
  - 种子、化肥等农资动植物产品；
  - **一切需要额外认证/资质（如强制 EAC 儿童玩具/医疗/个人防护等）的产品**。

### 1.5.2 七大目标类目的“隐性暗雷”自动拦截策略

针对甲方所选的 7 个具体类目，单纯靠字面关键词会漏掉大量违规组合，引擎内置以下针对性防护：

| 目标类目 | 极易混入的隐性违规点（系统自动硬拦截） | 灵活保活处理（防误杀） |
| --- | --- | --- |
| **积木 / 模型** | 1. **隐性带液体**：模型胶水、上色颜料、漆料套装；<br>2. **隐性带电**：带 LED 灯光组、纽扣电池盒的发光积木；<br>3. **资质与年龄红线**：`0-3岁`/`婴幼`/`大颗粒早教`/`强磁磁力片`（触发俄罗斯 TR CU 008 儿童玩具强制 EAC 认证）；<br>4. **IP 侵权高危**：乐高/LEGO、迪士尼、漫威、高达、宝可梦、泡泡玛特等。 | 不能把“积木”一刀切按“儿童玩具”杀掉；LLM 生成俄语标题时自动定位于 **“14+ 成人收藏拼装模型 / 创意桌面摆件（Сувенирная модель 14+）”**，规避低龄玩具资质分类。 |
| **树脂品 / 工艺品 / 装饰品** | 1. **隐性液体**：水晶球/流沙摆件（内含水或防冻液）、无火香薰精油、沙漏液体；<br>2. **隐性带电**：内置纽扣电池的发光树脂微景观、插电流水招财摆件。 | 树脂与易碎工艺品允许在定价模块自动叠加 `fragile_packaging_cny`（如额外 +4 元保丽龙/泡沫加固费），防跨境破损亏损。 |
| **户外** | 1. **农资检疫红线**：草坪/花卉**种子**、园艺**化肥**、营养液、生根粉、泥炭土、杀虫驱蚊液；<br>2. **危险品与资质品**：丁烷气罐、防风打火机、镁棒、户外管制刀具/弓弩、充电露营灯/太阳能储能灯、攀岩头盔/安全绳（需 PPE 防护资质）。 | 保留纯物理无资质风险品：如户外折叠桌椅、帐篷支架/地钉、野餐垫、园艺塑料花盆/铁艺花架（自动豁免“花草/园艺”关联误杀）。 |
| **家居** | 插电小家电（`220V`/`USB加热`/`充电款`）、厨房清洁剂/除霉啫喱/洗衣凝珠（液体膏体）、婴幼儿餐具。 | 收纳盒、挂钩、置物架、布艺软装等免检品类正常放行；如 `"剃须刀置物架（不含刀）"`、`"吹风机支架"` 通过白名单豁免词正常保留。 |

### 1.5.3 甲方修图与图片俄文化硬性规范（及防乱码工程方案）

- **甲方明确要求**：
  1. 每个上架商品**必须包含尺寸图**（主图 + 场景图 + 尺寸规格图 + 可选关键细节图）；
  2. 带中文的原图需智能甄别：**不重要的中文**（促销牛皮癣、工厂水印、装饰口号）直接抹除；**重要的中文**（尺寸标注、克重、积木颗粒数、配件清单、关键材质规格）准确翻译成俄文保留。
- **关键工程防翻车机制（严禁让生图模型直接手写西里尔字母）**：
  - **已知局限**：扩散类图像编辑模型（SeedEdit / Seedream 等）擅长换背景与局部去字（Inpaint），但直接在图上生成俄语西里尔字母极易出现**拼写乱码**，且容易**篡改原图尺寸数字**（如把 `25cm` 画成 `28cm` 导致售后退货罚款）。
  - **确定性混合管线**：**视觉/OCR 文本分流（`drop` vs `translate`） ──► AI 擦除原中文还原底图 ──► 本地 `Pillow` 调用内置免费商用西里尔字体（`Montserrat` / `PT Sans`）原位精准渲染俄文与锁定数字 ──► 原图缺尺寸图时自动用白底主图 + 长宽高数据合成俄文规格卡**。

---

## 2. 总体架构：可编排流水线（Pluggable DAG Pipeline）

### 2.1 九段式可插拔流水线（每一步均可独立启停与配置）

```text
[Stage 0: 1688 新品选品入口（双轨并行，任选其一）]
  ├── 轨道 A：内置 7 大类目×20~200元×最新上架 筛选导航 + 已登录浏览器辅助提取 / 插件导出监听
  └── 轨道 B：直接拖入任意 1688 导出 CSV / XLSX 表格
        │
        ▼
Stage 1: Smart Importer & Dirty-Data Cleaner (智能表头嗅探 + 区间价/单位清洗 + 上架时效校验)
        │
        ▼
Stage 2: Rule Filter Engine (区间硬过滤 + 黑名单正则 + 白名单豁免词)
        │  └─► 硬违规直接淘汰 (rejected)
        ▼
Stage 3: Multi-Carrier Pricing Engine [前置算账，淘汰亏本品，省后续 API 钱]
        │  (多物流渠道实重/体积重自动比价择优 + 净利率/ROI 双模式反推售价)
        │  └─► 算不过账直接淘汰 (pricing_fail)
        ▼
Stage 4: LLM Enricher [可选开关，单次请求三合一，极低成本]
        │  (① 语义级合规复检  ② 清洗中文并生成地道俄语标题  ③ 生成品类专属场景图 Prompt)
        │  └─► 语义高危自动淘汰或降级标黄
        ▼
Stage 5: Hybrid Image Suite & Auto-QC [必产：白底主图 + 场景图 + 俄文尺寸图 + 译制细节图]
        │  ├── 白底图 & 场景图：豆包 SeedEdit/Seedream 无字生成
        │  ├── 带字副图：视觉识别分流 [次要中文直接擦除 / 重要规格擦中文后用 Pillow 印精准俄文]
        │  ├── 尺寸图 100% 保底：原尺寸图局部译制，或无原图时自动合成俄文尺寸规格卡
        │  └── 本地像素级自动质检（含中文残留检测）──► 失败自动重试1次
        ▼
Stage 6: Cloud Image Uploader [可选开关，S3 兼容协议]
        │  (质检通过图片自动上传 OSS/TOS/COS/R2 ──► 生成公网 HTTPS URL)
        │
        ▼
Stage 7: Auto-Decision Gate (自动放行决策门)
        │  ├── [极速无人模式 / 监听目录模式]：自动踢除红黄异常项，直接进入 Stage 8
        │  └── [标准模式]：正常项默认全选(Opt-out)，异常项置顶标红，扫一眼点导出进入 Stage 8
        ▼
Stage 8: Multi-Target Exporter (多目标交付)
        ├── 目标 A：自适应填充 Ozon 类目 .xlsx 模板 + 运行复盘报表
        └── 目标 B：Ozon 官方 Seller API 直接推送建品（含回执追踪）
```

### 2.2 核心抽象接口（保证极致灵活，换服务不改核心代码）

在 `app/core/providers/` 下定义 4 个轻量 `Protocol` 接口，所有外部依赖全部插件化：

1. **`LLMProvider`（文本与语义增强）**
   - 默认实现：`OpenAICompatibleLLM`（填 `base_url` + `api_key` + `model` 即可无缝切换火山引擎方舟豆包文本模型、DeepSeek、通义千问、OpenAI 等）。
   - 内置 `RuleOnlyFallback`：不配文本 Key 时自动退化为纯规则模式，流水线照常运行。
2. **`ImageProvider`（图像编辑与生成）**
   - 内置实现：`VolcArkImageProvider`（豆包 SeedEdit / Seedream）、`OpenAICompatibleImageProvider`（兼容通用生图网关）、`MockImageProvider`（离线零成本联调）。
3. **`StorageProvider`（公网图床）**
   - 内置实现：`S3CompatibleStorage`（基于 `boto3` 或轻量签名，一套代码通吃火山 TOS、阿里 OSS、腾讯 COS、Cloudflare R2、MinIO）、`LocalOnlyStorage`（仅保留本地路径）。
4. **`TemplateMapper`（表格输入与导出映射）**
   - 输入端与导出端均支持**自动表头语义匹配 + 用户自定义映射预设（Preset）**，彻底告别写死行号与列名。

---

## 3. 核心业务引擎深度设计

### 3.1 智能导入与脏数据自愈（`core/importer.py`）

1. **格式与编码自适应**：自动识别 `.csv`（`utf-8-sig` / `utf-8` / `gb18030`）与 `.xlsx`（自动定位首个非空数据表头行）。
2. **表头模糊识别**：内置中英俄常见同义词词典（如 `采购价`/`拿货价`/`单价`/`price`/`批发价` → `cost_cny`），匹配度低于阈值时仅在首次导入该格式时让用户下拉绑定一次，并自动保存为“输入模板记忆”。
3. **脏字段自动归一化**：
   - **价格清洗**：`"¥25.80 - 39.00元"` → 按策略提取数值（配置项 `price_range_policy`: `"max"` 默认取最高价防亏本 | `"min"` | `"avg"`）；
   - **重量清洗**：`"0.45kg"` → `450.0`，`"约320克"` → `320.0`；
   - **尺寸清洗**：`"25*18*12cm"` 或 `"25x18x12"` → 自动拆分为 `length_cm=25, width_cm=18, height_cm=12`；
   - **图片列表清洗**：支持JSON数组字符串、`|`/`,`/换行分隔的多图链接提取，自动补全 `//cbu01.alicdn.com/...` 缺失的 `https:` 协议头。
4. **缺省重量智能兜底（可选开启 `auto_estimate_missing_weight`）**：
   - 若原表无重量且开启了 LLM 增强，让轻量模型根据标题和尺寸给出预估克重并乘以安全系数 `weight_safety_factor`（默认 `1.25`），同时给商品打上 `estimated_weight` 提示标签，避免整批数据卡死。

### 3.2 三级合规过滤引擎（`core/filter_engine.py`）

避免简单子串匹配造成的大量误杀与漏杀：

1. **硬数值边界**：进货价区间（如 `20–200` 元）、最大允许重量、最大单边长、三边之和上限。
2. **带豁免机制的关键词/正则引擎**：
   - **硬黑名单（`reject_patterns`）**：支持普通词与正则表达式（如 `3岁以下|婴幼儿|强磁|巴克球|锂电|充电宝|化妆品|食品|保健品|医疗器械|刀具|液体|粉末`）；
   - **豁免白名单（`whitelist_exceptions`）**：例如命中 `"刀|液体"`，但同时命中 `"收纳盒|置物架|保护套|支架|不含"` 时，免除硬淘汰并转为普通商品或轻度提示；
   - **黄标词（`warning_patterns`）**：如 `"儿童|玩具|磁性|餐具|品牌"`。

### 3.3 多物流比价与双口径定价引擎（`core/pricing_engine.py`）

#### （1）多物流渠道自动比价择优（`select_best_carrier`）
配置文件可定义 $N$ 条物流渠道（如 Ozon 轻小件、标准件、大件专线），每条渠道包含：
- 重量区间 `[min_weight_g, max_weight_g]`、最大单边长 `max_side_cm`、最大三边和 `max_sum_sides_cm`；
- 体积重开关与系数（如 `volumetric_divisor = 6000` 或免泡）；计费重 $W_{\text{charge}} = \max(W_{\text{actual}}, \frac{L \times W \times H}{\text{divisor}} \times 1000)$；
- 计费公式：$\text{Shipping}_{\text{cny}} = \text{registration\_fee} + \text{base\_fee} + \lceil \frac{\max(0, W_{\text{charge}} - W_{\text{base}})}{W_{\text{step}}} \rceil \times \text{step\_fee}$。

引擎自动遍历所有渠道，筛掉超限渠道后，**自动选中运费最低的那条渠道**记录为 `selected_carrier`；若所有渠道均超限，则标记 `no_available_carrier` 自动淘汰。

#### （2）双口径利润模型（解决业务口径分歧）
设固定总成本 $C_{\text{fixed}} = \text{cost\_cny} + \text{domestic\_shipping} + \text{intl\_shipping} + \text{packaging\_cost}$，综合售价变动费率 $r_{\text{var}} = r_{\text{commission}} + r_{\text{payment}} + r_{\text{return}} + r_{\text{fx\_buffer}} + r_{\text{ad}} + r_{\text{other}}$。

支持两种定价模式一键切换（同时可叠加 `min_profit_cny` 单件最低保底利润，如每单至少赚 15 元）：

- **模式 A：按售价净利率（`margin_on_price`，即 $\text{Profit} / P \ge m$）**
  $$P_{\min} = \max\left(\frac{C_{\text{fixed}}}{1 - r_{\text{var}} - m},\ \frac{C_{\text{fixed}} + \text{min\_profit\_cny}}{1 - r_{\text{var}}}\right)$$
  （当 $1 - r_{\text{var}} - m \le 0$ 时触发 `denominator_non_positive` 无解保护）

- **模式 B：按总成本回报率 / 加价率（`roi_on_cost`，即 $\text{Profit} / C_{\text{fixed}} \ge k$）**
  $$P_{\min} = \frac{C_{\text{fixed}} \cdot (1 + k)}{1 - r_{\text{var}}} \quad \text{（同时满足 } \ge \frac{C_{\text{fixed}} + \text{min\_profit\_cny}}{1 - r_{\text{var}}} \text{）}$$
  （仅需 $1 - r_{\text{var}} > 0$，更贴合多数中小跨境卖家的日常算账习惯）

算得 $P_{\min}$ 后，乘汇率 `cny_to_rub_rate` 并按规则向上取整（支持凑整如 `10` 卢布或尾数心理定价如 `*9` / `*90`），校验 `max_price_rub` 上限，最后折回人民币做**反向精确验算**。

### 3.4 单次请求多合一 LLM 增强器（`core/enricher.py`）

只对**通过过滤且算得过账**的商品触发，一次 JSON Schema 结构化输出同时返回 4 个字段（单商品成本低于 ¥0.005，且按标题哈希本地缓存）：
- `compliance_risk`: `"safe"` | `"warning"` | `"reject"`（识别隐性带电/液体/危险品/知名品牌侵权）；
- `compliance_reason`: 简短中文原因；
- `title_ru`: 去除“爆款/代发/包邮”噪音后的地道俄语电商标题（符合 Ozon 长度与大小写规范）；
- `scene_prompt`: 针对该具体商品量身定制的场景图生成提示词（如车载品生成车内场景、厨具生成厨房台面场景、宠物用品生成宠物互动场景，彻底告别千篇一律的客厅背景）。

### 3.5 混合式智能修图、俄文精准排版、必含尺寸图与图床直传（`core/image_engine.py`, `core/image_text_localizer.py`, `core/dimension_composer.py`, `core/image_qc.py`）

针对每个通过利润核算的 SKU，系统强制产出 **标准上架图片组（白底主图 + 动态场景图 + 必含俄文尺寸图 + 可选译制细节图）**：

1. **视觉角色分类与中文重要性自动分流（`image_text_localizer.py`）**：
   - 调用轻量多模态视觉/OCR 接口扫描商品候选图（主图 + 轮播图/详情前几张图），输出结构化标注：
     - **图片角色识别**：`clean_subject`（干净主体图）、`dimension_chart`（原厂尺寸标注图）、`feature_infographic`（含规格/配件说明图）、`junk_banner`（纯促销横幅/尺码表废图，直接丢弃）。
     - **图片中文逐块分流**：
       - `action = "drop"`（**不重要中文**）：如“厂家直销”“一件代发”“爆款”“包邮”、店铺牛皮癣水印 ──► 仅标记擦除区域，不翻译；
       - `action = "translate"`（**重要中文**）：如长宽高/直径/厚度标注、克重、积木颗粒数（`580颗粒` → `580 деталей`）、配件清单、材质说明 ──► 输出简短精准的俄文译文，且**硬性锁定阿拉伯数字与单位数值原样不变**。
2. **四类图片的混合生成策略（扬长避短，杜绝西里尔字母乱码）**：
   - **① 白底主图（`main`）**：选最佳主体原图，调豆包 SeedEdit/Seedream 抹除全部背景与一切文字水印，生成纯白底主图。
   - **② 品类场景图（`scene`）**：使用 `Stage 4` 生成的品类专属 `scene_prompt`（如积木放书桌展架、树脂摆件放欧式玄关、户外品放草地庭院），生成无任何文字的自然光场景图。
   - **③ 俄文尺寸图（`dimension`，100% 必产保障）**：
     - **路径 A（原图已有尺寸图）**：保留原图商品与标尺箭头，将原中文文字块无痕擦除/底色填充后，用本地 `Pillow` 加载内置开源西里尔字体（`assets/fonts/Montserrat-SemiBold.ttf`）在原坐标自适应字号回填精准俄文（如 `Длина: 25 см`、`Высота: 18 см`）；
     - **路径 B（原图无尺寸图，自动保底合成）**：`dimension_composer.py` 自动提取该商品的洁净白底主图 + 清洗后的 `长×宽×高 / 重量 / 颗粒数` 属性，套用简洁现代的 Ozon 俄语规格卡模板自动合成一张 `1024×1024` 俄文尺寸图（标题 `Размеры и характеристики`），确保**绝不出现缺尺寸图的商品**。
   - **④ 译制卖点副图（`detail_1..N`）**：对含重要信息的副图执行“AI/Inpaint 去中文 + `Pillow` 印俄文”；若整张图仅有不重要营销中文，则仅擦除文字保留干净产品细节图。
3. **像素级自动质检（`image_qc.py`）**：
   - 解码完整性与最低分辨率检查（默认 `>= 800x800`）；
   - 纯色/花屏废图检测 + 白底主图四周 5% 边框纯白占比检测（RGB `>= 242` 像素占比 `>= 80%`）+ 主体面积占比检测（`12%–90%`）；
   - **套件完整性校验**：确认该 SKU 同时具备 `main` + `dimension`（缺一不可）；未通过质检自动重跑 1 次，仍失败则置顶标红。
4. **S3 图床自动直传（`uploader.py`）**：
   - 将整套图片（`main`, `dimension`, `scene`, `detail_*`）幂等上传至图床，按 Ozon 模板规范分别回填 `主图公网链接` 与 `附加图公网链接列表（空格或换行分隔，尺寸图排在副图首位）`。

---

## 4. 交互与自动化模式设计（Windows 桌面端）

保持 **3 页极简结构**（`工作台`、`终审与导出`、`策略与设置`），但提供 **3 档自动化运行模式** 适应不同熟练度：

1. **标准省心模式（默认推荐）**：
   - 拖入表格点运行 → 8 个阶段全自动跑完 → 跳到【终审页】；
   - 所有通过质检的商品**默认全部勾选**，异常项自动置顶标红且取消勾选；
   - 扫一眼点【一键导出 Ozon 上架包】，直接产出填好俄语标题、卢布价格、公网图片直链的 `.xlsx` 文件！
2. **极速无人模式（老手一键直出）**：
   - 拖入一批或多批表格 → 点运行 → 自动剔除所有红标/黄标风险项 → 跑完直接输出最终 `.xlsx`（或直接调 Ozon API 创建草稿），全程 **0 点击确认**。
3. **监听文件夹全自动模式（Watch Folder 后台值守）**：
   - 在工作台打开 `[监听目录自动处理]` 开关，绑定浏览器的采集导出目录（如 `D:\1688_Exports\`）；
   - 运营在浏览器插件里每点一次“导出 CSV”，客户端自动检测到新文件落盘 → 自动后台跑完流水线 → 把成品 Ozon 上架表输出到 `D:\Ozon_Ready\` 并归档原文件 + 桌面右下角系统通知提醒完成！

### 策略包（Profile）极简管理
- 顶部工具栏设有一个下拉框：`当前策略：[家居日用-轻小件 (默认)] ▼`，旁边带【导入策略包】/【导出策略包】按钮。
- 开发者在自己电脑上调好费率、物流阶梯、Prompt 和 Ozon 类目模板映射，导出一个 `home_goods.ozonprofile`（本质是带校验的打包 JSON + 可选内嵌空白 `.xlsx` 模板）微信发给对方，对方拖进软件窗口立即生效，**永远不需要因为改参数重新编译安装包**。

---

## 5. 技术栈与工程目录结构

### 5.1 技术栈选型

- **语言**：Python 3.11+
- **GUI**：`PySide6`（原生 Windows 体验，`QThreadPool` / `QThread` 异步无卡顿，支持系统托盘与目录监听通知）
- **数据与表格**：`pandas`, `openpyxl`
- **网络与云存储**：`httpx`（异步高并发请求 + 自动退避重试）, `boto3`（通用 S3 协议图床上传）
- **图像与配置**：`Pillow`, `numpy`, `pydantic>=2.0`, `watchdog`（监听文件夹自动触发）
- **打包发布**：`PyInstaller`（`onedir`, `windowed`）+ `Inno Setup`（`PrivilegesRequired=lowest` 免管理员权限中文安装包）+ `GitHub Actions (windows-latest)`

### 5.2 目录结构

```text
ozon-automation/
├── pyproject.toml
├── docs/
│   └── ozon-automation-pipeline.md      # 本文档
├── app/
│   ├── main.py                          # 桌面客户端启动入口与全局异常保护
│   ├── paths.py                         # Windows 数据目录规范 (%LOCALAPPDATA%\OzonHelper\)
│   ├── core/
│   │   ├── models.py                    # Pydantic 核心契约 (ProductRecord, ProfileConfig, StageResult)
│   │   ├── profile_manager.py           # 策略包 (.ozonprofile) 加载、切换、热导入导出
│   │   ├── importer.py                  # 智能表头嗅探 + 区间价/重量/尺寸脏数据清洗
│   │   ├── filter_engine.py             # 数值过滤 + 正则黑名单 + 白名单豁免引擎
│   │   ├── pricing_engine.py            # 多物流渠道实重/体积重比价 + 净利率/ROI 双模式算价
│   │   ├── enricher.py                  # 单次 LLM 多合一增强 (合规复检 + 俄语标题 + 动态场景词)
│   │   ├── image_text_localizer.py      # 视觉/OCR 文本块分流 (次要中文擦除 vs 重要规格转俄文 + Pillow 原位排版)
│   │   ├── dimension_composer.py        # 俄文尺寸规格卡保底合成器 (原图缺尺寸图时自动用白底图+长宽高合成)
│   │   ├── image_qc.py                  # 像素级图片自动质检 (可读性/废图/白底纯度/主体占比/必含尺寸图检查)
│   │   ├── image_engine.py              # 批量修图总调度、缓存断点续跑、质检失败自动重修
│   │   ├── exporter.py                  # Ozon 类目模板表头自动嗅探填充 + 复盘报表生成
│   │   ├── ozon_api.py                  # Ozon 官方 Seller API (/v3/product/import & 状态查询)
│   │   ├── folder_watcher.py            # Watchdog 目录监听自动触发器
│   │   ├── pipeline.py                  # 可插拔 Stage 编排器 (支持任意阶段启停、进度回调、优雅取消)
│   │   └── providers/
│   │       ├── base.py                  # LLMProvider / VisionProvider / ImageProvider / StorageProvider 协议
│   │       ├── llm_openai_compat.py     # 通用 OpenAI 兼容文本与多模态视觉客户端 (豆包/DeepSeek/Qwen/OpenAI)
│   │       ├── image_volc_ark.py        # 火山引擎方舟 SeedEdit / Seedream 实现
│   │       ├── image_mock.py            # 离线零成本测试实现
│   │       └── storage_s3.py            # S3 通用图床实现 (TOS/OSS/COS/R2) + 本地降级实现
│   └── gui/
│       ├── main_window.py               # 主窗口 + 顶部策略包切换栏 + 左侧三页导航 + 系统托盘
│       ├── worker.py                    # 后台流水线线程与信号桥接
│       ├── pages/
│       │   ├── workspace_page.py        # 页面 1：拖拽导入 / 监听目录开关 / 三档模式 / 实时阶段看板
│       │   ├── review_page.py           # 页面 2：默认全选终审 / 原图修图尺寸图对比 / 一键导出或推送
│       │   └── settings_page.py         # 页面 3：API/图床/多物流渠道/双利润口径/模板嗅探设置
│       └── widgets/
│           ├── column_mapper_dialog.py  # 未知表头首次可视化绑定弹窗
│           └── image_compare_dialog.py  # 原图 vs 修图/尺寸图高清对比与单张重修弹窗
├── assets/
│   ├── app_icon.ico                     # Windows 应用图标
│   └── fonts/
│       └── Montserrat-SemiBold.ttf      # 内置开源免费商用西里尔字体 (确保 Windows 机器渲染俄文零乱码)
├── presets/
│   └── default.ozonprofile.json         # 开箱即用的甲方默认策略包
├── packaging/
│   ├── ozon_helper.spec                 # PyInstaller 打包配置
│   └── installer.iss                    # Inno Setup 安装向导脚本
├── .github/
│   └── workflows/
│       └── build-windows.yml            # 自动跑 pytest 并产出 OzonHelper_Setup.exe
└── tests/
    ├── fixtures/
    │   ├── dirty_1688_sample.csv        # 含区间价、带单位重量、缺重量、豁免词、违规词的真实感脏样本
    │   └── mock_ozon_template.xlsx      # 模拟 Ozon 俄语多行表头模板
    ├── test_importer_dirty_data.py
    ├── test_filter_with_whitelist.py
    ├── test_multi_carrier_pricing.py
    ├── test_enricher_and_cache.py
    ├── test_image_qc.py
    ├── test_template_sniffer_export.py
    └── test_full_pipeline.py
```

---

## 6. 核心配置契约示例（`presets/default.ozonprofile.json`）

```json
{
  "profile_name": "甲方默认策略（积木/装饰/户外/家居/模型/树脂/工艺品）",
  "sourcing": {
    "target_categories": ["积木", "装饰品", "户外", "家居", "模型", "树脂品", "工艺品"],
    "sort_by": "latest_listed",
    "max_listed_days": 60
  },
  "pipeline_switches": {
    "enable_llm_enrich": true,
    "auto_estimate_missing_weight": true,
    "enable_image_gen": true,
    "enable_cloud_upload": true
  },
  "importer": {
    "price_range_policy": "max",
    "weight_safety_factor": 1.25
  },
  "filters": {
    "min_cost_cny": 20.0,
    "max_cost_cny": 200.0,
    "max_weight_g": 10000.0,
    "max_side_cm": 200.0,
    "reject_patterns": [
      "EAC", "3岁以下", "0-3岁", "1-3岁", "婴幼", "早教", "牙胶", "摇铃",
      "强磁", "磁力片", "巴克球",
      "插电", "220V", "110V", "充电", "锂电", "内置电池", "纽扣电池", "USB供电", "带灯", "发光", "太阳能",
      "化妆品", "护肤", "彩妆", "面膜", "洗发", "沐浴", "香薰液", "精油",
      "液体", "胶水", "颜料", "涂料", "酒精", "流沙", "水晶球", "水球", "喷雾", "膏体", "啫喱", "粉末",
      "零食", "食品", "茶叶", "保健品", "宠物粮",
      "种子", "化肥", "营养液", "生根粉", "农药", "杀虫", "驱蚊", "活体", "泥炭土", "营养土",
      "医药", "医疗器械", "头盔", "安全绳", "刀具", "弓箭", "打火机", "气罐", "炉具",
      "乐高", "LEGO", "迪士尼", "Disney", "漫威", "Marvel", "高达", "宝可梦", "泡泡玛特"
    ],
    "whitelist_exceptions": [
      "收纳盒", "展示盒", "亚克力盒", "置物架", "支架", "保护套", "挂钩",
      "花盆", "花架", "不含电池", "不含胶水", "不含液体", "不含刀"
    ],
    "warning_patterns": [
      "儿童", "磁性", "易碎", "玻璃", "陶瓷", "接触食品", "餐具", "品牌", "联名", "正版授权"
    ]
  },
  "pricing": {
    "mode": "margin_on_price",
    "target_margin_rate": 0.50,
    "target_roi_rate": 0.60,
    "min_profit_cny": 15.0,
    "cny_to_rub_rate": 13.0,
    "fx_buffer_rate": 0.03,
    "packaging_cost_cny": 2.0,
    "fragile_categories": ["树脂品", "工艺品", "装饰品"],
    "fragile_extra_packaging_cny": 4.0,
    "variable_rates": {
      "ozon_commission": 0.15,
      "payment_fee": 0.02,
      "return_loss": 0.05,
      "ad_reserve": 0.00,
      "other_fee": 0.00
    },
    "rounding_mode": "ceil_10",
    "max_price_rub": 25000,
    "carriers": [
      {
        "name": "超级轻小件",
        "min_weight_g": 1,
        "max_weight_g": 500,
        "max_side_cm": 60,
        "max_sum_sides_cm": 90,
        "volumetric_divisor": null,
        "registration_fee_cny": 3.0,
        "base_weight_g": 100,
        "base_fee_cny": 8.0,
        "step_weight_g": 100,
        "step_fee_cny": 2.8
      },
      {
        "name": "标准小包",
        "min_weight_g": 1,
        "max_weight_g": 2000,
        "max_side_cm": 60,
        "max_sum_sides_cm": 150,
        "volumetric_divisor": 6000,
        "registration_fee_cny": 5.0,
        "base_weight_g": 200,
        "base_fee_cny": 16.0,
        "step_weight_g": 100,
        "step_fee_cny": 3.5
      },
      {
        "name": "大件重货陆运专线（2-10kg）",
        "min_weight_g": 500,
        "max_weight_g": 10000,
        "max_side_cm": 200,
        "max_sum_sides_cm": 300,
        "volumetric_divisor": 8000,
        "registration_fee_cny": 12.0,
        "base_weight_g": 1000,
        "base_fee_cny": 28.0,
        "step_weight_g": 500,
        "step_fee_cny": 9.5
      }
    ]
  },
  "providers": {
    "llm": {
      "provider": "openai_compatible",
      "base_url": "https://ark.cn-beijing.volces.com/api/v3",
      "model": ""
    },
    "image": {
      "provider": "volc_ark",
      "base_url": "https://ark.cn-beijing.volces.com/api/v3",
      "edit_model": "",
      "gen_model": "",
      "concurrency": 3,
      "output_size": "1024x1024"
    },
    "storage": {
      "provider": "s3_compatible",
      "endpoint_url": "",
      "bucket": "",
      "public_base_url": "",
      "prefix": "ozon-products"
    }
  }
}
```
> 注：敏感凭据（`api_key`、`access_key`、`secret_key`、`ozon_api_key`）单独加密或隔离保存在本机 `%LOCALAPPDATA%\OzonHelper\credentials.json`，**导出 `.ozonprofile` 策略包时自动剥离密钥**，保证分享策略包时不会泄露账号密钥。

---

## 7. 分阶段开发计划与 Codex 执行 Prompt

### 7.1 四阶段里程碑与验收标准（Done when）

| 阶段 | 核心目标 | Done when（硬性验收条件） |
| --- | --- | --- |
| **Phase 1：插件化核心引擎** | 实现 `app/core/` 全链路、4 大抽象 Provider（含 Mock 实现）、甲方 7 大类目默认策略包、脏数据清洗、多物流（含 2–10kg 大件线）双模式算价、模板自动嗅探导出 | 1. 喂入 `dirty_1688_sample.csv`（覆盖甲方 7 类目及种子/化肥/液体胶水/发光带电/3岁以下/>10kg/>2m/白名单展示盒等样本），无需改表即可跑通全阶段产出 `.xlsx`；<br>2. `pytest` 全绿，覆盖双利润口径、易碎品加固包装费、体积重渠道比价、定价无解边界、白底图自动质检与重试、`.ozonprofile` 脱敏导出。 |
| **Phase 2：PySide6 自动化桌面端** | 实现三页 GUI、7 大类目 1688 新品筛选导航入口、策略包一键切换/拖拽导入、三档运行模式（含监听目录后台自动处理） | 1. 界面流畅不卡顿，出厂默认加载甲方 7 类目策略，拖入 `.ozonprofile` 立即切换策略；<br>2. 终审页默认全选正常项、置顶异常项，一键导出直接打开成品目录；<br>3. 开启目录监听后，向监听目录放入 CSV 能自动触发流水线并在输出目录生成 `.xlsx`。 |
| **Phase 3：真实云端服务适配器** | 接通火山引擎方舟（LLM/Vision + SeedEdit/Seedream）、S3 通用图床、Ozon Seller API | 1. 设置页所有【测试连接】按钮均能真实校验鉴权并返回清晰中文诊断信息；<br>2. 3–5 个真实商品跑通“中文脏表 → 俄语标题（积木模型自动定位 14+ 摆件）+ 白底图 + 场景图 + 俄文尺寸图（含重要中文转俄文、次要中文抹除）+ 自动传图床回填 HTTPS 链接 → 填入 Ozon 模板 / API 预检”。 |
| **Phase 4：Windows 安装包交付** | 完成 PyInstaller + Inno Setup + GitHub Actions 自动打包流水线 | 1. GitHub Actions 在 `windows-latest` 自动跑通测试并产出 `OzonHelper_Setup.exe`；<br>2. 在全新无 Python 的 Windows 10/11 环境免管理员权限安装、运行、渲染俄文尺寸图无乱码（确认内置西里尔字体生效且无 `Program Files` 写权限报错）、正常卸载。 |

---

### 7.2 可直接发给 Codex 的执行指令

#### Phase 1 Prompt（高灵活核心引擎）

> 请阅读 `docs/ozon-automation-pipeline.md`（v3.0），现在执行 **Phase 1（插件化核心引擎与全套单元测试）**：
> 1. 初始化 `pyproject.toml`、`app/paths.py`、`assets/fonts/`（放入开源免费商用西里尔字体或回退检测机制）、`presets/default.ozonprofile.json`（严格预装第 1.5 节与第 6 节的甲方 7 大类目、`20-200` 元、`≤10kg`、`≤2m`、新品时效及禁售规则）及 `app/core/` 下全部模块与 `providers/` 抽象接口。
> 2. 必须严格落地以下高自动与高灵活特性：
>    - `importer.py`：支持 CSV/XLSX 编码与表头自动嗅探，清洗区间价（`¥25-39`）、带单位重量（`0.4kg`/`3.5kg`）、合并尺寸（`120*40*30cm`）、上架时间时效校验及补全图片 URL 协议头；
>    - `filter_engine.py`：支持黑名单正则（含插电/带灯、液体/胶水/流沙、化妆品、3岁以下、零食、种子/化肥、需资质品、IP侵权词）+ `whitelist_exceptions` 白名单豁免词（如亚克力展示盒、花盆花架、不含胶水/电池）；
>    - `pricing_engine.py`：支持轻小件/标准件/2–10kg大件陆运多渠道（含实重与体积重）自动比价择优、树脂/工艺品易碎加固包装费叠加，以及 `margin_on_price` 与 `roi_on_cost` 双利润模式 + 反向验算；
>    - `image_text_localizer.py` & `dimension_composer.py`：实现图片中文块 `drop`（次要中文直接擦除）与 `translate`（重要规格/尺寸锁定数字并用 `Pillow` 西里尔字体精准回填俄文）混合管线，以及当原图缺尺寸图时基于白底图+长宽高重量自动合成 `1024x1024` 俄文尺寸规格卡（100% 保证每个通过 SKU 必有尺寸图）；
>    - `enricher.py`、`image_engine.py`、`image_qc.py`、`storage_s3.py`：定义清晰的 Provider 协议并提供可离线确定性测试的 Mock 实现、积木/模型类 `14+` 俄语标题定位、结果缓存与质检失败自动重试 1 次；
>    - `exporter.py`：支持自动扫描 Ozon `.xlsx` 模板表头并回填俄语标题、卢布价、主图与副图（尺寸图排首位）公网图片 URL；
>    - `profile_manager.py`：将业务配置与本机密钥分离，导出 `.ozonprofile` 时自动剥离所有 API Key。
> 3. 编写 `tests/` 下全部单元测试及覆盖甲方全部正反例边界的 `dirty_1688_sample.csv`、`mock_ozon_template.xlsx`，运行 `pytest` 确保 100% 通过后汇报结果。

#### Phase 2 Prompt（PySide6 客户端与监听目录模式）

> 在 Phase 1 单测全部通过的基础上，执行 **Phase 2（PySide6 桌面客户端）**：
> 1. 实现 `app/main.py` 与 `app/gui/`（顶部策略包切换与拖拽导入栏 + 左侧【工作台】【终审与导出】【策略与设置】3 页 + 系统托盘）。
> 2. 工作台支持三档自动化：标准模式、极速无人直出模式、`folder_watcher.py` 目录监听自动处理模式；遇到未知表头时自动弹出 `column_mapper_dialog.py` 绑定一次并记住映射。
> 3. 终审页默认勾选正常商品、置顶标红异常项，并排预览 `原图 | 白底主图 | 俄文尺寸图 | 场景图`，支持单张重修、一键剔除、一键导出并自动打开输出文件夹。
> 4. 确保所有后台任务运行在独立工作线程，支持随时取消与实时阶段进度展示。

#### Phase 3 Prompt（真实 Provider 对接）

> 执行 **Phase 3（真实云端服务对接）**：
> 1. 完善 `llm_openai_compat.py`（文本三合一：语义合规复检 + 俄语标题生成 + 品类专属场景图 Prompt；视觉多模态：候选图角色分类 + 图内中文块 `drop` vs `translate` 识别与俄文译文输出，带超时与指数退避重试）。
> 2. 完善 `image_volc_ark.py`（对接火山引擎方舟 SeedEdit / Seedream 生成白底图、场景图及擦除原图中文底图）、`storage_s3.py`（对接标准 S3 兼容对象存储并返回主图与尺寸图/副图公网 HTTPS 直链）和 `ozon_api.py`（对接 Ozon 官方 Seller API `/v3/product/import` 及任务状态查询）。
> 3. 在设置页接通各服务的【测试连接】按钮，对常见配置错误（Key 无效、Model/Endpoint 未填、Bucket 权限错误）给出明确的中文修复提示。

#### Phase 4 Prompt（Windows 安装包自动构建）

> 执行 **Phase 4（Windows 打包与 CI 发布）**：
> 1. 编写 `packaging/ozon_helper.spec`（`onedir`, `console=False`, 打包内嵌 `presets/`、`assets/fonts/` 西里尔字体与应用图标）和 `packaging/installer.iss`（简体中文、`PrivilegesRequired=lowest`、桌面快捷方式）。
> 2. 编写 `.github/workflows/build-windows.yml`，在 `windows-latest` 上先执行 `pytest`，通过后构建并上传 `OzonHelper_Setup.exe` Artifact。
> 3. 自查确保运行期零文件写入安装目录，全部走 `%LOCALAPPDATA%\OzonHelper\`。

---

## 8. 交付与运维清单（开发者备忘）

1. **首次交付怎么做到对方到手即用**：你先在本地把他的费率表、物流报价表和 Ozon 类目模板配成一个 `xxx.ozonprofile` 放进 `presets/` 再打包，他装完 `OzonHelper_Setup.exe` 打开只需要填自己的 **豆包 API Key** 和 **图床密钥**（若需公网图链）就能直接拖表出货。
2. **后续他改物流价/改黑名单词/换类目怎么办**：不用改一行代码、也不用重新发安装包——要么让他在【策略与设置】里直接改，要么你改好导出一份几 KB 的 `.ozonprofile` 微信发他拖进窗口即可热更新。
3. **成本与安全边界说明**：
   - 先算账后调 AI，不赚钱的品绝不花一分钱调 LLM 和生图 API；
   - 本地哈希缓存确保同一商品重复导入不会二次扣费；
   - 未签名 `.exe` 首次安装若遇 Windows SmartScreen 蓝框提示，点“更多信息 → 仍要运行”即可。
