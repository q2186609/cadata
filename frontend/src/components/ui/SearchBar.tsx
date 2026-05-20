import { Search, X } from "lucide-react";
import { useEffect, useState } from "react";

interface SearchBarProps {
  search: string;
  sector: string;
  sectors: { sector_id: string; sector_name: string }[];
  onSearchChange: (search: string) => void;
  onSectorChange: (sector: string) => void;
}

export function SearchBar({ search, sector, sectors, onSearchChange, onSectorChange }: SearchBarProps) {
  const [inputValue, setInputValue] = useState(search);

  useEffect(() => {
    const timer = setTimeout(() => {
      if (inputValue !== search) {
        onSearchChange(inputValue);
      }
    }, 300);
    return () => clearTimeout(timer);
  }, [inputValue, search, onSearchChange]);

  useEffect(() => {
    setInputValue(search);
  }, [search]);

  return (
    <div className="flex gap-3 mb-4">
      <div className="relative flex-1">
        <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-muted-foreground" />
        <input
          type="text"
          className="w-full pl-9 pr-8 py-2 border border-border/60 rounded-md bg-secondary/50 text-sm text-foreground placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-gold/40 focus-visible:border-gold/40 transition-colors"
          placeholder="搜索股票代码或名称..."
          value={inputValue}
          onChange={(e) => setInputValue(e.target.value)}
        />
        {inputValue && (
          <button
            className="absolute right-2 top-1/2 -translate-y-1/2 p-1 rounded hover:bg-muted"
            onClick={() => {
              setInputValue("");
              onSearchChange("");
            }}
          >
            <X className="w-3 h-3 text-muted-foreground" />
          </button>
        )}
      </div>
      <select
        className="border border-border/60 rounded-md px-3 py-2 bg-secondary/50 text-sm text-foreground min-w-[140px] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-gold/40"
        value={sector}
        onChange={(e) => onSectorChange(e.target.value)}
      >
        <option value="">全部板块</option>
        {sectors.map((s) => (
          <option key={s.sector_id} value={s.sector_id}>{s.sector_name}</option>
        ))}
      </select>
    </div>
  );
}
