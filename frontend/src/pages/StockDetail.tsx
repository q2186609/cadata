import { useState, useEffect, useRef, useMemo } from "react";
import { api } from "@/api/client";
import type { KlineItem, MoneyFlowItem } from "@/types/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/Card";
import { Button } from "@/components/ui/Button";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/Select";
import { ChevronLeft, ChevronRight } from "lucide-react";
import {
  createChart,
  CandlestickSeries,
  type IChartApi,
  type ISeriesApi,
  type CandlestickData,
  type Time,
} from "lightweight-charts";
import { useECharts, getLightweightChartsTheme } from "@/hooks/useECharts";
import { useTheme } from "@/hooks/useTheme";
import type { EChartsOption } from "echarts";

const fmtDate = (d: Date): string => d.toISOString().slice(0, 10);

function getDateRange(dataType: string, offset: number): { start: string; end: string } {
  const now = new Date();

  switch (dataType) {
    case "minute_5": {
      const target = new Date(now);
      target.setDate(target.getDate() - Math.abs(offset));
      const day = fmtDate(target);
      return { start: day, end: day };
    }
    case "daily": {
      const windowEnd = new Date(now);
      windowEnd.setDate(windowEnd.getDate() - offset);
      const windowStart = new Date(windowEnd);
      windowStart.setDate(windowStart.getDate() - 30);
      return { start: fmtDate(windowStart), end: fmtDate(windowEnd) };
    }
    case "weekly": {
      const windowEnd = new Date(now);
      windowEnd.setDate(windowEnd.getDate() - offset * 7);
      const windowStart = new Date(windowEnd);
      windowStart.setDate(windowStart.getDate() - 30 * 7);
      return { start: fmtDate(windowStart), end: fmtDate(windowEnd) };
    }
    case "monthly": {
      const windowEnd = new Date(now);
      windowEnd.setMonth(windowEnd.getMonth() - offset);
      const windowStart = new Date(windowEnd);
      windowStart.setMonth(windowStart.getMonth() - 12);
      return { start: fmtDate(windowStart), end: fmtDate(windowEnd) };
    }
    default:
      return { start: "", end: "" };
  }
}

function getStep(dataType: string): number {
  switch (dataType) {
    case "minute_5": return 1;
    case "daily": return 30;
    case "weekly": return 30;
    case "monthly": return 12;
    default: return 1;
  }
}

function getDateLabel(dataType: string, offset: number): string {
  const { start, end } = getDateRange(dataType, offset);
  if (dataType === "minute_5") return start;
  return `${start} ~ ${end}`;
}

function formatFlow(v: number): string {
  if (Math.abs(v) >= 1e8) return `${(v / 1e8).toFixed(2)}亿`;
  if (Math.abs(v) >= 1e4) return `${(v / 1e4).toFixed(2)}万`;
  return v.toFixed(2);
}

export default function StockDetail() {
  const [selectedCode, setSelectedCode] = useState("000001");
  const [dataType, setDataType] = useState("minute_5");
  const [klineData, setKlineData] = useState<KlineItem[]>([]);
  const [moneyFlowData, setMoneyFlowData] = useState<MoneyFlowItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [pageOffset, setPageOffset] = useState(0);

  const chartContainerRef = useRef<HTMLDivElement>(null);
  const chartRef = useRef<IChartApi | null>(null);
  const candlestickSeriesRef = useRef<ISeriesApi<"Candlestick"> | null>(null);
  const { resolvedTheme } = useTheme();

  const dateLabel = useMemo(() => getDateLabel(dataType, pageOffset), [dataType, pageOffset]);

  useEffect(() => {
    const container = chartContainerRef.current;
    if (!container) return;

    const lwTheme = getLightweightChartsTheme(resolvedTheme);

    const chart = createChart(container, {
      ...lwTheme,
      width: container.clientWidth,
      height: 420,
    });

    const candlestickSeries = chart.addSeries(CandlestickSeries, {
      upColor: "#ef4444",
      downColor: "#22c55e",
      borderUpColor: "#ef4444",
      borderDownColor: "#22c55e",
      wickUpColor: "#ef4444",
      wickDownColor: "#22c55e",
    });

    chartRef.current = chart;
    candlestickSeriesRef.current = candlestickSeries;

    const handleResize = () => {
      if (container && chartRef.current) {
        chartRef.current.applyOptions({
          width: container.clientWidth,
        });
      }
    };

    window.addEventListener("resize", handleResize);

    return () => {
      window.removeEventListener("resize", handleResize);
      chart.remove();
    };
  }, [resolvedTheme]);

  async function loadKlineData() {
    setLoading(true);
    try {
      const isMinute = dataType.startsWith("minute_");
      let url: string;
      if (isMinute) {
        const { start } = getDateRange(dataType, pageOffset);
        url = `/kline/${selectedCode}?data_type=${dataType}&date=${start}`;
      } else {
        const { start, end } = getDateRange(dataType, pageOffset);
        url = `/kline/${selectedCode}?data_type=${dataType}&start_date=${start}&end_date=${end}`;
      }
      const response = await api.get<{ stock_code: string; data_type: string; data: KlineItem[] }>(url);
      setKlineData(response.data.data);
    } catch (error) {
      console.error("Failed to load kline data:", error);
      setKlineData([]);
    } finally {
      setLoading(false);
    }
  }

  async function loadMoneyFlowData() {
    try {
      const isMinute = dataType.startsWith("minute_");
      let url: string;
      if (isMinute) {
        const { start } = getDateRange(dataType, pageOffset);
        url = `/kline/${selectedCode}?data_type=money_flow&date=${start}`;
      } else {
        const { start, end } = getDateRange(dataType, pageOffset);
        url = `/kline/${selectedCode}?data_type=money_flow&start_date=${start}&end_date=${end}`;
      }
      const response = await api.get<{ stock_code: string; data_type: string; data: MoneyFlowItem[] }>(url);
      if (response.data.data && response.data.data.length > 0) {
        setMoneyFlowData(response.data.data);
      } else {
        setMoneyFlowData([]);
      }
    } catch (error) {
      console.error("Failed to load money flow data:", error);
      setMoneyFlowData([]);
    }
  }

  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(() => {
    setPageOffset(0);
  }, [selectedCode, dataType]);

  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(() => {
    loadKlineData();
    loadMoneyFlowData();
  }, [selectedCode, dataType, pageOffset]);

  useEffect(() => {
    if (klineData.length > 0 && candlestickSeriesRef.current) {
      const isMinute = dataType.startsWith("minute_");
      const chartData: CandlestickData<Time>[] = klineData.map(item => ({
        time: (isMinute
          ? Math.floor(new Date(item.date.replace(" ", "T") + "Z").getTime() / 1000)
          : item.date) as Time,
        open: item.open,
        high: item.high,
        low: item.low,
        close: item.close,
      }));
      candlestickSeriesRef.current.setData(chartData);
      chartRef.current?.timeScale().applyOptions({
        timeVisible: isMinute,
        secondsVisible: false,
      });
      chartRef.current?.timeScale().fitContent();
    }
  }, [klineData, dataType]);

  const moneyFlowOption: EChartsOption | null = useMemo(() => {
    if (moneyFlowData.length === 0) return null;

    const dates = moneyFlowData.map(d => d.date);
    const inflowData = moneyFlowData.map(d => d.inflow);
    const outflowData = moneyFlowData.map(d => -d.small_inflow - d.retail);

    return {
      tooltip: {
        trigger: "axis",
        formatter: (params: unknown) => {
          const pList = params as Array<{ name: string; seriesName: string; value: number }>;
          if (!Array.isArray(pList) || pList.length === 0) return "";
          const p = pList[0];
          return `${p.name}<br/>${p.seriesName}: ${formatFlow(p.value)}`;
        },
      },
      legend: { data: ["主力净流入", "散户净流出"] },
      xAxis: { type: "category", data: dates },
      yAxis: {
        type: "value",
        axisLabel: { formatter: (v: number) => formatFlow(v) },
      },
      series: [
        {
          name: "主力净流入",
          type: "bar",
          data: inflowData,
          itemStyle: { color: "#ef4444" },
        },
        {
          name: "散户净流出",
          type: "bar",
          data: outflowData,
          itemStyle: { color: "#22c55e" },
        },
      ],
      grid: { left: 60, right: 20, top: 40, bottom: 30 },
    };
  }, [moneyFlowData]);

  const moneyFlowRef = useECharts(moneyFlowOption);

  function handlePrev() {
    const step = getStep(dataType);
    setPageOffset(p => Math.max(0, p - step));
  }

  function handleNext() {
    const step = getStep(dataType);
    setPageOffset(p => p + step);
  }

  const lastKline = klineData[klineData.length - 1];
  const priceChange = lastKline ? lastKline.close - lastKline.open : 0;
  const isUp = priceChange >= 0;

  return (
    <div className="space-y-5">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-bold text-foreground">股票详情</h1>
          <p className="text-sm text-muted-foreground mt-0.5">K线走势与资金流向分析</p>
        </div>
        <div className="flex items-center gap-3">
          <div className="w-40">
            <Select value={selectedCode} onValueChange={setSelectedCode}>
              <SelectTrigger>
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="000001">平安银行</SelectItem>
                <SelectItem value="600519">贵州茅台</SelectItem>
                <SelectItem value="600000">浦发银行</SelectItem>
                <SelectItem value="000002">万科A</SelectItem>
              </SelectContent>
            </Select>
          </div>
          <div className="w-32">
            <Select value={dataType} onValueChange={setDataType}>
              <SelectTrigger>
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="minute_5">5分钟线</SelectItem>
                <SelectItem value="daily">日线</SelectItem>
                <SelectItem value="weekly">周线</SelectItem>
                <SelectItem value="monthly">月线</SelectItem>
              </SelectContent>
            </Select>
          </div>
        </div>
      </div>

      {loading && (
        <div className="h-8 flex items-center justify-center text-muted-foreground text-sm">加载中...</div>
      )}

      {/* K线图 */}
      <Card>
        <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
          <CardTitle className="flex items-center gap-2">
            <span className="font-data text-gold">{selectedCode}</span>
            <span className="text-muted-foreground font-normal">K线走势</span>
          </CardTitle>
          <div className="flex items-center gap-2">
            <Button variant="outline" size="icon" className="h-7 w-7" onClick={handlePrev} title="上一页">
              <ChevronLeft className="h-3.5 w-3.5" />
            </Button>
            <span className="text-xs font-data text-muted-foreground min-w-[200px] text-center select-none">
              {dateLabel}
            </span>
            <Button variant="outline" size="icon" className="h-7 w-7" onClick={handleNext} title="下一页">
              <ChevronRight className="h-3.5 w-3.5" />
            </Button>
            {pageOffset !== 0 && (
              <Button variant="outline" size="sm" className="h-7 text-xs" onClick={() => setPageOffset(0)}>
                最新
              </Button>
            )}
          </div>
        </CardHeader>
        <CardContent>
          <div ref={chartContainerRef} className="w-full h-[420px]" />
        </CardContent>
      </Card>

      {/* 价格统计 */}
      {lastKline && (
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
          <div className="relative overflow-hidden rounded-lg border border-border/60 bg-card/80 p-4">
            <div className="absolute top-0 left-0 w-0.5 h-full bg-gold" />
            <div className="text-xs text-muted-foreground mb-1">最新价</div>
            <div className={`text-xl font-bold font-data ${isUp ? "text-stock-up" : "text-stock-down"}`}>
              {lastKline.close.toFixed(2)}
            </div>
          </div>
          <div className="relative overflow-hidden rounded-lg border border-border/60 bg-card/80 p-4">
            <div className="absolute top-0 left-0 w-0.5 h-full bg-stock-up" />
            <div className="text-xs text-muted-foreground mb-1">最高价</div>
            <div className="text-xl font-bold font-data text-stock-up">{lastKline.high.toFixed(2)}</div>
          </div>
          <div className="relative overflow-hidden rounded-lg border border-border/60 bg-card/80 p-4">
            <div className="absolute top-0 left-0 w-0.5 h-full bg-stock-down" />
            <div className="text-xs text-muted-foreground mb-1">最低价</div>
            <div className="text-xl font-bold font-data text-stock-down">{lastKline.low.toFixed(2)}</div>
          </div>
          <div className="relative overflow-hidden rounded-lg border border-border/60 bg-card/80 p-4">
            <div className="absolute top-0 left-0 w-0.5 h-full bg-muted-foreground" />
            <div className="text-xs text-muted-foreground mb-1">成交量</div>
            <div className="text-xl font-bold font-data text-foreground">
              {(lastKline.volume / 10000).toFixed(0)}<span className="text-sm text-muted-foreground ml-0.5">万</span>
            </div>
          </div>
        </div>
      )}

      {/* 资金流向 */}
      <Card>
        <CardHeader className="pb-3">
          <CardTitle className="flex items-center gap-2">
            <span className="font-data text-gold">{selectedCode}</span>
            <span className="text-muted-foreground font-normal">资金流向</span>
          </CardTitle>
        </CardHeader>
        <CardContent>
          <div ref={moneyFlowRef} className="w-full h-[260px]" />
        </CardContent>
      </Card>

      {/* 资金统计 */}
      {moneyFlowData.length > 0 && (
        <div className="grid grid-cols-3 gap-3">
          <div className="relative overflow-hidden rounded-lg border border-border/60 bg-card/80 p-4">
            <div className="absolute top-0 left-0 w-0.5 h-full bg-stock-up" />
            <div className="text-xs text-muted-foreground mb-1">今日主力净流入</div>
            <div className="text-xl font-bold font-data text-stock-up">
              {formatFlow(moneyFlowData[moneyFlowData.length - 1]?.inflow || 0)}
            </div>
          </div>
          <div className="relative overflow-hidden rounded-lg border border-border/60 bg-card/80 p-4">
            <div className="absolute top-0 left-0 w-0.5 h-full bg-amber-500" />
            <div className="text-xs text-muted-foreground mb-1">今日小单净流入</div>
            <div className="text-xl font-bold font-data text-amber-400">
              {formatFlow(moneyFlowData[moneyFlowData.length - 1]?.small_inflow || 0)}
            </div>
          </div>
          <div className="relative overflow-hidden rounded-lg border border-border/60 bg-card/80 p-4">
            <div className="absolute top-0 left-0 w-0.5 h-full bg-stock-down" />
            <div className="text-xs text-muted-foreground mb-1">今日散户净流入</div>
            <div className="text-xl font-bold font-data text-stock-down">
              {formatFlow(moneyFlowData[moneyFlowData.length - 1]?.retail || 0)}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
