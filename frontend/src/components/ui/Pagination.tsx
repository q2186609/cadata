import { ChevronLeft, ChevronRight, ChevronsLeft, ChevronsRight } from "lucide-react";

interface PaginationProps {
  page: number;
  pageSize: number;
  total: number;
  totalPages: number;
  onPageChange: (page: number) => void;
  onPageSizeChange: (pageSize: number) => void;
}

export function Pagination({ page, pageSize, total, totalPages, onPageChange, onPageSizeChange }: PaginationProps) {
  const pageSizeOptions = [5, 10, 20];

  function getPageNumbers(): (number | "...")[] {
    if (totalPages <= 7) {
      return Array.from({ length: totalPages }, (_, i) => i + 1);
    }
    const pages: (number | "...")[] = [1];
    if (page > 3) pages.push("...");
    for (let i = Math.max(2, page - 1); i <= Math.min(totalPages - 1, page + 1); i++) {
      pages.push(i);
    }
    if (page < totalPages - 2) pages.push("...");
    pages.push(totalPages);
    return pages;
  }

  if (totalPages <= 1 && total === 0) return null;

  return (
    <div className="flex items-center justify-between px-2 py-3">
      <div className="flex items-center gap-2 text-sm text-muted-foreground">
        <span>每页</span>
        <select
          className="border border-border/60 rounded px-2 py-1 bg-secondary/50 text-foreground text-sm focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-gold/40"
          value={pageSize}
          onChange={(e) => {
            onPageSizeChange(Number(e.target.value));
            onPageChange(1);
          }}
        >
          {pageSizeOptions.map((size) => (
            <option key={size} value={size}>{size}</option>
          ))}
        </select>
        <span>条，共 {total} 条</span>
      </div>

      <div className="flex items-center gap-1">
        <button
          className="p-1.5 rounded hover:bg-muted/50 text-muted-foreground hover:text-foreground disabled:opacity-30 transition-colors"
          disabled={page === 1}
          onClick={() => onPageChange(1)}
          title="首页"
        >
          <ChevronsLeft className="w-4 h-4" />
        </button>
        <button
          className="p-1.5 rounded hover:bg-muted/50 text-muted-foreground hover:text-foreground disabled:opacity-30 transition-colors"
          disabled={page === 1}
          onClick={() => onPageChange(page - 1)}
          title="上一页"
        >
          <ChevronLeft className="w-4 h-4" />
        </button>

        {getPageNumbers().map((p, i) =>
          p === "..." ? (
            <span key={`ellipsis-${i}`} className="px-1 text-muted-foreground">…</span>
          ) : (
            <button
              key={p}
              className={`min-w-[32px] h-8 rounded text-sm transition-colors ${
                p === page ? "bg-gold/15 text-gold border border-gold/30" : "text-muted-foreground hover:bg-muted/50 hover:text-foreground"
              }`}
              onClick={() => onPageChange(p as number)}
            >
              {p}
            </button>
          )
        )}

        <button
          className="p-1.5 rounded hover:bg-muted/50 text-muted-foreground hover:text-foreground disabled:opacity-30 transition-colors"
          disabled={page === totalPages}
          onClick={() => onPageChange(page + 1)}
          title="下一页"
        >
          <ChevronRight className="w-4 h-4" />
        </button>
        <button
          className="p-1.5 rounded hover:bg-muted/50 text-muted-foreground hover:text-foreground disabled:opacity-30 transition-colors"
          disabled={page === totalPages}
          onClick={() => onPageChange(totalPages)}
          title="末页"
        >
          <ChevronsRight className="w-4 h-4" />
        </button>
      </div>
    </div>
  );
}
