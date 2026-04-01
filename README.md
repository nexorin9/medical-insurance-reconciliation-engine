# 医保三账不合归因引擎

## 项目概述

医保三账不合归因引擎（Medical Insurance Reconciliation Engine）是一款用于自动比对医院HIS结算数据、医保平台回传数据、科室自付记录的工具。通过智能归因分析，帮助医保办、信息科快速定位差异原因，生成差异台账报表和归因分析草稿。

## 解决的问题

- HIS结算数据与医保平台回传数据金额不一致
- 科室自付记录与HIS结算记录存在差异
- 差异原因难以快速定位（接口翻译错误？平台计算差异？录入失误？）
- 传统人工对账效率低、容易遗漏

## 目标用户

- 医院医保办工作人员
- 医院信息科工程师
- 科室成本核算人员
- 医院财务/运营管理人员

## 核心功能

- **三账比对**：以 patient_id + visit_id + item_code 为键，横向比对三账金额差异
- **智能归因**：自动推断差异原因（接口翻译错误、平台计算差异、录入失误）
- **多格式支持**：支持 CSV、Excel（xls/xlsx）格式的数据导入
- **灵活输出**：支持 CLI 彩色输出和 HTML 可视化报告
- **配置管理**：通过 YAML 配置文件自定义字段映射和归因规则

## 技术栈

- Python 3.11+
- pandas：数据处理
- openpyxl：Excel 文件读取
- rich：彩色 CLI 输出
- Jinja2：HTML 报告模板
- Faker：生成模拟测试数据

## 安装

### 方式一：pip 安装

```bash
pip install -r requirements.txt
```

### 方式二：Docker 运行

#### 构建镜像

```bash
docker build -t medical-insurance-reconciliation .
```

#### 运行比对

```bash
# CLI 输出（默认）
docker run --rm -v /path/to/data:/app/data medical-insurance-reconciliation \
  --his /app/data/his_settlement.csv \
  --insurance /app/data/insurance_return.csv \
  --selfpay /app/data/department_self_pay.csv

# 生成 HTML 报告
docker run --rm -v /path/to/data:/app/data medical-insurance-reconciliation \
  --his /app/data/his_settlement.csv \
  --insurance /app/data/insurance_return.csv \
  --selfpay /app/data/department_self_pay.csv \
  --format html

# 查看帮助
docker run --rm medical-insurance-reconciliation --help
```

#### 注意事项

- 使用 `-v /path/to/data:/app/data` 将宿主机的数据目录挂载到容器内
- 容器内工作目录为 `/app`
- 输出文件默认写入 `/app/output/`（可挂载出来）
- 配置文件可通过 `-v /path/to/config.yaml:/app/config.yaml` 挂载

## 快速开始

### 1. 准备数据

将以下三个 CSV 文件放入 `data/` 目录：

- `his_settlement.csv`：HIS结算数据
- `insurance_return.csv`：医保平台回传数据
- `department_self_pay.csv`：科室自付记录

数据格式要求详见 `data/README.md`。

### 2. 运行比对

```bash
# CLI 输出（默认）
python -m reconcile --his data/his_settlement.csv --insurance data/insurance_return.csv --selfpay data/department_self_pay.csv

# 生成 HTML 报告
python -m reconcile --his data/his_settlement.csv --insurance data/insurance_return.csv --selfpay data/department_self_pay.csv --format html

# 自定义差异率阈值
python -m reconcile --his data/his_settlement.csv --insurance data/insurance_return.csv --selfpay data/department_self_pay.csv --threshold 0.5
```

### 3. 查看输出

CLI 输出示例：

```
========== 医保三账比对结果 ==========
总记录数：150
三账完全一致：120 (80.0%)
单账异常：20 (13.3%)
多账异常：10 (6.7%)
总差异金额：¥12,345.67

========== 归因汇总 ==========
接口翻译错误：8 条 (¥3,210.00)
平台计算差异：15 条 (¥6,780.50)
录入失误：7 条 (¥2,355.17)
```

HTML 报告包含：
- 差异概览卡片
- 差异明细表格（可排序、筛选）
- ECharts 可视化图表
- 归因分析摘要
- 整改建议清单

## 命令行参数

| 参数 | 说明 | 默认值 |
|------|------|--------|
| `--his` | HIS结算数据文件路径（CSV/Excel） | 必填 |
| `--insurance` | 医保平台回传数据文件路径 | 必填 |
| `--selfpay` | 科室自付记录文件路径 | 必填 |
| `--format` | 输出格式：`cli` / `html` / `both` | cli |
| `--output-dir` | 输出目录 | output/ |
| `--threshold` | 差异率阈值(%)，超过此值的记录标记为差异 | 1.0 |
| `--filter` | 按归因类型过滤（如 `DATA_ENTRY_ERROR`） | 全部 |
| `--verbose` | 显示详细输出（完整字段信息） | False |
| `--config` | 配置文件路径（YAML） | default_config.yaml |
| `--log-level` | 日志级别：`DEBUG` / `INFO` / `WARNING` / `ERROR` | INFO |
| `--diff-detail` | 导出差异明细到指定文件（CSV/Excel） | - |
| `--include-normal` | 导出时包含正常记录（标记为 NORMAL） | False |
| `--stats` | 显示多维度统计视图 | False |
| `--strict` | 数据质量问题严重时中止执行 | False |
| `--no-llm` | 禁用 LLM 归因草稿生成 | False |
| `--no-color` | 禁用 CLI 彩色输出 | False |

### 使用示例

```bash
# 基础比对（CLI输出）
python -m reconcile --his data/his.csv --insurance data/ins.csv --selfpay data/self.csv

# 生成HTML报告
python -m reconcile --his data/his.csv --insurance data/ins.csv --selfpay data/self.csv --format html

# 同时输出CLI和HTML
python -m reconcile --his data/his.csv --insurance data/ins.csv --selfpay data/self.csv --format both

# 自定义差异率阈值和输出目录
python -m reconcile --his data/his.csv --insurance data/ins.csv --selfpay data/self.csv \
  --threshold 0.5 --output-dir my_output

# 导出差异明细到Excel
python -m reconcile --his data/his.csv --insurance data/ins.csv --selfpay data/self.csv \
  --diff-detail differences.xlsx --include-normal

# 显示统计视图
python -m reconcile --his data/his.csv --insurance data/ins.csv --selfpay data/self.csv --stats

# 查看详细日志
python -m reconcile --his data/his.csv --insurance data/ins.csv --selfpay data/self.csv \
  --log-level DEBUG

# 使用自定义配置
python -m reconcile --his data/his.csv --insurance data/ins.csv --selfpay data/self.csv \
  --config my_config.yaml --threshold 0.3

# 过滤特定归因类型
python -m reconcile --his data/his.csv --insurance data/ins.csv --selfpay data/self.csv \
  --filter DATA_ENTRY_ERROR

# 严格模式（数据问题严重时中止）
python -m reconcile --his data/his.csv --insurance data/ins.csv --selfpay data/self.csv --strict

# 禁用LLM功能
python -m reconcile --his data/his.csv --insurance data/ins.csv --selfpay data/self.csv --no-llm
```

## 配置文件

配置文件采用 YAML 格式，可自定义字段映射关系、归因规则参数、差异率阈值和输出格式选项。

### 完整配置示例

```yaml
# 医保三账比对系统配置文件

# 字段映射配置
field_mapping:
  # HIS结算数据字段别名
  his_aliases:
    patient_id:
      - 患者ID
      - PID
      - patient_id
    visit_id:
      - 就诊ID
      - visit_id
    item_code:
      - 项目编码
      - item_code
      - charge_item_code
    item_name:
      - 项目名称
      - item_name
    total_amount:
      - 总金额
      - total_amount
    quantity:
      - 数量
      - quantity
    unit_price:
      - 单价
      - unit_price
    amount:
      - 金额
      - amount
    department:
      - 科室
      - department
    visit_date:
      - 就诊日期
      - visit_date
    drg_code:
      - DRG编码
      - drg_code
    diagnosis:
      - 诊断
      - diagnosis

  # 医保平台回传数据字段别名
  insurance_aliases:
    patient_id:
      - 患者ID
      - PID
    visit_id:
      - 就诊ID
      - visit_id
    item_code:
      - 项目编码
      - yb_code
    item_name:
      - 项目名称
      - yb_item_name
    total_amount:
      - 总金额
      - yb_total_fee
    amount:
      - 金额
      - yb_amount
    department:
      - 科室
      - yb_dept
    visit_date:
      - 就诊日期
      - treatment_date
    drg_code:
      - DRG编码
      - yb_drg

  # 科室自付记录字段别名
  selfpay_aliases:
    patient_id:
      - 患者ID
      - PID
    visit_id:
      - 就诊ID
      - visit_id
    item_code:
      - 项目编码
      - self_item_code
    item_name:
      - 项目名称
      - self_item_name
    total_amount:
      - 自付金额
      - self_pay_amount
    amount:
      - 金额
      - self_amount
    department:
      - 科室
      - dept

# 归因规则配置
attribution_rules:
  # 接口翻译错误：项目名称相似度阈值（0-1）
  interface_error_name_match_threshold: 0.8
  # 平台计算差异：最小/最大差异率阈值(%)
  platform_calc_diff_rate_min: 0.1
  platform_calc_diff_rate_max: 5.0
  # 录入失误：最小差异率阈值(%)
  data_entry_error_rate_min: 5.0
  # 10倍/100倍关系判定阈值
  entry_error_10x_threshold: 9.5
  entry_error_100x_threshold: 95.0

# 比对配置
comparison:
  # 比对键字段
  key_fields:
    - patient_id
    - visit_id
    - item_code
  # 差异率阈值(%)
  suspicious_diff_rate: 0.1    # 可疑差异率
  major_diff_rate: 1.0         # 重大差异率
  # 金额精度
  amount_precision: 2

# 输出格式配置
output:
  report_title: "医保三账不合归因分析报告"
  output_dir: "output"
  include_details: true
  cli_format: "table"
  cli_verbose: false
  cli_color: true
```

### 配置加载方式

```bash
# 使用默认配置
python -m reconcile --his data/his.csv --insurance data/ins.csv --selfpay data/self.csv

# 使用自定义配置
python -m reconcile --his data/his.csv --insurance data/ins.csv --selfpay data/self.csv --config my_config.yaml

# 命令行参数会覆盖配置文件中的设置
python -m reconcile --his data/his.csv --insurance data/ins.csv --selfpay data/self.csv --threshold 0.5 --format html
```

### 字段映射说明

系统通过字段别名自动将各账本的不同字段名映射到标准字段：

| 标准字段 | 说明 | 必填 |
|----------|------|------|
| patient_id | 患者唯一标识 | 是 |
| visit_id | 就诊唯一标识 | 是 |
| item_code | 项目编码 | 是 |
| item_name | 项目名称 | 否 |
| total_amount | 总金额 | 是 |
| quantity | 数量 | 否 |
| unit_price | 单价 | 否 |
| amount | 明细金额 | 否 |
| department | 科室 | 否 |
| visit_date | 就诊日期 | 否 |
| drg_code | DRG编码 | 否 |
| diagnosis | 诊断 | 否 |

> 注意：`patient_id`、`visit_id`、`item_code`、`total_amount` 为必填字段。

## 项目目录结构

```
medical-insurance-reconciliation-engine/
├── README.md                      # 项目说明文档
├── requirements.txt               # Python 依赖
├── .gitignore                     # Git 忽略配置
├── .dockerignore                  # Docker 忽略配置
├── Dockerfile                     # Docker 构建文件
├── buymeacoffee.png              # 打赏图片
├── main.py                        # 命令行入口脚本
├── conftest.py                    # pytest 配置
├── config/
│   ├── default_config.yaml       # 默认配置文件
│   └── config_validator.py        # 配置验证脚本
├── data/
│   ├── README.md                  # 示例数据说明
│   ├── generate_mock_data.py      # 模拟数据生成脚本
│   ├── his_settlement.csv         # HIS结算示例数据
│   ├── insurance_return.csv       # 医保回传示例数据
│   └── department_self_pay.csv    # 科室自付示例数据
├── src/
│   ├── __init__.py
│   ├── __main__.py                # 模块入口
│   ├── runner.py                  # 主流程运行器
│   ├── logger.py                  # 日志系统
│   ├── cli.py                     # CLI 模块
│   ├── config/                    # 配置管理
│   │   ├── __init__.py
│   │   ├── config_loader.py
│   │   └── config_validator.py
│   ├── loaders/                   # 数据加载
│   │   ├── __init__.py
│   │   ├── base_loader.py
│   │   ├── csv_loader.py
│   │   ├── excel_loader.py
│   │   ├── unified_loader.py
│   │   └── data_quality_checker.py
│   ├── models/                    # 数据模型
│   │   ├── __init__.py
│   │   └── field_mapping.py
│   ├── reconciliation/            # 比对引擎
│   │   ├── __init__.py
│   │   ├── comparison_key.py
│   │   ├── triple_comparison_engine.py
│   │   ├── attribution_engine.py
│   │   └── statistics.py
│   ├── reporting/                 # 报告生成
│   │   ├── __init__.py
│   │   └── html_generator.py
│   └── llm/                       # LLM 集成
│       ├── __init__.py
│       └── llm_generator.py
├── templates/
│   └── report_template.html       # HTML 报告模板
├── output/                        # 输出目录
│   └── *.html                     # 生成的报告
└── tests/                         # 测试目录
    └── test_*.py                  # 单元测试
```

## 输出文件说明

### CLI 输出格式

默认 CLI 输出包含以下部分：

```
========== 医保三账比对结果 ==========
总记录数：150
三账完全一致：120 (80.0%)
单账异常：20 (13.3%)
多账异常：10 (6.7%)
总差异金额：¥12,345.67

========== 归因汇总 ==========
接口翻译错误：8 条 (¥3,210.00)
平台计算差异：15 条 (¥6,780.50)
录入失误：7 条 (¥2,355.17)
未知原因：2 条 (¥1,000.00)

========== 差异明细 ==========
+-------------+----------+------------+------------+------------+--------+----------+
| 患者ID      | 就诊ID   | HIS金额    | 医保金额   | 自付金额   | 差异额 | 归因类型      |
+-------------+----------+------------+------------+------------+--------+--------------+
| P001        | V001     | 1,500.00   | 1,480.00   | 1,480.00   | 20.00  | 平台计算差异  |
| P002        | V002     | 2,000.00   | 2,000.00   | 200.00     | 1800.00| 录入失误      |
+-------------+----------+------------+------------+------------+--------+--------------+
```

使用 `--verbose` 参数可查看完整字段信息。

### HTML 报告结构

生成的 HTML 报告包含以下模块：

1. **头部信息**：报告标题、生成时间、数据时间范围
2. **概览卡片**：总记录数、异常数、异常率、总差异金额
3. **差异分布图**：ECharts 饼图，按归因类型统计数量和金额
4. **金额差异柱状图**：按科室/病区的差异金额分布
5. **差异明细表格**：可排序、可筛选，显示完整差异信息
6. **归因分析摘要**：各类归因的数量、金额占比、典型案例
7. **整改建议清单**：按归因类型分类的建议，附带优先级（ HIGH / MEDIUM / LOW ）

HTML 报告采用响应式布局，支持打印友好模式，表格支持横向滚动。

### 导出文件格式

使用 `--diff-detail` 导出的 CSV/Excel 文件包含以下字段：

| 字段名 | 说明 |
|--------|------|
| patient_id | 患者ID |
| visit_id | 就诊ID |
| his_amount | HIS结算金额 |
| insurance_amount | 医保平台金额 |
| selfpay_amount | 科室自付金额 |
| diff_amount | 差异金额 |
| diff_rate | 差异率(%) |
| attribution_type | 归因类型 |
| attribution_confidence | 归因置信度 |
| detail_reason | 详细归因说明 |

## 归因类型说明

| 归因类型 | 说明 | 典型特征 |
|----------|------|----------|
| INTERFACE_TRANSLATION_ERROR | 接口翻译错误 | item_code不一致但item_name一致，编码体系差异 |
| PLATFORM_CALC_DIFF | 平台计算差异 | DRG权重更新导致费率变化，四舍五入方式不同 |
| DATA_ENTRY_ERROR | 录入失误 | 金额小数点错位，个位十位颠倒，数量录入错误 |
| UNKNOWN | 未知原因 | 需要人工复核 |

## 数据质量检查

系统会自动检查：

- 必填字段缺失情况
- 重复记录检测
- 日期/金额/编码格式校验
- 异常值检测（金额为负、金额为0、超大金额）

## 常见问题（FAQ）

### Q1: 运行时提示"找不到字段 patient_id"？

**A**: 请检查您的 CSV/Excel 文件是否包含 `patient_id` 字段或其别名（患者ID、PID、id_card_no等）。您也可以通过配置文件自定义字段别名映射，将您的字段名映射到标准字段名。

### Q2: 三账比对的结果都是"完全一致"，但我知道实际有差异？

**A**: 可能原因：
- 差异率阈值设置过高（默认1%），使用 `--threshold 0.1` 降低阈值重试
- 三个账本的 item_code 不一致（如HIS用院内码、医保用国码），检查字段映射配置
- 数据时间范围不一致，确认三份数据来自同一时间段

### Q3: 如何处理大量数据的比对？（如数万条记录）

**A**: 建议：
- 使用 Docker 部署，容器内资源可按需配置
- 分批次处理：按科室、按月份拆分数据
- 使用 `--log-level WARNING` 减少日志输出
- 直接导出 CSV 格式（`--format cli --diff-detail output.csv`）避免 HTML 渲染开销

### Q4: 归因结果不准确，如何调整？

**A**: 可通过配置文件调整归因规则参数：
- `interface_error_name_match_threshold`：名称相似度阈值，降低可增加接口翻译错误的检测灵敏度
- `platform_calc_diff_rate_min/max`：平台计算差异的差异率范围
- `data_entry_error_rate_min`：录入失误的最小差异率阈值

### Q5: HTML 报告中的图表无法显示？

**A**: 检查：
- 报告文件是否完整下载，ECharts 库通过 CDN 加载，需要网络连接
- 浏览器控制台是否有跨域或 CSP 限制错误
- 尝试使用 Chrome/Edge 最新版本

### Q6: 如何禁用 LLM 归因草稿功能？

**A**: 使用 `--no-llm` 参数明确禁用 LLM 功能。系统会自动降级为预设的归因说明草稿，不阻塞主流程。

### Q7: 配置文件有语法错误，如何排查？

**A**: 系统内置了配置验证脚本，会在启动时自动检查：
- YAML 语法错误
- 必填配置项缺失
- 字段映射完整性
- 循环依赖检测

建议使用 `python -m reconcile --help` 验证基本功能正常，再逐步调整配置。

### Q8: Docker 容器内无法找到数据文件？

**A**: 使用 `-v` 参数将宿主机目录挂载到容器：
```bash
docker run --rm -v /your/local/data:/app/data medical-insurance-reconciliation \
  --his /app/data/his.csv --insurance /app/data/ins.csv --selfpay /app/data/self.csv
```
确保容器内外路径匹配。

## 许可证

MIT License

---

## 支持作者

如果您觉得这个项目对您有帮助，欢迎打赏支持！
Wechat:gdgdmp
![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| 币种 | 地址 |
|------|------|
| BTC | `bc1qc0f5tv577z7yt59tw8sqaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |
