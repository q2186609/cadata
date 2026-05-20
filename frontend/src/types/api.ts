// K线数据
export interface KlineItem {
  date: string;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
}

// 实时行情
export interface QuoteItem {
  code: string;
  name: string;
  open: number;
  close: number;
  high: number;
  low: number;
  volume: number;
  timestamp: string;
}

// 板块
export interface SectorItem {
  sector_id: string;
  sector_name: string;
}

// 成分股
export interface StockItem {
  stock_code: string;
  stock_name: string;
}

// 采集任务
export interface CollectionTask {
  task_id: string;
  task_name: string;
  task_type: "sector" | "codes";
  target: string;
  data_types: string[];
  status: "active" | "pending" | "completed" | "failed";
  created_at: string;
  start_date: string;
  end_date: string;
}

// 回测相关
export interface PortfolioItem {
  date: string;
  value: number;
  return: number;
}

export interface BacktestTrade {
  date: string;
  code: string;
  action: "BUY" | "SELL";
  price: number;
  shares: number;
  commission: number;
  stamp_duty: number;
}

export interface BacktestMetrics {
  total_return: number;
  annual_return: number;
  annual_volatility: number;
  sharpe_ratio: number;
  max_drawdown: number;
  win_rate: number;
  final_value: number;
}

// 资金流
export interface MoneyFlowItem {
  date: string;
  inflow: number;
  small_inflow: number;
  retail: number;
}
