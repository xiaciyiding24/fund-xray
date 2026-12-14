# 天天基金/东财数据接口速查

## pingzhongdata（基金主档案）

`http://fund.eastmoney.com/pingzhongdata/{code}.js`

JS 变量（键带引号，可 JSON 解析）：
- `fS_name` 基金名 / `fS_code` 代码
- `fund_sourceRate` 原申购费 / `fund_Rate` 综合费率(%) / `fund_minsg` 起购
- `syl_1y / syl_3y / syl_6y / syl_1n`：近1月/3月/6月/1年 收益率(%)
- `Data_netWorthTrend`：单位净值 `[{x:毫秒时间戳,y:净值,equityReturn:日涨跌%,unitMoney}]`
- `Data_ACWorthTrend`：累计净值 `[[ts, acc], ...]`
- `Data_currentFundManager`：现任经理 `[{id,name,pic,workTime,fundSize,fundCompany}]`
- `Data_fluctuationScale`：规模变动 `[{x,y(亿份)}]`
- `Data_personHold`：内部持有比例 `[{x,y(%)}]`
- `Data_assetAllocation`：资产配置（股票/债券/现金占净比）
- `Data_fundSharesPositions`：股票仓位测算

坑：字段可能整段缺失（新基金/ETF）；时间戳取 13:00 转 YYYY-MM-DD 自然日。

## fundgz 实时估值

`http://fundgz.1234567.com.cn/js/{code}.js` → `jsonpgz({"fundcode","name","jzrq","dwjz","gsz","gszzl","gztime"});`
JSONP 外壳需剥离；收盘后 gztime 为最后一次估算。

## F10 页面

- 概况 `http://fundf10.eastmoney.com/jbgk_{code}.html`：`<th>字段</th><td>值</td>` 表格，含 基金类型/成立日期,规模/管理费率/托管费率/销售服务费率/**业绩比较基准**。
- 经理变动 `http://fundf10.eastmoney.com/jjjl_{code}.html`：任职记录表（起始期/截止期/基金经理/任职期间/任职回报）。截止期为空 = 在任。
- 持仓 `FundArchivesDatas.aspx?type=jjcc&code={code}&topline=10&year={year}&month=3,6,9,12`：JS 变量 apidata 含 HTML 表，`<tr class="titles">` 分季度块。
- 持有人结构 `FundArchivesDatas.aspx?type=cyrjg&code={code}`（改版需复核）。

## 排行/搜索

- 搜索 API（jsonp）：`https://search-api-web.eastmoney.com/search/jsonp?cb=cb&param={json}`，
  param.type=["cmsArticleWebOld"]，返回 data.cmsArticleWebOld[{title,content,date,mediaName,url}]。媒体/政策新闻通用。
- 要闻列表：`https://np-weblist.eastmoney.com/comm/web/getNewsByColumns?column=350&...`（基金/财经专栏）。
- 指数日线直连：`https://push2his.eastmoney.com/api/qt/stock/kline/get?secid={1.沪|0.深}{code}&fields2=f51,f53&klt=101&fqt=0&beg=&end=`，klines "date,close" 逗号串。
- 指数快照：`https://push2.eastmoney.com/api/qt/ulist.np/get?secids=&fields=f2,f3,f12,f14&fltt=2`。

## 腾讯 ifzq（第三源，请求必须带日期参数）

- 指数/ETF K线：`https://web.ifzq.gtimg.cn/appstock/app/fqkline/get?param=sh000300,day,{start},{end},640,qfq`
  → data[sym].qfqday/day，行 [date, open, close, high, low, volume]。
- Referer 建议 `https://gu.qq.com/`；东财限流时 akshare 常同死，此源为最终兜底。

## 股吧（基金吧）

`http://guba.eastmoney.com/list,of{code}.html`
- 帖子行：`<a title="标题" href="/news,of{code},{post_id}.html">`；改版时抓 title 属性退化方案。
- 抓取纪律：随机 UA + 同域最小间隔 0.5-1.5s，只抓第一页。

## 乐咕（估值分位，同源纪律）

akshare `stock_index_pe_lg(symbol="沪深300")` → 全历史滚动 PE。
**纪律**：现值取序列最后一行，分位只在本序列内计算（rank-based：`below + 0.5*equal / n`）；中证官方 `stock_zh_index_value_csindex` 现值与乐咕同日可差 30%+，禁止混算。
