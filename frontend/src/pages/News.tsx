import { useState } from "react";
import { api } from "@/api/client";
import type { NewsItem } from "@/api/client";
import WebpageModal from "@/components/WebpageModal";

export default function News() {
  const [keyword, setKeyword] = useState("");
  const [mode, setMode] = useState<"stock" | "topic">("topic");
  const [results, setResults] = useState<NewsItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [searched, setSearched] = useState(false);
  const [selectedUrl, setSelectedUrl] = useState<{ url: string; title: string } | null>(null);

  const handleSearch = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!keyword.trim()) return;

    setLoading(true);
    setSearched(true);
    try {
      const res = await api.news.search(keyword, mode);
      if (res.code === 0) {
        setResults(res.data.results);
      }
    } finally {
      setLoading(false);
    }
  };

  return (
    <div>
      <div className="flex items-end justify-between mb-6">
        <div>
          <h1 className="text-xl font-bold text-foreground">资讯搜索</h1>
          <p className="text-sm text-muted-foreground mt-0.5">实时金融资讯检索</p>
        </div>
      </div>

      <form onSubmit={handleSearch} className="mb-6">
        <div className="flex gap-1 mb-3 bg-secondary/50 rounded-lg p-1 w-fit border border-border/40">
          <button
            type="button"
            onClick={() => setMode("topic")}
            className={`px-4 py-1.5 rounded-md text-sm font-medium transition-colors ${
              mode === "topic"
                ? "bg-gold/15 text-gold shadow-sm border border-gold/20"
                : "text-muted-foreground hover:text-foreground"
            }`}
          >
            话题模式
          </button>
          <button
            type="button"
            onClick={() => setMode("stock")}
            className={`px-4 py-1.5 rounded-md text-sm font-medium transition-colors ${
              mode === "stock"
                ? "bg-gold/15 text-gold shadow-sm border border-gold/20"
                : "text-muted-foreground hover:text-foreground"
            }`}
          >
            个股模式
          </button>
        </div>

        <div className="flex gap-2">
          <input
            type="text"
            value={keyword}
            onChange={(e) => setKeyword(e.target.value)}
            placeholder={mode === "stock" ? "输入股票代码或名称..." : "输入话题关键词..."}
            className="flex-1 px-4 py-2 border border-border/60 rounded-md bg-secondary/50 text-foreground text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-gold/40"
          />
          <button
            type="submit"
            disabled={loading || !keyword.trim()}
            className="px-6 py-2 bg-gradient-to-r from-gold to-amber-600 text-black rounded-md font-medium text-sm hover:opacity-90 disabled:opacity-50 transition-opacity shadow-sm shadow-gold/20"
          >
            {loading ? "搜索中..." : "搜索"}
          </button>
        </div>
      </form>

      {searched && (
        <div className="space-y-3">
          {results.length === 0 ? (
            <div className="flex items-center justify-center h-40 text-muted-foreground text-sm">
              未找到相关资讯
            </div>
          ) : (
            results.map((item, idx) => (
              <button
                key={idx}
                onClick={() => setSelectedUrl({ url: item.url, title: item.title })}
                className="w-full text-left block bg-card/80 border border-border/60 rounded-lg p-4 hover:border-gold/20 hover:bg-muted/20 transition-colors"
              >
                <div className="flex items-start justify-between gap-2">
                  <h3 className="font-medium text-sm leading-snug text-foreground">{item.title}</h3>
                  {item.published && (
                    <span className="text-xs text-muted-foreground whitespace-nowrap font-data">
                      {item.published}
                    </span>
                  )}
                </div>
                {item.snippet && (
                  <p className="text-sm text-muted-foreground mt-1 line-clamp-2">
                    {item.snippet}
                  </p>
                )}
                <div className="flex items-center gap-2 mt-2">
                  <span className="text-xs bg-gold/10 text-gold px-2 py-0.5 rounded border border-gold/20">
                    {item.source}
                  </span>
                </div>
              </button>
            ))
          )}
        </div>
      )}

      {!searched && (
        <div className="flex items-center justify-center h-40 text-muted-foreground text-sm">
          输入关键词开始搜索。使用个股模式获取特定股票的相关资讯。
        </div>
      )}

      {selectedUrl && (
        <WebpageModal
          url={selectedUrl.url}
          title={selectedUrl.title}
          onClose={() => setSelectedUrl(null)}
        />
      )}
    </div>
  );
}
