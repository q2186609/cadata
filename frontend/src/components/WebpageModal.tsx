import { useState, useEffect, useRef } from "react";
import { marked } from "marked";

interface WebpageModalProps {
  url: string;
  title: string;
  onClose: () => void;
}

export default function WebpageModal({ url, title, onClose }: WebpageModalProps) {
  const [html, setHtml] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const contentRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    setLoading(true);
    setError("");
    setHtml("");

    const jinaUrl = `https://r.jina.ai/${encodeURIComponent(url)}`;
    fetch(jinaUrl)
      .then((res) => {
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        return res.text();
      })
      .then((text) => {
        if (!text.trim()) throw new Error("空内容");
        const rendered = marked(text.trim()) as string;
        setHtml(rendered);
        setLoading(false);
      })
      .catch((err) => {
        console.error("Jina fetch error:", err);
        setError("加载失败，请稍后重试");
        setLoading(false);
      });
  }, [url]);

  const handleBackdropClick = (e: React.MouseEvent<HTMLDivElement>) => {
    if (e.target === e.currentTarget) onClose();
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4 sm:p-6 md:p-8"
      onClick={handleBackdropClick}
    >
      <div className="absolute inset-0 bg-black/70 backdrop-blur-sm" />

      <div
        className="relative flex flex-col w-full max-w-6xl bg-card border border-border/60 rounded-lg shadow-xl shadow-black/40 overflow-hidden"
        style={{ height: "min(90vh, calc(90vw * 9 / 16))" }}
      >
        {/* 顶部栏 */}
        <div className="flex items-center justify-between px-4 py-2 border-b border-border/60 bg-secondary/30 shrink-0">
          <span className="text-sm font-medium truncate flex-1 min-w-0 pr-4 text-foreground">{title}</span>
          <div className="flex items-center gap-2 shrink-0">
            <a
              href={url}
              target="_blank"
              rel="noopener noreferrer"
              className="text-xs text-muted-foreground hover:text-gold px-2 py-1 rounded hover:bg-gold/10 transition-colors"
            >
              新窗口
            </a>
            <button
              onClick={onClose}
              className="text-muted-foreground hover:text-foreground p-1 rounded hover:bg-muted/50 transition-colors"
            >
              ✕
            </button>
          </div>
        </div>

        {/* 内容区 */}
        <div ref={contentRef} className="flex-1 overflow-y-auto p-4">
          {loading && (
            <div className="flex items-center justify-center h-full">
              <div className="text-center">
                <div className="inline-block w-8 h-8 border-2 border-gold border-t-transparent rounded-full animate-spin" />
                <p className="mt-2 text-sm text-muted-foreground">正在加载...</p>
              </div>
            </div>
          )}

          {error && !loading && (
            <div className="flex items-center justify-center h-full">
              <div className="text-center">
                <p className="text-sm text-muted-foreground mb-3">{error}</p>
                <a
                  href={url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="text-sm text-gold hover:underline"
                >
                  在新窗口打开
                </a>
              </div>
            </div>
          )}

          {!loading && !error && html && (
            <div
              className="prose prose-sm prose-invert max-w-none
                prose-headings:font-semibold prose-headings:text-foreground
                prose-p:text-muted-foreground prose-p:leading-relaxed
                prose-a:text-gold prose-img:rounded
                prose-strong:text-foreground prose-code:text-gold"
              dangerouslySetInnerHTML={{ __html: html }}
            />
          )}
        </div>
      </div>
    </div>
  );
}
