# USDA PSD 全球农产品供需数据看板

纯静态交互看板：基于 USDA FAS **PSD Online 全量数据库**（63 个农产品品类 × 214 个国家/地区 × 1960 至今），
支持时间序列、季节图（年份叠加）、估计值月度修订轨迹与多指标双轴分析。

**线上演示**：https://ffauljydulz7q.kimi.page

## 功能

- **品类/国家/指标多选**：谷物、油籽、蛋白粕、植物油、畜牧乳品、糖咖棉、果蔬坚果 7 组；
  国家含「全球」合计（内置模式为防重复计算加总，实时模式为 USDA 官方合计）
- **多指标同图**：如 产量 + 收获面积 + 单产，不同单位自动分配左右双轴
- **季节图**：x 轴日历月、每个年份一条阶梯线，按各国市场年度起点月映射（美豆 9 月、巴西大豆 2 月且
  MY 第二年起算、美国小麦 6 月等，USDA 公布口径）
- **月度修订轨迹**：同一市场年度估计值在最近 12 次 WASDE 发布之间的逐期调整（实时 API）
- **预测值视觉识别**：最新市场年度以虚线段/空心点/斜纹柱区分
- **衍生指标**：库存消费比 = 期末库存 ÷（国内消费 + 出口）
- **双数据源**：内置数据包（默认，秒开）/ 实时 API（与官网同步）随时切换；API 不可用自动回退

## 本地使用

直接双击 `index.html` 即可使用（数据与 ECharts 本地化；若缺 `assets/echarts.min.js` 会自动回退 CDN）。

或起一个静态服务器：

```bash
npm install
npm run dev        # vite
```

## 数据更新（重新生成内置数据包）

```bash
# 1. 下载全量包（ETag 检测更新、断点续传）
python scripts/fetch_psd.py --dest .

# 2. 准确性核验：schema/唯一性/供需恒等式/锚点值/行数
python scripts/verify_data.py psd_alldata.csv --prev-rows <上版行数>

# 3. 与官网 API 随机抽样对账
python scripts/psd_api.py spot-check psd_alldata.csv --n 6

# 4. 重建 data/*.js
python scripts/build_data.py psd_alldata.csv data
```

`data/*.js` 由 GitHub Actions 自动生成（见下），本地需要时重跑以上步骤即可。

## 云端自动更新（GitHub Actions + Pages）

`.github/workflows/update-data.yml`：每周二（北京 09:23）自动下载 USDA 最新全量包 →
核验 → 与官网 API 对账 → 重建 `data/*.js` → 提交回仓库，也可在 Actions 页手动触发。

开通 GitHub Pages（Settings → Pages → Source 选 `main` 分支根目录）后，仓库即是一个
**自动更新的在线看板**（数据文件由 CI 生成，无需本地任务）。首次使用前可在 Actions 页
手动跑一次 `Update PSD data` 生成数据。

## 架构

- 纯 HTML + ECharts，无构建依赖；数据按品类拆成 JS 文件按需加载
- 实时模式直接调用 USDA 网站内部接口 `PSDOnlineApi`（免 key、CORS 已放开），
  负载格式见 `scripts/psd_api.py`；注意单次响应约 50 行上限，批量查询按 ~40 国分块
- 全球加总防重复计算：EU-15/EU-25/欧盟、苏联/俄罗斯/白俄罗斯、前后南斯拉夫等继承实体
  在重叠年份只取其一；单产类指标不加总（全球单产 = 全球产量/全球面积）

## 许可

数据：USDA 公共数据。代码：MIT。
