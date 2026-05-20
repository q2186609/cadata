import { useState, useEffect } from "react";
import { api } from "@/api/client";
import type { NewsItem } from "@/api/client";
import WebpageModal from "@/components/WebpageModal";

interface NewsPopupModalProps {
  stockName: string;
  onClose: () => void;
}

export default function NewsPopupModal({ stockName, onClose }: NewsPopupModalProps) {
  const [results, setResults] = useState<NewsItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [selectedUrl, setSelectedUrl] = useState<{ url: string; title: string } | null>(null);

  useEffect(() => {
    api.news.search(stockName, "stock").then((res) => {
      if (res.code === 0) {
        setResults(res.data.results);
      }
      setLoading(false);
    });
  }, [stockName]);

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center">
      <div className="absolute inset-0 bg-black/70 backdrop-blur-sm" onClick={onClose} />

      <div className="relative bg-card border border-border/60 rounded-lg shadow-xl shadow-black/40 w-full max-w-2xl max-h-[80vh] flex flex-col mx-4">
        <div className="flex items-center justify-between px-4 py-3 border-b border-border/60 shrink-0">
          <div>
            <h2 className="font-semibold text-foreground">{stockName}</h2>
            <p className="text-xs text-muted-foreground">个股资讯</p>
          </div>
          <button
            onClick={onClose}
            className="text-muted-foreground hover:text-foreground p-1 rounded hover:bg-muted/50 transition-colors"
          >
            ✕
          </button>
        </div>

        <div className="flex-1 overflow-y-auto p-4">
          {loading ? (
            <div className="flex items-center justify-center h-32 text-muted-foreground text-sm">
              加载中...
            </div>
          ) : results.length === 0 ? (
            <div className="flex items-center justify-center h-32 text-muted-foreground text-sm">
              未找到相关资讯
            </div>
          ) : (
            <div className="space-y-3">
              {results.map((item, idx) => (
                <button
                  key={idx}
                  onClick={() => setSelectedUrl({ url: item.url, title: item.title })}
                  className="w-full text-left block bg-card/80 border border-border/60 rounded-lg p-3 hover:border-gold/20 hover:bg-muted/20 transition-colors"
                >
                  <div className="flex items-start justify-between gap-2">
                    <h4 className="font-medium text-sm leading-snug text-foreground">{item.title}</h4>
                    {item.published && (
                      <span className="text-xs text-muted-foreground whitespace-nowrap font-data">
                        {item.published}
                      </span>
                    )}
                  </div>
                  {item.snippet && (
                    <p className="text-xs text-muted-foreground mt-1 line-clamp-2">
                      {item.snippet}
                    </p>
                  )}
                  <div className="mt-2">
                    <span className="text-xs bg-gold/10 text-gold px-2 py-0.5 rounded border border-gold/20">
                      {item.source}
                    </span>
                  </div>
                </button>
              ))}
            </div>
          )}
        </div>
      </div>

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
