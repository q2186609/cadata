import { useEffect, useRef } from "react";
import * as echarts from "echarts";
import type { EChartsOption } from "echarts";
import { useTheme } from "./useTheme";

const THEMES = {
  dark: {
    backgroundColor: "transparent",
    textStyle: { color: "#94a3b8" },
    legend: {
      textStyle: { color: "#94a3b8" },
      pageTextStyle: { color: "#94a3b8" },
    },
    tooltip: {
      backgroundColor: "rgba(17, 24, 39, 0.95)",
      borderColor: "rgba(30, 41, 59, 0.8)",
      textStyle: { color: "#e2e8f0", fontSize: 12 },
    },
    xAxis: {
      axisLine: { lineStyle: { color: "#1e293b" } },
      axisTick: { lineStyle: { color: "#1e293b" } },
      axisLabel: { color: "#64748b" },
      splitLine: { lineStyle: { color: "#1e293b", type: "dashed" as const } },
    },
    yAxis: {
      axisLine: { lineStyle: { color: "#1e293b" } },
      axisTick: { lineStyle: { color: "#1e293b" } },
      axisLabel: { color: "#64748b" },
      splitLine: { lineStyle: { color: "#1e293b", type: "dashed" as const } },
    },
  },
  light: {
    backgroundColor: "transparent",
    textStyle: { color: "#334155" },
    legend: {
      textStyle: { color: "#334155" },
      pageTextStyle: { color: "#334155" },
    },
    tooltip: {
      backgroundColor: "rgba(255, 255, 255, 0.96)",
      borderColor: "rgba(0, 0, 0, 0.08)",
      textStyle: { color: "#1e293b", fontSize: 12 },
    },
    xAxis: {
      axisLine: { lineStyle: { color: "#e2e8f0" } },
      axisTick: { lineStyle: { color: "#e2e8f0" } },
      axisLabel: { color: "#64748b" },
      splitLine: { lineStyle: { color: "#e2e8f0", type: "dashed" as const } },
    },
    yAxis: {
      axisLine: { lineStyle: { color: "#e2e8f0" } },
      axisTick: { lineStyle: { color: "#e2e8f0" } },
      axisLabel: { color: "#64748b" },
      splitLine: { lineStyle: { color: "#e2e8f0", type: "dashed" as const } },
    },
  },
};

export function useECharts(option: EChartsOption | null) {
  const { resolvedTheme } = useTheme();
  const chartRef = useRef<HTMLDivElement | null>(null);
  const chartInstanceRef = useRef<echarts.ECharts | null>(null);

  function ensureChart(): echarts.ECharts | null {
    if (!chartRef.current) return null;
    if (chartInstanceRef.current && !chartInstanceRef.current.isDisposed()) {
      return chartInstanceRef.current;
    }
    const chart = echarts.init(chartRef.current);
    chartInstanceRef.current = chart;
    return chart;
  }

  const refCallback = (el: HTMLDivElement | null) => {
    if (chartInstanceRef.current && !el) {
      chartInstanceRef.current.dispose();
      chartInstanceRef.current = null;
    }
    chartRef.current = el;
    if (el && option) {
      const chart = ensureChart();
      const themeConfig = THEMES[resolvedTheme];
      if (chart) chart.setOption({ ...themeConfig, ...option }, true);
    }
  };

  useEffect(() => {
    const chart = chartInstanceRef.current;
    if (!chart || chart.isDisposed() || !option) return;
    const themeConfig = THEMES[resolvedTheme];
    chart.setOption({ ...themeConfig, ...option }, true);
  }, [option, resolvedTheme]);

  useEffect(() => {
    const handleResize = () => {
      if (chartInstanceRef.current && !chartInstanceRef.current.isDisposed()) {
        chartInstanceRef.current.resize();
      }
    };
    window.addEventListener("resize", handleResize);
    return () => window.removeEventListener("resize", handleResize);
  }, []);

  useEffect(() => {
    return () => {
      if (chartInstanceRef.current) {
        chartInstanceRef.current.dispose();
        chartInstanceRef.current = null;
      }
    };
  }, []);

  return refCallback;
}

export function getLightweightChartsTheme(resolvedTheme: "light" | "dark") {
  if (resolvedTheme === "dark") {
    return {
      layout: {
        background: { color: "#111827" },
        textColor: "#64748b",
      },
      grid: {
        vertLines: { color: "#1e293b" },
        horzLines: { color: "#1e293b" },
      },
      crosshair: {
        vertLine: { color: "rgba(212, 168, 67, 0.3)", labelBackgroundColor: "#1e293b" },
        horzLine: { color: "rgba(212, 168, 67, 0.3)", labelBackgroundColor: "#1e293b" },
      },
    };
  }
  return {
    layout: {
      background: { color: "#ffffff" },
      textColor: "#64748b",
    },
    grid: {
      vertLines: { color: "#e2e8f0" },
      horzLines: { color: "#e2e8f0" },
    },
    crosshair: {
      vertLine: { color: "rgba(184, 148, 30, 0.4)", labelBackgroundColor: "#f1f5f9" },
      horzLine: { color: "rgba(184, 148, 30, 0.4)", labelBackgroundColor: "#f1f5f9" },
    },
  };
}
