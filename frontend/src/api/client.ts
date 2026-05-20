import type {
  BacktestMetrics,
  BacktestTrade,
  PortfolioItem,
  QuoteItem,
} from "@/types/api";

const API_BASE = "/api";

interface ApiResponse<T> {
  code: number;
  data: T;
  message?: string;
}

export interface HistoryItem {
  backtest_id: string;
  strategy_id: string;
  stock_code: string;
  start_date: string;
  end_date: string;
  initial_capital: number;
  final_capital: number;
  total_return: number;
  annual_return: number;
  max_drawdown: number;
  sharpe_ratio: number;
  win_rate: number;
  trade_count: number;
  created_at: string;
}

export interface NewsItem {
  title: string;
  url: string;
  snippet: string;
  source: string;
  published: string;
}

async function request<T>(
  path: string,
  options?: RequestInit
): Promise<ApiResponse<T>> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers: {
      "Content-Type": "application/json",
      ...options?.headers,
    },
  });

  if (!res.ok) {
    throw new Error(`API Error: ${res.status}`);
  }

  return res.json();
}

export const api = {
  get: <T>(path: string): Promise<{ code: number; data: T; message?: string }> =>
    request<T>(path),
  post: <T>(path: string, data: unknown): Promise<{ code: number; data: T; message?: string }> =>
    request<T>(path, { method: "POST", body: JSON.stringify(data) }),

  news: {
    search: (keyword: string, mode: "stock" | "topic") =>
      request<{ results: NewsItem[]; keyword: string; mode: string }>(
        `/news/search?keyword=${encodeURIComponent(keyword)}&mode=${mode}`
      ),
    getConfig: () =>
      request<{ source: string; tavily_configured: boolean; searxng_url: string }>(
        "/news/config"
      ),
    saveConfig: (config: {
        source: "tavily" | "searxng";
        tavily_api_key?: string;
        searxng_url?: string;
      }) =>
        request("/news/config", {
          method: "PUT",
          body: JSON.stringify(config),
        }),
    fetchPage: (url: string) =>
      request<{ content: string; url: string; error?: string }>(
        `/news/fetch?url=${encodeURIComponent(url)}`
      ),
  },

  backtest: {
    getStrategies: () =>
      request<{ strategies: string[] }>("/backtest/strategies"),
    run: (params: {
      strategy_name: string;
      codes: string[];
      initial_cash: number;
      start_date: string;
      end_date: string;
      params: Record<string, number>;
    }) =>
      request<{
        portfolio: PortfolioItem[];
        trades: BacktestTrade[];
        metrics: BacktestMetrics;
      }>("/backtest/run", {
        method: "POST",
        body: JSON.stringify(params),
      }),
    getHistory: () =>
      request<HistoryItem[]>("/backtest/history"),
  },

  quote: {
    list: (params: {
      page: number;
      page_size: number;
      search?: string;
      sector?: string;
    }) => {
      const qs = new URLSearchParams({
        page: String(params.page),
        page_size: String(params.page_size),
        ...(params.search ? { search: params.search } : {}),
        ...(params.sector ? { sector: params.sector } : {}),
      });
      return request<{
        items: QuoteItem[];
        total: number;
        page: number;
        page_size: number;
        total_pages: number;
        up_count: number;
        down_count: number;
        flat_count: number;
      }>(`/quote/list?${qs}`);
    },
  },
};
