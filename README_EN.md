# Medical Insurance Triple-Book Reconciliation Engine

## Project Overview

Medical Insurance Triple-Book Reconciliation Engine is a tool for automatically comparing hospital HIS settlement data, insurance platform return data, and department self-pay records. Through intelligent attribution analysis, it helps medical insurance offices and IT departments quickly identify the causes of discrepancies and generate difference ledger reports and attribution analysis drafts.

## Problems Solved

- Inconsistent amounts between HIS settlement data and insurance platform return data
- Discrepancies between department self-pay records and HIS settlement records
- Difficulty in quickly locating the causes of discrepancies (interface translation errors? platform calculation differences? entry mistakes?)
- Low efficiency and easy omissions in traditional manual reconciliation

## Target Users

- Hospital medical insurance office staff
- Hospital IT department engineers
- Department cost accounting personnel
- Hospital finance/operations management personnel

## Core Features

- **Triple-Book Comparison**: Using patient_id + visit_id + item_code as keys, horizontally compare three-book amount discrepancies
- **Intelligent Attribution**: Automatically infer discrepancy causes (interface translation errors, platform calculation differences, entry mistakes)
- **Multi-Format Support**: Support CSV, Excel (xls/xlsx) data import
- **Flexible Output**: Support CLI color output and HTML visualization reports
- **Configuration Management**: Customize field mapping and attribution rules via YAML configuration files

## Tech Stack

- Python 3.11+
- pandas: Data processing
- openpyxl: Excel file reading
- rich: Color CLI output
- Jinja2: HTML report templates
- Faker: Generate simulated test data

## Installation

### Method 1: pip Install

```bash
pip install -r requirements.txt
```

### Method 2: Docker Run

#### Build Image

```bash
docker build -t medical-insurance-reconciliation .
```

#### Run Comparison

```bash
# CLI output (default)
docker run --rm -v /path/to/data:/app/data medical-insurance-reconciliation \
  --his /app/data/his_settlement.csv \
  --insurance /app/data/insurance_return.csv \
  --selfpay /app/data/department_self_pay.csv

# Generate HTML report
docker run --rm -v /path/to/data:/app/data medical-insurance-reconciliation \
  --his /app/data/his_settlement.csv \
  --insurance /app/data/insurance_return.csv \
  --selfpay /app/data/department_self_pay.csv \
  --format html

# View help
docker run --rm medical-insurance-reconciliation --help
```

#### Notes

- Use `-v /path/to/data:/app/data` to mount the host's data directory into the container
- Container working directory is `/app`
- Output files are written to `/app/output/` by default (can be mounted out)
- Config files can be mounted via `-v /path/to/config.yaml:/app/config.yaml`

## Quick Start

### 1. Prepare Data

Place the following three CSV files in the `data/` directory:

- `his_settlement.csv`: HIS settlement data
- `insurance_return.csv`: Insurance platform return data
- `department_self_pay.csv`: Department self-pay records

See `data/README.md` for data format requirements.

### 2. Run Comparison

```bash
# CLI output (default)
python -m reconcile --his data/his_settlement.csv --insurance data/insurance_return.csv --selfpay data/department_self_pay.csv

# Generate HTML report
python -m reconcile --his data/his_settlement.csv --insurance data/insurance_return.csv --selfpay data/department_self_pay.csv --format html

# Custom difference rate threshold
python -m reconcile --his data/his_settlement.csv --insurance data/insurance_return.csv --selfpay data/department_self_pay.csv --threshold 0.5
```

### 3. View Output

CLI output example:

```
========== Medical Insurance Triple-Book Comparison Results ==========
Total records: 150
All three books match: 120 (80.0%)
Single book anomaly: 20 (13.3%)
Multiple books anomaly: 10 (6.7%)
Total difference amount: ¥12,345.67

========== Attribution Summary ==========
Interface translation error: 8 records (¥3,210.00)
Platform calculation difference: 15 records (¥6,780.50)
Entry mistake: 7 records (¥2,355.17)
```

HTML report contains:
- Difference overview cards
- Difference detail table (sortable, filterable)
- ECharts visualization charts
- Attribution analysis summary
- Rectification suggestions list

## Command Line Arguments

| Argument | Description | Default |
|----------|-------------|---------|
| `--his` | HIS settlement data file path (CSV/Excel) | Required |
| `--insurance` | Insurance platform return data file path | Required |
| `--selfpay` | Department self-pay record file path | Required |
| `--format` | Output format: `cli` / `html` / `both` | cli |
| `--output-dir` | Output directory | output/ |
| `--threshold` | Difference rate threshold (%), records exceeding this value are marked as different | 1.0 |
| `--filter` | Filter by attribution type (e.g., `DATA_ENTRY_ERROR`) | All |
| `--verbose` | Show detailed output (complete field information) | False |
| `--config` | Config file path (YAML) | default_config.yaml |
| `--log-level` | Log level: `DEBUG` / `INFO` / `WARNING` / `ERROR` | INFO |
| `--diff-detail` | Export difference details to specified file (CSV/Excel) | - |
| `--include-normal` | Include normal records in export (marked as NORMAL) | False |
| `--stats` | Show multi-dimensional statistics view | False |
| `--strict` | Abort execution when data quality issues are severe | False |
| `--no-llm` | Disable LLM attribution draft generation | False |
| `--no-color` | Disable CLI color output | False |

### Usage Examples

```bash
# Basic comparison (CLI output)
python -m reconcile --his data/his.csv --insurance data/ins.csv --selfpay data/self.csv

# Generate HTML report
python -m reconcile --his data/his.csv --insurance data/ins.csv --selfpay data/self.csv --format html

# Output both CLI and HTML
python -m reconcile --his data/his.csv --insurance data/ins.csv --selfpay data/self.csv --format both

# Custom difference rate threshold and output directory
python -m reconcile --his data/his.csv --insurance data/ins.csv --selfpay data/self.csv \
  --threshold 0.5 --output-dir my_output

# Export difference details to Excel
python -m reconcile --his data/his.csv --insurance data/ins.csv --selfpay data/self.csv \
  --diff-detail differences.xlsx --include-normal

# Show statistics view
python -m reconcile --his data/his.csv --insurance data/ins.csv --selfpay data/self.csv --stats

# View detailed logs
python -m reconcile --his data/his.csv --insurance data/ins.csv --selfpay data/self.csv \
  --log-level DEBUG

# Use custom config
python -m reconcile --his data/his.csv --insurance data/ins.csv --selfpay data/self.csv \
  --config my_config.yaml --threshold 0.3

# Filter specific attribution type
python -m reconcile --his data/his.csv --insurance data/ins.csv --selfpay data/self.csv \
  --filter DATA_ENTRY_ERROR

# Strict mode (abort when data issues are severe)
python -m reconcile --his data/his.csv --insurance data/ins.csv --selfpay data/self.csv --strict

# Disable LLM feature
python -m reconcile --his data/his.csv --insurance data/ins.csv --selfpay data/self.csv --no-llm
```

## Configuration File

The configuration file uses YAML format, allowing customization of field mapping relationships, attribution rule parameters, difference rate thresholds, and output format options.

### Complete Configuration Example

```yaml
# Medical Insurance Triple-Book Comparison System Configuration File

# Field Mapping Configuration
field_mapping:
  # HIS settlement data field aliases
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

  # Insurance platform return data field aliases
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

  # Department self-pay record field aliases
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

# Attribution Rules Configuration
attribution_rules:
  # Interface translation error: item name similarity threshold (0-1)
  interface_error_name_match_threshold: 0.8
  # Platform calculation difference: min/max difference rate threshold (%)
  platform_calc_diff_rate_min: 0.1
  platform_calc_diff_rate_max: 5.0
  # Entry mistake: min difference rate threshold (%)
  data_entry_error_rate_min: 5.0
  # 10x/100x relationship threshold
  entry_error_10x_threshold: 9.5
  entry_error_100x_threshold: 95.0

# Comparison Configuration
comparison:
  # Key fields for comparison
  key_fields:
    - patient_id
    - visit_id
    - item_code
  # Difference rate threshold (%)
  suspicious_diff_rate: 0.1    # Suspicious difference rate
  major_diff_rate: 1.0         # Major difference rate
  # Amount precision
  amount_precision: 2

# Output Format Configuration
output:
  report_title: "Medical Insurance Triple-Book Discrepancy Attribution Analysis Report"
  output_dir: "output"
  include_details: true
  cli_format: "table"
  cli_verbose: false
  cli_color: true
```

### Configuration Loading

```bash
# Use default config
python -m reconcile --his data/his.csv --insurance data/ins.csv --selfpay data/self.csv

# Use custom config
python -m reconcile --his data/his.csv --insurance data/ins.csv --selfpay data/self.csv --config my_config.yaml

# Command line arguments override config file settings
python -m reconcile --his data/his.csv --insurance data/ins.csv --selfpay data/self.csv --threshold 0.5 --format html
```

### Field Mapping Description

The system automatically maps different field names from each book to standard fields through field aliases:

| Standard Field | Description | Required |
|---------------|-------------|----------|
| patient_id | Patient unique identifier | Yes |
| visit_id | Visit unique identifier | Yes |
| item_code | Item code | Yes |
| item_name | Item name | No |
| total_amount | Total amount | Yes |
| quantity | Quantity | No |
| unit_price | Unit price | No |
| amount | Detail amount | No |
| department | Department | No |
| visit_date | Visit date | No |
| drg_code | DRG code | No |
| diagnosis | Diagnosis | No |

> Note: `patient_id`, `visit_id`, `item_code`, and `total_amount` are required fields.

## Project Directory Structure

```
medical-insurance-reconciliation-engine/
├── README.md                      # Project documentation
├── requirements.txt               # Python dependencies
├── .gitignore                     # Git ignore config
├── .dockerignore                  # Docker ignore config
├── Dockerfile                     # Docker build file
├── buymeacoffee.png              # Donation image
├── main.py                        # CLI entry script
├── conftest.py                    # pytest config
├── config/
│   ├── default_config.yaml       # Default config file
│   └── config_validator.py        # Config validation script
├── data/
│   ├── README.md                  # Sample data documentation
│   ├── generate_mock_data.py      # Mock data generation script
│   ├── his_settlement.csv         # HIS settlement sample data
│   ├── insurance_return.csv       # Insurance return sample data
│   └── department_self_pay.csv    # Department self-pay sample data
├── src/
│   ├── __init__.py
│   ├── __main__.py                # Module entry
│   ├── runner.py                  # Main flow runner
│   ├── logger.py                  # Logging system
│   ├── cli.py                     # CLI module
│   ├── config/                    # Config management
│   │   ├── __init__.py
│   │   ├── config_loader.py
│   │   └── config_validator.py
│   ├── loaders/                   # Data loaders
│   │   ├── __init__.py
│   │   ├── base_loader.py
│   │   ├── csv_loader.py
│   │   ├── excel_loader.py
│   │   ├── unified_loader.py
│   │   └── data_quality_checker.py
│   ├── models/                    # Data models
│   │   ├── __init__.py
│   │   └── field_mapping.py
│   ├── reconciliation/            # Reconciliation engine
│   │   ├── __init__.py
│   │   ├── comparison_key.py
│   │   ├── triple_comparison_engine.py
│   │   ├── attribution_engine.py
│   │   └── statistics.py
│   ├── reporting/                 # Report generation
│   │   ├── __init__.py
│   │   └── html_generator.py
│   └── llm/                       # LLM integration
│       ├── __init__.py
│       └── llm_generator.py
├── templates/
│   └── report_template.html       # HTML report template
├── output/                        # Output directory
│   └── *.html                     # Generated reports
└── tests/                         # Test directory
    └── test_*.py                  # Unit tests
```

## Output File Description

### CLI Output Format

Default CLI output contains the following sections:

```
========== Medical Insurance Triple-Book Comparison Results ==========
Total records: 150
All three books match: 120 (80.0%)
Single book anomaly: 20 (13.3%)
Multiple books anomaly: 10 (6.7%)
Total difference amount: ¥12,345.67

========== Attribution Summary ==========
Interface translation error: 8 records (¥3,210.00)
Platform calculation difference: 15 records (¥6,780.50)
Entry mistake: 7 records (¥2,355.17)
Unknown cause: 2 records (¥1,000.00)

========== Difference Details ==========
+-------------+----------+------------+------------+------------+--------+----------+
| Patient ID  | Visit ID | HIS Amount | Insurance  | Self-pay   | Diff   | Attribution      |
|             |          |            | Amount     | Amount     | Amount | Type             |
+-------------+----------+------------+------------+------------+--------+------------------+
| P001        | V001     | 1,500.00   | 1,480.00   | 1,480.00   | 20.00  | Platform Calc    |
| P002        | V002     | 2,000.00   | 2,000.00   | 200.00     | 1800.00| Entry Mistake    |
+-------------+----------+------------+------------+------------+--------+------------------+
```

Use `--verbose` parameter to view complete field information.

### HTML Report Structure

Generated HTML report contains the following modules:

1. **Header**: Report title, generation time, data time range
2. **Overview Cards**: Total records, anomaly count, anomaly rate, total difference amount
3. **Difference Distribution Chart**: ECharts pie chart, statistics by attribution type
4. **Amount Difference Bar Chart**: Difference amount distribution by department/ward
5. **Difference Detail Table**: Sortable, filterable, showing complete difference information
6. **Attribution Analysis Summary**: Quantity, amount proportion, and typical cases by attribution type
7. **Rectification Suggestions List**: Suggestions classified by attribution type, with priority (HIGH / MEDIUM / LOW)

HTML report uses responsive layout, supports print-friendly mode, and tables support horizontal scrolling.

### Export File Format

CSV/Excel files exported with `--diff-detail` contain the following fields:

| Field Name | Description |
|------------|-------------|
| patient_id | Patient ID |
| visit_id | Visit ID |
| his_amount | HIS settlement amount |
| insurance_amount | Insurance platform amount |
| selfpay_amount | Department self-pay amount |
| diff_amount | Difference amount |
| diff_rate | Difference rate (%) |
| attribution_type | Attribution type |
| attribution_confidence | Attribution confidence |
| detail_reason | Detailed attribution description |

## Attribution Type Description

| Attribution Type | Description | Typical Characteristics |
|-----------------|-------------|------------------------|
| INTERFACE_TRANSLATION_ERROR | Interface translation error | item_code inconsistent but item_name consistent, coding system difference |
| PLATFORM_CALC_DIFF | Platform calculation difference | DRG weight update causing rate changes, different rounding methods |
| DATA_ENTRY_ERROR | Entry mistake | Decimal point misplaced, units/tens reversed, quantity entry error |
| UNKNOWN | Unknown cause | Requires manual review |

## Data Quality Check

The system automatically checks:

- Missing required fields
- Duplicate record detection
- Date/amount/code format validation
- Anomaly detection (negative amount, zero amount, oversized amount)

## FAQ

### Q1: Runtime prompts "Cannot find field patient_id"?

**A**: Please check if your CSV/Excel file contains the `patient_id` field or its aliases (患者ID, PID, id_card_no, etc.). You can also customize field alias mapping in the configuration file to map your field names to standard field names.

### Q2: All triple-book comparison results show "completely consistent", but I know there are actual differences?

**A**: Possible reasons:
- Difference rate threshold set too high (default 1%), use `--threshold 0.1` to lower the threshold and retry
- item_code inconsistency across three books (e.g., HIS uses internal codes, insurance uses national codes), check field mapping configuration
- Inconsistent data time range, confirm three data files come from the same time period

### Q3: How to handle large data comparison? (e.g., tens of thousands of records)

**A**: Suggestions:
- Use Docker deployment, container resources can be configured as needed
- Batch process: split data by department or month
- Use `--log-level WARNING` to reduce log output
- Directly export CSV format (`--format cli --diff-detail output.csv`) to avoid HTML rendering overhead

### Q4: Attribution results are inaccurate, how to adjust?

**A**: You can adjust attribution rule parameters through the configuration file:
- `interface_error_name_match_threshold`: Name similarity threshold, lowering can increase interface translation error detection sensitivity
- `platform_calc_diff_rate_min/max`: Platform calculation difference rate range
- `data_entry_error_rate_min`: Entry mistake minimum difference rate threshold

### Q5: Charts in HTML report cannot display?

**A**: Check:
- Whether the report file is completely downloaded, ECharts library loads via CDN and requires network connection
- Whether there are cross-origin or CSP restriction errors in browser console
- Try using latest Chrome/Edge version

### Q6: How to disable LLM attribution draft feature?

**A**: Use `--no-llm` parameter to explicitly disable LLM feature. The system will automatically degrade to preset attribution description drafts without blocking the main flow.

### Q7: Config file has syntax errors, how to troubleshoot?

**A**: The system has a built-in config validation script that automatically checks at startup:
- YAML syntax errors
- Missing required config items
- Field mapping completeness
- Circular dependency detection

It is recommended to use `python -m reconcile --help` to verify basic functionality is normal before gradually adjusting the configuration.

### Q8: Cannot find data files inside Docker container?

**A**: Use `-v` parameter to mount the host directory into the container:
```bash
docker run --rm -v /your/local/data:/app/data medical-insurance-reconciliation \
  --his /app/data/his.csv --insurance /app/data/ins.csv --selfpay /app/data/self.csv
```
Ensure container internal and external paths match.

## License

MIT License
