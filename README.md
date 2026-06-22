# 电影票房分账结算系统

端午档三亿票房分账神器 - 自动完成影院、院线、片方、专项基金和服务费之间的层层分账。

## 功能特性

- **多维度分账计算**：先扣国家电影事业发展专项资金（5%）和增值税（6.72%），剩余可分账票房按约定比例在影院、院线、发行方、制片方之间分配
- **灵活的分账规则**：不同影片可配置不同的分账比例和最低发行价保底条款
- **数据清洗**：自动识别并过滤异常记录（票价为负、出票数为零、影片未配置规则、时间格式错误等）
- **多维度过滤**：支持按影片、影院、日期段筛选，可选择是否启用保底条款
- **丰富的输出**：终端概览 + 影片/影院/分账方三类CSV明细与汇总

## 快速开始

### 安装依赖

```bash
pip install -r requirements.txt
```

### 生成测试数据

```bash
python3 generate_test_data.py
```

## 命令行使用

### 1. 运行分账结算（主命令）

```bash
# 完整分账，导出所有报告
python3 main.py run

# 只跑某部片子
python3 main.py run --film "龙凤奇缘"

# 只盯某家影院
python3 main.py run --cinema "万达影城（CBD店）"

# 多部影片 + 多家影院
python3 main.py run -f "龙凤奇缘" -f "星河迷航" -c "万达影城（CBD店）" -c "百老汇影城（万象城店）"

# 框定结算日期段
python3 main.py run --date-start 2026-06-12 --date-end 2026-06-14

# 关闭保底条款计算
python3 main.py run --no-guarantee

# 只打印概览，不导出CSV
python3 main.py run --no-export

# 指定自定义目录
python3 main.py run -s data/sales -r data/rules/share_rules.json -o output
```

### 2. 检查数据质量

```bash
python3 main.py check
```

输出所有异常记录的原因和数量。

### 3. 列出可用资源

```bash
python3 main.py list
```

查看分账规则配置的影片、售票流水中实际包含的影片和影院。

### 4. 验证分账规则

```bash
python3 main.py validate-rules
```

验证分账规则文件的合法性，检查比例是否正确。

## 数据格式

### 售票流水CSV格式

```csv
影片,影院,场次时间,票价,出票张数
龙凤奇缘,万达影城（CBD店）,2026-06-10 19:30:00,45.00,2
```

支持的时间格式：
- `YYYY-MM-DD HH:MM:SS`
- `YYYY-MM-DD HH:MM`
- `YYYY/MM/DD HH:MM:SS`
- `YYYY/MM/DD HH:MM`
- `YYYY.MM.DD HH:MM:SS`
- `YYYY.MM.DD HH:MM`

### 分账规则JSON格式

```json
[
    {
        "film": "龙凤奇缘",
        "special_fund_rate": 0.05,
        "vat_rate": 0.0672,
        "cinema_share": 0.50,
        "theater_chain_share": 0.07,
        "distributor_share": 0.15,
        "producer_share": 0.28,
        "minimum_price": 35.0,
        "has_guarantee": true,
        "guarantee_amount": 50000000.0
    }
]
```

| 字段 | 说明 |
|------|------|
| `film` | 影片名称 |
| `special_fund_rate` | 国家电影事业发展专项资金比例（默认5%） |
| `vat_rate` | 增值税率（默认6.72%） |
| `cinema_share` | 影院分账比例 |
| `theater_chain_share` | 院线分账比例 |
| `distributor_share` | 发行方分账比例 |
| `producer_share` | 制片方分账比例 |
| `minimum_price` | 最低发行价（元），低于此价按此价结算 |
| `has_guarantee` | 是否启用保底条款 |
| `guarantee_amount` | 发行+制片保底金额（元） |

> 注意：影院+院线+发行+制片的分账比例之和必须等于100%

## 分账计算流程

```
总票房
  ├─ 国家电影事业发展专项资金 = 总票房 × 5%
  └─ 扣专项后金额 = 总票房 - 专项基金
      ├─ 增值税 = 扣专项后金额 × 6.72%
      └─ 可分账票房（净票房）= 扣专项后金额 - 增值税
          ├─ 影院分账 = 可分账票房 × 影院比例
          ├─ 院线分账 = 可分账票房 × 院线比例
          ├─ 发行方分账 = 可分账票房 × 发行比例
          └─ 制片方分账 = 可分账票房 × 制片比例
```

### 保底条款

当 `has_guarantee = true` 时，如果发行方+制片方的实际分账低于 `guarantee_amount`，则：
- 差额部分从影院和院线的分账中按比例扣除
- 补发给发行方和制片方，按其分账比例分配

## 异常记录处理

以下情况的记录会被自动过滤，并在结束时统计：

| 异常类型 | 说明 |
|----------|------|
| 票价为负 | 票价 < 0 |
| 出票数为零 | 出票张数 = 0 |
| 出票数为负 | 出票张数 < 0 |
| 影片未配置规则 | 影片不在分账规则表中 |
| 时间格式错误 | 场次时间无法解析 |
| 数值格式错误 | 票价或出票张数不是有效数字 |
| 字段为空 | 影片、影院、场次时间、票价、出票张数任一为空 |

## 输出文件

运行 `run` 命令后，`output/` 目录会生成以下文件：

| 文件名 | 说明 |
|--------|------|
| `影片分账明细.csv` | 每部影片的总票房、各项扣款、各方分账 |
| `影院分账明细.csv` | 按影片+影院维度的分账明细 |
| `分账方汇总.csv` | 各分账方（专项基金、增值税、影院、院线、发行、制片）的汇总金额及按影片拆分 |
| `数据处理统计.csv` | 数据处理统计，包括丢弃原因明细 |

## 项目结构

```
zj-00018-boxoffice/
├── boxoffice/
│   ├── __init__.py
│   ├── models.py          # 数据模型
│   ├── data_loader.py     # 数据读取与清洗
│   ├── accounting.py      # 分账计算引擎
│   ├── report.py          # 报告输出
│   └── cli.py             # 命令行接口
├── data/
│   ├── sales/             # 售票流水CSV
│   │   ├── duanwu_normal.csv
│   │   ├── duanwu_with_errors.csv
│   │   └── duanwu_day1.csv
│   └── rules/             # 分账规则
│       └── share_rules.json
├── output/                # 报告输出目录
├── main.py                # 程序入口
├── generate_test_data.py  # 测试数据生成
├── requirements.txt
└── README.md
```

## 用法示例

### 示例1：完整分账（端午档全量数据）

```bash
python3 main.py run
```

### 示例2：只看《龙凤奇缘》的分账

```bash
python3 main.py run -f "龙凤奇缘" --no-export
```

### 示例3：检查数据质量（故意做错的数据）

先将 `duanwu_with_errors.csv` 复制到单独目录测试：

```bash
mkdir -p data/test_errors
cp data/sales/duanwu_with_errors.csv data/test_errors/
python3 main.py check -s data/test_errors
```

### 示例4：按日期筛选（6月12-14日）

```bash
python3 main.py run --date-start 2026-06-12 --date-end 2026-06-14
```

### 示例5：验证分账规则

```bash
python3 main.py validate-rules
```

## 常见问题

**Q: 分账比例加起来不是100%怎么办？**
A: 程序会在加载规则时进行校验，如比例不匹配会报错并终止。请检查 `share_rules.json` 中的配置。

**Q: 最低发行价是怎么计算的？**
A: 如果某条记录的票价低于该影片的最低发行价，系统会自动按最低发行价计算分账，但原始记录中的票价保持不变。

**Q: 保底补差的钱从哪里来？**
A: 从影院和院线的分账中按其分账比例扣除，补给发行方和制片方。
