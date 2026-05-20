import { useState, useEffect, useMemo } from "react";
import { api } from "@/api/client";
import type { BacktestMetrics, BacktestTrade, PortfolioItem } from "@/types/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/Card";
import { Button } from "@/components/ui/Button";
import { Input } from "@/components/ui/Input";
import type { EChartsOption } from "echarts";
import { useECharts } from "@/hooks/useECharts";
import Joyride, { ACTIONS, EVENTS, STATUS } from "react-joyride";
import type { CallBackProps, Step } from "react-joyride";

const TOUR_STEPS: Step[] = [
  { target: "[data-tour='strategy-select']", content: "选择一个交易策略，每个策略代表一种选股和买卖规则。", placement: "right", disableBeacon: true },
  { target: "[data-tour='stock-codes']", content: "输入要回测的股票代码，多个代码用英文逗号分隔。代码格式示例：000001（平安银行）、600519（贵州茅台）。", placement: "right" },
  { target: "[data-tour='date-range']", content: "选择回测的时间范围。系统会自动填入最近一年的数据。注意：只有数据已同步的时间段才能回测。", placement: "top" },
  { target: "[data-tour='initial-cash']", content: "设置初始资金，这是回测账户的起始金额。系统会模拟股票买卖从这里开始计算收益。", placement: "right" },
  { target: "[data-tour='strategy-params']", content: "调整策略参数。不同策略有不同的参数——比如双均线策略需要设置快线和慢线的周期数。参数越小反应越灵敏，但也可能产生更多假信号。", placement: "right" },
  { target: "[data-tour='run-button']", content: "一切就绪后点击这里运行回测！系统会用历史数据模拟策略表现，可能需要等待几秒钟。", placement: "top" },
  { target: "[data-tour='metrics']", content: "回测完成后，这里显示绩效指标：总收益率、年化收益率、夏普比率、最大回撤、胜率。", placement: "bottom" },
  { target: "[data-tour='equity-chart']", content: "净值曲线展示了账户价值随时间的变化。红色表示盈利，绿色表示亏损。", placement: "left" },
  { target: "[data-tour='drawdown-chart']", content: "回撤曲线显示从历史高点回落了多少。越深说明策略最大亏损越严重。", placement: "left" },
  { target: "[data-tour='trade-table']", content: "交易记录列出所有买卖操作，包含日期、价格、数量和手续费。", placement: "left" },
  { target: "[data-tour='history']", content: "历史记录保存了每次回测的结果。点击可以直接加载之前的配置。", placement: "right" },
];

const STRATEGY_PARAMS: Record<string, Array<{ key: string; label: string; default: number }>> = {
  "双均线策略": [
    { key: "fast_ma", label: "快线周期", default: 5 },
    { key: "slow_ma", label: "慢线周期", default: 20 },
  ],
  "RSI策略": [
    { key: "period", label: "RSI周期", default: 14 },
    { key: "oversold", label: "超卖线", default: 30 },
    { key: "overbought", label: "超买线", default: 70 },
  ],
  "MACD策略": [
    { key: "fast", label: "快线", default: 12 },
    { key: "slow", label: "慢线", default: 26 },
    { key: "signal", label: "信号线", default: 9 },
  ],
  "买入持有策略": [],
};

function formatPercent(v: number) {
  return `${(v * 100).toFixed(2)}%`;
}

function MetricCard({ label, value, suffix = "", color = "" }: { label: string; value: string; suffix?: string; color?: string }) {
  return (
    <div className="relative overflow-hidden rounded-lg border border-border/60 bg-card/80 p-4">
      <div className="text-xs text-muted-foreground mb-1.5 uppercase tracking-wider">{label}</div>
      <div className={`text-lg font-bold font-data ${color}`}>{value}{suffix}</div>
    </div>
  );
}

interface HistoryItem {
  backtest_id: string;
  strategy_id: string;
  stock_code: string;
  start_date: string;
  end_date: string;
  total_return: number;
  created_at: string;
}

export default function Backtest() {
  const [strategies, setStrategies] = useState<string[]>([]);
  const [selectedStrategy, setSelectedStrategy] = useState("");
  const [codes, setCodes] = useState("000001,600519");
  const [startDate, setStartDate] = useState(() => {
    const d = new Date();
    d.setFullYear(d.getFullYear() - 1);
    return d.toISOString().slice(0, 10);
  });
  const [endDate, setEndDate] = useState(() => new Date().toISOString().slice(0, 10));
  const [initialCash, setInitialCash] = useState("100000");
  const [strategyParams, setStrategyParams] = useState<Record<string, number>>({});
  const [history, setHistory] = useState<HistoryItem[]>([]);

  const [running, setRunning] = useState(false);
  const [error, setError] = useState("");
  const [portfolio, setPortfolio] = useState<PortfolioItem[]>([]);
  const [trades, setTrades] = useState<BacktestTrade[]>([]);
  const [metrics, setMetrics] = useState<BacktestMetrics | null>(null);

  const [tourRunning, setTourRunning] = useState(false);
  const [tourStepIndex, setTourStepIndex] = useState(0);

  useEffect(() => {
    api.backtest.getStrategies().then(res => {
      const list = res.data.strategies;
      setStrategies(list);
      if (list.length > 0 && !selectedStrategy) setSelectedStrategy(list[0]);
    }).catch(() => {});
    api.backtest.getHistory().then(res => setHistory(res.data)).catch(() => {});
  }, []);

  useEffect(() => {
    const paramsConfig = STRATEGY_PARAMS[selectedStrategy] || [];
    const defaults: Record<string, number> = {};
    paramsConfig.forEach(p => { defaults[p.key] = p.default; });
    setStrategyParams(defaults);
  }, [selectedStrategy]);

  const equityOption: EChartsOption | null = useMemo(() => {
    if (portfolio.length === 0) return null;
    return {
      tooltip: { trigger: "axis" },
      xAxis: { type: "category", data: portfolio.map(p => p.date), boundaryGap: false },
      yAxis: { type: "value", name: "净值" },
      series: [{
        name: "组合净值", type: "line", data: portfolio.map(p => p.value),
        smooth: true, areaStyle: { opacity: 0.08, color: "#d4a843" },
        lineStyle: { width: 2, color: "#d4a843" }, itemStyle: { color: "#d4a843" },
      }],
      grid: { left: 60, right: 20, top: 10, bottom: 30 },
    };
  }, [portfolio]);

  const drawdownOption: EChartsOption | null = useMemo(() => {
    if (portfolio.length === 0) return null;
    const values = portfolio.map(p => p.value);
    let peak = values[0];
    const drawdowns = values.map(v => {
      if (v > peak) peak = v;
      return (v - peak) / peak * 100;
    });
    return {
      tooltip: { trigger: "axis" },
      xAxis: { type: "category", data: portfolio.map(p => p.date), boundaryGap: false },
      yAxis: { type: "value", name: "回撤(%)", axisLabel: { formatter: "{value}%" } },
      series: [{
        name: "回撤", type: "line", data: drawdowns,
        smooth: true, areaStyle: { opacity: 0.15, color: "#ef4444" },
        lineStyle: { width: 2, color: "#ef4444" },
        itemStyle: { color: "#ef4444" },
      }],
      grid: { left: 60, right: 20, top: 10, bottom: 30 },
    };
  }, [portfolio]);

  const equityRef = useECharts(equityOption);
  const drawdownRef = useECharts(drawdownOption);

  function handleJoyrideCallback(data: CallBackProps) {
    const { action, index, status, type } = data;
    if (type === EVENTS.STEP_AFTER || type === EVENTS.TARGET_NOT_FOUND) {
      setTourStepIndex(index + (action === ACTIONS.PREV ? -1 : 1));
    }
    if (status === STATUS.FINISHED || status === STATUS.SKIPPED) {
      setTourRunning(false);
    }
  }

  async function runBacktest() {
    setRunning(true);
    setError("");
    try {
      const res = await api.backtest.run({
        strategy_name: selectedStrategy,
        codes: codes.split(",").map(c => c.trim()).filter(Boolean),
        initial_cash: parseFloat(initialCash),
        start_date: startDate,
        end_date: endDate,
        params: strategyParams,
      });
      setPortfolio(res.data.portfolio);
      setTrades(res.data.trades);
      setMetrics(res.data.metrics);
      api.backtest.getHistory().then(r => setHistory(r.data)).catch(() => {});
    } catch (e) {
      setError(e instanceof Error ? e.message : "回测执行失败");
    } finally {
      setRunning(false);
    }
  }

  return (
    <>
      <Joyride
        steps={TOUR_STEPS}
        run={tourRunning}
        stepIndex={tourStepIndex}
        continuous
        showSkipButton
        showProgress
        locale={{ back: "上一步", close: "关闭", last: "完成", next: "下一步", skip: "跳过" }}
        callback={handleJoyrideCallback}
        styles={{
          options: { arrowColor: "#111827", overlayColor: "rgba(0, 0, 0, 0.6)" },
          tooltip: { borderRadius: 8, padding: 16, backgroundColor: "#1a2332", color: "#e2e8f0" },
          tooltipContainer: { textAlign: "left" },
        }}
      />

      <div className="flex gap-5" style={{ minHeight: "calc(100vh - 120px)" }}>
        {/* 左侧配置面板 */}
        <div className="w-72 shrink-0 space-y-4">
          <Card>
            <CardHeader className="flex flex-row items-center justify-between pb-3">
              <CardTitle className="text-sm">策略配置</CardTitle>
              <button
                onClick={() => setTourRunning(true)}
                className="text-xs text-gold hover:text-gold/80 border border-gold/30 rounded px-2 py-0.5 transition-colors"
                title="新手教程"
              >
                ？
              </button>
            </CardHeader>
            <CardContent className="space-y-3">
              <div data-tour="strategy-select">
                <label className="text-xs text-muted-foreground mb-1 block">策略</label>
                <select
                  className="w-full border border-border/60 rounded-md px-3 py-2 text-sm bg-secondary/50 text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-gold/40"
                  value={selectedStrategy}
                  onChange={e => setSelectedStrategy(e.target.value)}
                >
                  {strategies.map(s => <option key={s} value={s}>{s}</option>)}
                </select>
              </div>

              <div data-tour="stock-codes">
                <label className="text-xs text-muted-foreground mb-1 block">股票代码</label>
                <Input value={codes} onChange={e => setCodes(e.target.value)} placeholder="000001,600519" />
              </div>

              <div className="grid grid-cols-2 gap-2" data-tour="date-range">
                <div>
                  <label className="text-xs text-muted-foreground mb-1 block">开始</label>
                  <Input type="date" value={startDate} onChange={e => setStartDate(e.target.value)} />
                </div>
                <div>
                  <label className="text-xs text-muted-foreground mb-1 block">结束</label>
                  <Input type="date" value={endDate} onChange={e => setEndDate(e.target.value)} />
                </div>
              </div>

              <div data-tour="initial-cash">
                <label className="text-xs text-muted-foreground mb-1 block">初始资金</label>
                <Input type="number" value={initialCash} onChange={e => setInitialCash(e.target.value)} />
              </div>

              {STRATEGY_PARAMS[selectedStrategy]?.length > 0 && (
                <div data-tour="strategy-params">
                  <label className="text-xs text-muted-foreground mb-1 block">策略参数</label>
                  <div className="space-y-2">
                    {STRATEGY_PARAMS[selectedStrategy].map(p => (
                      <div key={p.key} className="flex items-center gap-2">
                        <span className="text-xs text-muted-foreground w-14">{p.label}</span>
                        <Input
                          type="number"
                          value={strategyParams[p.key] ?? p.default}
                          onChange={e => setStrategyParams(prev => ({ ...prev, [p.key]: Number(e.target.value) }))}
                        />
                      </div>
                    ))}
                  </div>
                </div>
              )}

              <Button
                data-tour="run-button"
                onClick={runBacktest}
                disabled={running}
                className="w-full"
              >
                {running ? "回测中..." : "运行回测"}
              </Button>

              {error && <div className="text-stock-up text-sm">{error}</div>}
            </CardContent>
          </Card>

          {history.length > 0 && (
            <Card data-tour="history">
              <CardHeader className="pb-3"><CardTitle className="text-sm">历史记录</CardTitle></CardHeader>
              <CardContent>
                <div className="space-y-2 max-h-60 overflow-y-auto">
                  {history.slice(0, 10).map(h => (
                    <div key={h.backtest_id} className="text-xs border border-border/40 rounded-lg p-2.5 cursor-pointer hover:bg-muted/30 hover:border-gold/20 transition-colors"
                      onClick={() => {
                        setSelectedStrategy(h.strategy_id);
                        setCodes(h.stock_code);
                        setStartDate(h.start_date);
                        setEndDate(h.end_date);
                      }}>
                      <div className="font-medium text-foreground">{h.strategy_id}</div>
                      <div className="text-muted-foreground font-data mt-0.5">{h.stock_code} | {h.start_date} ~ {h.end_date}</div>
                      <div className={`font-data font-medium mt-0.5 ${h.total_return >= 0 ? "text-stock-up" : "text-stock-down"}`}>
                        收益: {formatPercent(h.total_return)}
                      </div>
                    </div>
                  ))}
                </div>
              </CardContent>
            </Card>
          )}
        </div>

        {/* 右侧结果区 */}
        <div className="flex-1 space-y-4 overflow-y-auto">
          {!metrics && !running && (
            <div className="flex items-center justify-center h-64 text-muted-foreground text-sm">
              请在左侧配置参数并点击"运行回测"
            </div>
          )}

          {metrics && (
            <>
              <div className="grid grid-cols-5 gap-3" data-tour="metrics">
                <MetricCard label="总收益率" value={formatPercent(metrics.total_return)}
                  color={metrics.total_return >= 0 ? "text-stock-up" : "text-stock-down"} />
                <MetricCard label="年化收益率" value={formatPercent(metrics.annual_return)}
                  color={metrics.annual_return >= 0 ? "text-stock-up" : "text-stock-down"} />
                <MetricCard label="最大回撤" value={formatPercent(metrics.max_drawdown)} color="text-stock-up" />
                <MetricCard label="夏普比率" value={metrics.sharpe_ratio.toFixed(2)} color="text-gold" />
                <MetricCard label="胜率" value={formatPercent(metrics.win_rate)} />
              </div>

              <Card data-tour="equity-chart">
                <CardHeader className="pb-2"><CardTitle className="text-sm text-muted-foreground">净值曲线</CardTitle></CardHeader>
                <CardContent><div ref={equityRef} className="w-full h-64" /></CardContent>
              </Card>

              <Card data-tour="drawdown-chart">
                <CardHeader className="pb-2"><CardTitle className="text-sm text-muted-foreground">回撤曲线</CardTitle></CardHeader>
                <CardContent><div ref={drawdownRef} className="w-full h-52" /></CardContent>
              </Card>

              {trades.length > 0 && (
                <Card data-tour="trade-table">
                  <CardHeader className="pb-2">
                    <CardTitle className="text-sm text-muted-foreground">交易记录 ({trades.length} 笔)</CardTitle>
                  </CardHeader>
                  <CardContent>
                    <div className="overflow-x-auto">
                      <table className="w-full text-sm">
                        <thead>
                          <tr className="border-b border-border/60 text-xs text-muted-foreground uppercase tracking-wider">
                            <th className="text-left py-2 font-medium">日期</th>
                            <th className="text-left py-2 font-medium">代码</th>
                            <th className="text-left py-2 font-medium">方向</th>
                            <th className="text-right py-2 font-medium">价格</th>
                            <th className="text-right py-2 font-medium">数量</th>
                            <th className="text-right py-2 font-medium">佣金</th>
                            <th className="text-right py-2 font-medium">印花税</th>
                          </tr>
                        </thead>
                        <tbody>
                          {trades.map((trade, i) => (
                            <tr key={`${trade.date}-${trade.code}-${trade.action}-${i}`} className="border-b border-border/30 hover:bg-muted/20 transition-colors">
                              <td className="py-2 font-data">{trade.date}</td>
                              <td className="py-2 font-data">{trade.code}</td>
                              <td className={trade.action === "BUY" ? "text-stock-up font-medium" : "text-stock-down font-medium"}>
                                {trade.action === "BUY" ? "买入" : "卖出"}
                              </td>
                              <td className="text-right font-data">{trade.price.toFixed(2)}</td>
                              <td className="text-right font-data">{trade.shares}</td>
                              <td className="text-right font-data text-muted-foreground">{trade.commission.toFixed(2)}</td>
                              <td className="text-right font-data text-muted-foreground">{trade.stamp_duty.toFixed(2)}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </CardContent>
                </Card>
              )}
            </>
          )}
        </div>
      </div>
    </>
  );
}
