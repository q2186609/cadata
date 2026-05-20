import { useState, useEffect } from "react";
import { api } from "@/api/client";
import { Button } from "@/components/ui/Button";

interface NewsConfig {
  source: string;
  tavily_configured: boolean;
  searxng_url: string;
}

export default function Settings() {
  const [newsSource, setNewsSource] = useState<"tavily" | "searxng">("searxng");
  const [tavilyKey, setTavilyKey] = useState("");
  const [searxngUrl, setSearxngUrl] = useState("http://searxng:8080");
  const [saved, setSaved] = useState(false);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    api.news.getConfig().then((res) => {
      if (res.code === 0) {
        const cfg: NewsConfig = res.data;
        setNewsSource(cfg.source as "tavily" | "searxng");
        setSearxngUrl(cfg.searxng_url);
      }
    });
  }, []);

  const handleSave = async () => {
    setLoading(true);
    setSaved(false);
    try {
      const res = await api.news.saveConfig({
        source: newsSource,
        tavily_api_key: tavilyKey,
        searxng_url: searxngUrl,
      });
      if (res.code === 0) {
        setSaved(true);
        setTimeout(() => setSaved(false), 3000);
      }
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="max-w-2xl">
      <div className="mb-6">
        <h1 className="text-xl font-bold text-foreground">设置</h1>
        <p className="text-sm text-muted-foreground mt-0.5">平台配置管理</p>
      </div>

      <div className="bg-card/80 border border-border/60 rounded-lg p-6 backdrop-blur-sm">
        <h2 className="text-sm text-muted-foreground uppercase tracking-wider mb-4">搜索源配置</h2>
        <p className="text-sm text-muted-foreground mb-4">
          选择资讯搜索的后端服务。SearxNG 需要自行部署，Tavily 需要 API Key。
        </p>

        <div className="space-y-4">
          <div className="flex gap-4">
            <label className="flex items-center gap-2 cursor-pointer group">
              <input
                type="radio"
                name="newsSource"
                value="searxng"
                checked={newsSource === "searxng"}
                onChange={() => setNewsSource("searxng")}
                className="accent-gold"
              />
              <span className="text-sm font-medium text-foreground group-hover:text-gold transition-colors">SearxNG（自托管）</span>
            </label>
            <label className="flex items-center gap-2 cursor-pointer group">
              <input
                type="radio"
                name="newsSource"
                value="tavily"
                checked={newsSource === "tavily"}
                onChange={() => setNewsSource("tavily")}
                className="accent-gold"
              />
              <span className="text-sm font-medium text-foreground group-hover:text-gold transition-colors">Tavily（云端）</span>
            </label>
          </div>

          {newsSource === "searxng" && (
            <div>
              <label className="block text-xs text-muted-foreground mb-1">SearxNG URL</label>
              <input
                type="text"
                value={searxngUrl}
                onChange={(e) => setSearxngUrl(e.target.value)}
                placeholder="http://searxng:8080"
                className="w-full px-3 py-2 border border-border/60 rounded-md bg-secondary/50 text-foreground text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-gold/40"
              />
              <p className="text-xs text-muted-foreground mt-1">
                Docker Compose 部署时默认使用容器内网地址 http://searxng:8080
              </p>
            </div>
          )}

          {newsSource === "tavily" && (
            <div>
              <label className="block text-xs text-muted-foreground mb-1">Tavily API Key</label>
              <input
                type="password"
                value={tavilyKey}
                onChange={(e) => setTavilyKey(e.target.value)}
                placeholder="tvly-xxxxxxxxxxxx"
                className="w-full px-3 py-2 border border-border/60 rounded-md bg-secondary/50 text-foreground text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-gold/40"
              />
              <p className="text-xs text-muted-foreground mt-1">
                从 Tavily 官网免费获取 API Key
              </p>
            </div>
          )}
        </div>

        <div className="mt-6 flex items-center gap-3">
          <Button onClick={handleSave} disabled={loading}>
            {loading ? "保存中..." : "保存配置"}
          </Button>
          {saved && (
            <span className="text-sm text-stock-up">保存成功</span>
          )}
        </div>
      </div>
    </div>
  );
}
