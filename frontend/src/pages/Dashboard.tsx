import { useState, useEffect, useCallback } from "react";
import { api } from "@/api/client";
import type { QuoteItem } from "@/types/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/Card";
import { createWebSocket } from "@/api/websocket";
import { Pagination } from "@/components/ui/Pagination";
import { SearchBar } from "@/components/ui/SearchBar";

function QuoteRow({ quote }: { quote: QuoteItem }) {
  const change = quote.close - quote.open;
  const changePct = quote.open !== 0 ? (change / quote.open) * 100 : 0;
  const isUp = change >= 0;
  const absChangePct = Math.abs(changePct);
  const barWidth = Math.min(absChangePct * 10, 100);

  return (
    <tr className="border-b border-border/40 hover:bg-muted/30 transition-colors group">
      <td className="py-3 px-3">
        <div className="font-medium text-foreground text-sm">{quote.name}</div>
        <div className="text-xs text-muted-foreground font-data">{quote.code}</div>
      </td>
      <td className="py-3 px-3 text-right font-data text-sm text-foreground">
        {quote.close.toFixed(2)}
      </td>
      <td className="py-3 px-3 text-right">
        <div className="relative">
          {barWidth > 0 && (
            <div
              className={`absolute inset-y-0 right-0 ${isUp ? "bg-stock-up/8" : "bg-stock-down/8"} animate-slide-in rounded-sm`}
              style={{ width: `${barWidth}%` }}
            />
          )}
          <span className={`relative font-data text-sm font-medium ${isUp ? "text-stock-up" : "text-stock-down"}`}>
            {isUp ? "+" : ""}{change.toFixed(2)}
          </span>
        </div>
      </td>
      <td className="py-3 px-3 text-right">
        <div className="relative">
          {barWidth > 0 && (
            <div
              className={`absolute inset-y-0 right-0 ${isUp ? "bg-stock-up/8" : "bg-stock-down/8"} animate-slide-in rounded-sm`}
              style={{ width: `${barWidth}%` }}
            />
          )}
          <span className={`relative font-data text-sm font-medium ${isUp ? "text-stock-up" : "text-stock-down"}`}>
            {isUp ? "+" : ""}{changePct.toFixed(2)}%
          </span>
        </div>
      </td>
      <td className="py-3 px-3 text-right text-muted-foreground font-data text-sm">
        {(quote.volume / 10000).toFixed(0)}万
      </td>
    </tr>
  );
}

interface SectorItem {
  sector_id: string;
  sector_name: string;
}

interface ListResponse {
  items: QuoteItem[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
  up_count: number;
  down_count: number;
  flat_count: number;
}

export default function Dashboard() {
  const [quotes, setQuotes] = useState<QuoteItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(5);
  const [total, setTotal] = useState(0);
  const [totalPages, setTotalPages] = useState(0);
  const [upCount, setUpCount] = useState(0);
  const [downCount, setDownCount] = useState(0);
  const [flatCount, setFlatCount] = useState(0);
  const [search, setSearch] = useState("");
  const [sector, setSector] = useState("");
  const [sectors, setSectors] = useState<SectorItem[]>([]);
  const [ws, setWs] = useState<ReturnType<typeof createWebSocket> | null>(null);

  useEffect(() => {
    api.get<SectorItem[]>("/sector/list").then(res => {
      setSectors(res.data || []);
    }).catch(() => {});
  }, []);

  const loadQuotes = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.quote.list({ page, page_size: pageSize, search, sector });
      const data: ListResponse = res.data;
      setQuotes(data.items || []);
      setTotal(data.total);
      setTotalPages(data.total_pages);
      setUpCount(data.up_count ?? 0);
      setDownCount(data.down_count ?? 0);
      setFlatCount(data.flat_count ?? 0);
      setLoading(false);
    } catch (error) {
      console.error("Failed to load quotes:", error);
      setLoading(false);
    }
  }, [page, pageSize, search, sector]);

  useEffect(() => {
    loadQuotes();
  }, [loadQuotes]);

  useEffect(() => {
    if (ws) {
      ws.stop();
    }

    const codes = quotes.map(q => q.code);
    if (codes.length === 0) return;

    const newWs = createWebSocket(
      codes,
      (quote) => {
        setQuotes(prev => {
          const idx = prev.findIndex(q => q.code === quote.code);
          if (idx >= 0) {
            const next = [...prev];
            next[idx] = quote;
            return next;
          }
          return prev;
        });
      }
    );

    newWs.start();
    setWs(newWs);

    return () => {
      newWs.stop();
    };
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [quotes.map(q => q.code).join(",")]);

  const handleSearchChange = (val: string) => {
    setSearch(val);
    setPage(1);
  };

  const handleSectorChange = (val: string) => {
    setSector(val);
    setPage(1);
  };

  return (
    <div className="space-y-5">
      <div className="flex items-end justify-between">
        <div>
          <h1 className="text-xl font-bold text-foreground">实时行情</h1>
          <p className="text-sm text-muted-foreground mt-0.5">A股市场实时数据监控</p>
        </div>
      </div>

      {/* 统计卡片 */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        <div className="relative overflow-hidden rounded-lg border border-border/60 bg-card/80 p-4">
          <div className="absolute top-0 left-0 w-0.5 h-full bg-gold" />
          <div className="text-2xl font-bold font-data text-foreground">{total}</div>
          <div className="text-xs text-muted-foreground mt-1">关注股票</div>
        </div>
        <div className="relative overflow-hidden rounded-lg border border-border/60 bg-card/80 p-4">
          <div className="absolute top-0 left-0 w-0.5 h-full bg-stock-up" />
          <div className="text-2xl font-bold font-data text-stock-up">{upCount}</div>
          <div className="text-xs text-muted-foreground mt-1">上涨</div>
        </div>
        <div className="relative overflow-hidden rounded-lg border border-border/60 bg-card/80 p-4">
          <div className="absolute top-0 left-0 w-0.5 h-full bg-stock-down" />
          <div className="text-2xl font-bold font-data text-stock-down">{downCount}</div>
          <div className="text-xs text-muted-foreground mt-1">下跌</div>
        </div>
        <div className="relative overflow-hidden rounded-lg border border-border/60 bg-card/80 p-4">
          <div className="absolute top-0 left-0 w-0.5 h-full bg-muted-foreground" />
          <div className="text-2xl font-bold font-data text-foreground">{flatCount}</div>
          <div className="text-xs text-muted-foreground mt-1">平盘</div>
        </div>
      </div>

      {/* 行情表格 */}
      <Card>
        <CardHeader className="pb-3">
          <CardTitle className="text-sm text-muted-foreground font-medium uppercase tracking-wider">行情概览</CardTitle>
        </CardHeader>
        <CardContent>
          <SearchBar
            search={search}
            sector={sector}
            sectors={sectors}
            onSearchChange={handleSearchChange}
            onSectorChange={handleSectorChange}
          />
          {loading ? (
            <div className="text-center py-8 text-muted-foreground text-sm">加载中...</div>
          ) : quotes.length === 0 ? (
            <div className="text-center py-8 text-muted-foreground text-sm">未找到匹配股票</div>
          ) : (
            <>
              <div className="overflow-x-auto">
                <table className="w-full">
                  <thead>
                    <tr className="text-left text-xs text-muted-foreground uppercase tracking-wider border-b border-border/60">
                      <th className="py-2.5 px-3 font-medium">股票</th>
                      <th className="py-2.5 px-3 text-right font-medium">现价</th>
                      <th className="py-2.5 px-3 text-right font-medium">涨跌额</th>
                      <th className="py-2.5 px-3 text-right font-medium">涨跌幅</th>
                      <th className="py-2.5 px-3 text-right font-medium">成交量</th>
                    </tr>
                  </thead>
                  <tbody>
                    {quotes.map(quote => (
                      <QuoteRow key={quote.code} quote={quote} />
                    ))}
                  </tbody>
                </table>
              </div>
              <Pagination
                page={page}
                pageSize={pageSize}
                total={total}
                totalPages={totalPages}
                onPageChange={setPage}
                onPageSizeChange={(size) => {
                  setPageSize(size);
                  setPage(1);
                }}
              />
            </>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
