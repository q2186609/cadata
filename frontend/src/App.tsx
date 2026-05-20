import { useState } from "react";
import Dashboard from "@/pages/Dashboard";
import StockDetail from "@/pages/StockDetail";
import Backtest from "@/pages/Backtest";
import DataManagement from "@/pages/DataManagement";
import News from "@/pages/News";
import Settings from "@/pages/Settings";
import NewsPopupModal from "@/components/NewsPopupModal";
import { useTheme } from "@/hooks/useTheme";
import { Sun, Moon, Monitor } from "lucide-react";

type Page = "dashboard" | "stock-detail" | "backtest" | "data" | "news" | "settings";

function App() {
  const [currentPage, setCurrentPage] = useState<Page>("dashboard");
  const [newsPopup, setNewsPopup] = useState<{ name: string } | null>(null);
  const { theme, setTheme } = useTheme();

  const navItems = [
    { id: "dashboard", label: "实时行情" },
    { id: "stock-detail", label: "股票详情" },
    { id: "backtest", label: "策略回测" },
    { id: "data", label: "数据管理" },
    { id: "news", label: "资讯" },
    { id: "settings", label: "设置" },
  ] as const;

  const renderPage = () => {
    switch (currentPage) {
      case "dashboard": return <Dashboard />;
      case "stock-detail": return <StockDetail />;
      case "backtest": return <Backtest />;
      case "data": return <DataManagement />;
      case "news": return <News />;
      case "settings": return <Settings />;
      default: return <Dashboard />;
    }
  };

  return (
    <div className="min-h-screen bg-background bg-grid-pattern">
      {/* 顶部导航 */}
      <header className="sticky top-0 z-40 border-b border-border/60 bg-card/80 backdrop-blur-xl">
        <div className="container mx-auto px-4">
          <div className="flex items-center h-14 gap-8">
            {/* Logo */}
            <div className="flex items-center gap-2.5 shrink-0">
              <div className="w-7 h-7 rounded-md bg-gradient-to-br from-gold to-amber-600 flex items-center justify-center shadow-[0_0_12px_var(--gold-glow)]">
                <span className="text-[10px] font-bold text-primary-foreground font-mono">A</span>
              </div>
              <div className="flex flex-col">
                <span className="text-sm font-bold tracking-wide text-foreground leading-none">
                  ASTOCK
                </span>
                <span className="text-[9px] text-muted-foreground tracking-widest uppercase">
                  Analytics
                </span>
              </div>
            </div>

            {/* 导航 */}
            <nav className="flex items-center gap-0.5">
              {navItems.map(item => (
                <button
                  key={item.id}
                  onClick={() => setCurrentPage(item.id)}
                  className={`relative px-3.5 py-2 text-[13px] font-medium transition-all duration-200 rounded-md ${
                    currentPage === item.id
                      ? "text-gold bg-gold-glow"
                      : "text-muted-foreground hover:text-foreground hover:bg-muted/50"
                  }`}
                >
                  {item.label}
                  {currentPage === item.id && (
                    <span className="absolute bottom-0 left-2 right-2 h-[2px] bg-gradient-to-r from-transparent via-gold to-transparent" />
                  )}
                </button>
              ))}
            </nav>

            {/* 右侧：主题切换 + 状态指示 */}
            <div className="ml-auto flex items-center gap-3 text-xs text-muted-foreground">
              <div className="flex items-center border border-border/60 rounded-md overflow-hidden">
                <button
                  onClick={() => setTheme("light")}
                  className={`p-1.5 transition-colors ${theme === "light" ? "bg-gold/15 text-gold" : "hover:bg-muted/50"}`}
                  title="亮色"
                >
                  <Sun className="h-3.5 w-3.5" />
                </button>
                <button
                  onClick={() => setTheme("system")}
                  className={`p-1.5 transition-colors ${theme === "system" ? "bg-gold/15 text-gold" : "hover:bg-muted/50"}`}
                  title="跟随系统"
                >
                  <Monitor className="h-3.5 w-3.5" />
                </button>
                <button
                  onClick={() => setTheme("dark")}
                  className={`p-1.5 transition-colors ${theme === "dark" ? "bg-gold/15 text-gold" : "hover:bg-muted/50"}`}
                  title="暗色"
                >
                  <Moon className="h-3.5 w-3.5" />
                </button>
              </div>
              <span className="flex items-center gap-1.5">
                <span className="w-1.5 h-1.5 rounded-full bg-stock-up animate-pulse-dot" />
                市场交易中
              </span>
            </div>
          </div>
        </div>
      </header>

      {/* 主内容区 */}
      <main className="container mx-auto px-4 py-5">
        {renderPage()}
      </main>

      {newsPopup && (
        <NewsPopupModal
          stockName={newsPopup.name}
          onClose={() => setNewsPopup(null)}
        />
      )}
    </div>
  );
}

export default App;
