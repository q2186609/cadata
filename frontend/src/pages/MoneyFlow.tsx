import { useState, useEffect, useMemo } from "react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/Card";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/Select";
import type { EChartsOption } from "echarts";
import { useECharts } from "@/hooks/useECharts";
import { api } from "@/api/client";

interface MoneyFlowData {
  date: string;
  inflow: number;
  small_inflow: number;
  retail: number;
}

function formatFlow(v: number): string {
  if (Math.abs(v) >= 1e8) return `${(v / 1e8).toFixed(2)}亿`;
  if (Math.abs(v) >= 1e4) return `${(v / 1e4).toFixed(2)}万`;
  return v.toFixed(2);
}

export default function MoneyFlow() {
  const [selectedStock, setSelectedStock] = useState("000001");
  const [flowData, setFlowData] = useState<MoneyFlowData[]>([]);
  const [loading, setLoading] = useState(false);

  const chartOption: EChartsOption | null = useMemo(() => {
    if (flowData.length === 0) return null;

    const dates = flowData.map(d => d.date);
    const inflowData = flowData.map(d => d.inflow);
    const outflowData = flowData.map(d => -d.small_inflow - d.retail);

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
  }, [flowData]);

  const barRef = useECharts(chartOption);

  useEffect(() => {
    loadFlowData();
  }, [selectedStock]);

  async function loadFlowData() {
    setLoading(true);
    try {
      const response = await api.get<{ stock_code: string; data_type: string; data: MoneyFlowData[] }>(`/kline/${selectedStock}?data_type=money_flow`);
      if (response.data.data && response.data.data.length > 0) {
        setFlowData(response.data.data);
      } else {
        setFlowData([]);
      }
    } catch (error) {
      console.error("Failed to load money flow data:", error);
      setFlowData([]);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="space-y-5">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-bold text-foreground">资金流向</h1>
          <p className="text-sm text-muted-foreground mt-0.5">主力资金动向分析</p>
        </div>
        <div className="w-40">
          <Select value={selectedStock} onValueChange={setSelectedStock}>
            <SelectTrigger>
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="000001">平安银行</SelectItem>
              <SelectItem value="600519">贵州茅台</SelectItem>
              <SelectItem value="000002">万科A</SelectItem>
            </SelectContent>
          </Select>
        </div>
      </div>

      {loading ? (
        <div className="h-64 flex items-center justify-center text-muted-foreground text-sm">加载中...</div>
      ) : (
        <>
          <Card>
            <CardHeader className="pb-3">
              <CardTitle className="flex items-center gap-2">
                <span className="font-data text-gold">{selectedStock}</span>
                <span className="text-muted-foreground font-normal">资金流向</span>
              </CardTitle>
            </CardHeader>
            <CardContent>
              <div ref={barRef} className="w-full h-[260px]" />
            </CardContent>
          </Card>

          <div className="grid grid-cols-3 gap-3">
            <div className="relative overflow-hidden rounded-lg border border-border/60 bg-card/80 p-4">
              <div className="absolute top-0 left-0 w-0.5 h-full bg-stock-up" />
              <div className="text-xs text-muted-foreground mb-1">今日主力净流入</div>
              <div className="text-xl font-bold font-data text-stock-up">
                {flowData.length > 0 ? formatFlow(flowData[flowData.length - 1].inflow) : "-"}
              </div>
            </div>
            <div className="relative overflow-hidden rounded-lg border border-border/60 bg-card/80 p-4">
              <div className="absolute top-0 left-0 w-0.5 h-full bg-amber-500" />
              <div className="text-xs text-muted-foreground mb-1">今日小单净流入</div>
              <div className="text-xl font-bold font-data text-amber-400">
                {flowData.length > 0 ? formatFlow(flowData[flowData.length - 1].small_inflow) : "-"}
              </div>
            </div>
            <div className="relative overflow-hidden rounded-lg border border-border/60 bg-card/80 p-4">
              <div className="absolute top-0 left-0 w-0.5 h-full bg-stock-down" />
              <div className="text-xs text-muted-foreground mb-1">今日散户净流入</div>
              <div className="text-xl font-bold font-data text-stock-down">
                {flowData.length > 0 ? formatFlow(flowData[flowData.length - 1].retail) : "-"}
              </div>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
