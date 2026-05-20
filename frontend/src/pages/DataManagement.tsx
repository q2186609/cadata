import { useState, useEffect, useMemo } from "react";
import { api } from "@/api/client";
import type { SectorItem, StockItem, CollectionTask } from "@/types/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/Card";
import { Button } from "@/components/ui/Button";
import { Input } from "@/components/ui/Input";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/Dialog";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/Select";

function StatusBadge({ status }: { status: string }) {
  const styles: Record<string, string> = {
    active: "bg-stock-up/15 text-stock-up border-stock-up/20",
    pending: "bg-amber-500/15 text-amber-400 border-amber-500/20",
    completed: "bg-blue-500/15 text-blue-400 border-blue-500/20",
    failed: "bg-stock-down/15 text-stock-down border-stock-down/20",
  };
  const labels: Record<string, string> = {
    active: "进行中",
    pending: "等待中",
    completed: "已完成",
    failed: "失败",
  };
  return (
    <span className={`px-2 py-0.5 rounded text-xs border ${styles[status] || "bg-muted text-muted-foreground border-border/40"}`}>
      {labels[status] || status}
    </span>
  );
}

export default function DataManagement() {
  const [sectors, setSectors] = useState<SectorItem[]>([]);
  const [selectedSector, setSelectedSector] = useState<SectorItem | null>(null);
  const [constituents, setConstituents] = useState<StockItem[]>([]);
  const [tasks, setTasks] = useState<CollectionTask[]>([]);

  const [loading, setLoading] = useState(true);
  const [constituentsLoading, setConstituentsLoading] = useState(false);

  const [newTaskName, setNewTaskName] = useState("");
  const [newTaskTarget, setNewTaskTarget] = useState("");
  const [newTaskType, setNewTaskType] = useState<"sector" | "codes">("sector");
  const [dialogOpen, setDialogOpen] = useState(false);

  const [sectorSearch, setSectorSearch] = useState("");

  useEffect(() => {
    loadData();
  }, []);

  const filteredSectors = useMemo(() => {
    if (!sectorSearch.trim()) return sectors;
    const search = sectorSearch.toLowerCase();
    return sectors.filter(s =>
      s.sector_name.toLowerCase().includes(search) ||
      s.sector_id.toLowerCase().includes(search)
    );
  }, [sectors, sectorSearch]);

  async function loadData() {
    setLoading(true);
    try {
      const [sectorRes, taskRes] = await Promise.all([
        api.get<SectorItem[]>("/sector/list"),
        api.get<CollectionTask[]>("/collection/tasks"),
      ]);
      setSectors(sectorRes.data);
      setTasks(taskRes.data);
    } catch (error) {
      console.error("Failed to load data:", error);
    } finally {
      setLoading(false);
    }
  }

  async function loadConstituents(sector: SectorItem) {
    setSelectedSector(sector);
    setConstituentsLoading(true);
    try {
      const res = await api.get<StockItem[]>(`/sector/constituents?sector=${encodeURIComponent(sector.sector_name)}`);
      setConstituents(res.data);
    } catch (error) {
      console.error("Failed to load constituents:", error);
    } finally {
      setConstituentsLoading(false);
    }
  }

  async function createTask() {
    if (!newTaskName || !newTaskTarget) return;

    const today = new Date();
    const oneYearAgo = new Date(today);
    oneYearAgo.setFullYear(today.getFullYear() - 1);
    const fmt = (d: Date) => d.toISOString().split("T")[0];

    const taskData = {
      task_name: newTaskName,
      task_type: newTaskType,
      target: newTaskTarget,
      data_types: ["daily", "money_flow"],
      start_date: fmt(oneYearAgo),
      end_date: fmt(today),
    };

    await api.post("/collection/tasks", taskData);

    setDialogOpen(false);
    setNewTaskName("");
    setNewTaskTarget("");
    loadData();
  }

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-bold text-foreground">数据管理</h1>
        <p className="text-sm text-muted-foreground mt-0.5">板块配置 · 采集任务</p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <Card>
          <CardHeader className="pb-3">
            <CardTitle className="text-sm text-muted-foreground uppercase tracking-wider">板块列表</CardTitle>
          </CardHeader>
          <CardContent>
            <div className="mb-3">
              <Input
                placeholder="搜索板块..."
                value={sectorSearch}
                onChange={e => setSectorSearch(e.target.value)}
              />
            </div>
            {loading ? (
              <div className="space-y-2">
                {[1,2,3,4,5].map(i => (
                  <div key={i} className="h-12 bg-secondary/30 animate-pulse rounded-lg" />
                ))}
              </div>
            ) : (
              <div className="space-y-2 max-h-[400px] overflow-y-auto">
                {filteredSectors.length > 0 ? (
                  filteredSectors.map(sector => (
                  <div
                    key={sector.sector_id}
                    className={`flex items-center justify-between p-3 rounded-lg cursor-pointer transition-colors border ${
                      selectedSector?.sector_id === sector.sector_id
                        ? "bg-gold/10 border-gold/30 text-gold"
                        : "bg-secondary/30 border-border/40 hover:bg-muted/30 hover:border-gold/15"
                    }`}
                    onClick={() => loadConstituents(sector)}
                  >
                    <span className="font-medium text-sm">{sector.sector_name}</span>
                    <span className="text-xs font-data text-muted-foreground">{sector.sector_id}</span>
                  </div>
                  ))
                ) : (
                  <div className="text-center py-4 text-muted-foreground text-sm">未找到匹配的板块</div>
                )}
              </div>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-3">
            <CardTitle className="text-sm">
              {selectedSector ? (
                <span className="flex items-center gap-2">
                  <span className="font-data text-gold">{selectedSector.sector_name}</span>
                  <span className="text-muted-foreground font-normal">成分股</span>
                </span>
              ) : (
                <span className="text-muted-foreground uppercase tracking-wider text-sm">选择板块查看成分股</span>
              )}
            </CardTitle>
          </CardHeader>
          <CardContent>
            {constituentsLoading ? (
              <div className="space-y-2">
                {[1,2,3,4].map(i => (
                  <div key={i} className="h-10 bg-secondary/30 animate-pulse rounded" />
                ))}
              </div>
            ) : selectedSector ? (
              <div className="space-y-2 max-h-64 overflow-y-auto">
                {constituents.map(stock => (
                  <div key={stock.stock_code} className="flex items-center justify-between p-2 bg-secondary/30 rounded border border-border/40">
                    <span className="font-data text-sm text-gold">{stock.stock_code}</span>
                    <span className="text-sm text-foreground">{stock.stock_name}</span>
                  </div>
                ))}
              </div>
            ) : (
              <div className="flex items-center justify-center h-32 text-muted-foreground text-sm">
                点击左侧板块查看成分股
              </div>
            )}
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader className="flex flex-row items-center justify-between pb-3">
          <CardTitle className="text-sm text-muted-foreground uppercase tracking-wider">采集任务</CardTitle>
          <Dialog open={dialogOpen} onOpenChange={setDialogOpen}>
            <DialogTrigger asChild>
              <Button size="sm">新建任务</Button>
            </DialogTrigger>
            <DialogContent>
              <DialogHeader>
                <DialogTitle>新建采集任务</DialogTitle>
              </DialogHeader>
              <div className="space-y-4 py-4">
                <div>
                  <label className="text-xs text-muted-foreground mb-1 block">任务名称</label>
                  <Input
                    value={newTaskName}
                    onChange={e => setNewTaskName(e.target.value)}
                    placeholder="银行板块日线采集"
                  />
                </div>
                <div>
                  <label className="text-xs text-muted-foreground mb-1 block">任务类型</label>
                  <Select value={newTaskType} onValueChange={v => setNewTaskType(v as "sector" | "codes")}>
                    <SelectTrigger>
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      <SelectItem value="sector">板块</SelectItem>
                      <SelectItem value="codes">指定股票</SelectItem>
                    </SelectContent>
                  </Select>
                </div>
                <div>
                  <label className="text-xs text-muted-foreground mb-1 block">
                    {newTaskType === "sector" ? "板块名称" : "股票代码"}
                  </label>
                  <Input
                    value={newTaskTarget}
                    onChange={e => setNewTaskTarget(e.target.value)}
                    placeholder={newTaskType === "sector" ? "银行" : "000001,600519"}
                  />
                </div>
                <Button onClick={createTask} className="w-full">创建</Button>
              </div>
            </DialogContent>
          </Dialog>
        </CardHeader>
        <CardContent>
          <div className="space-y-2">
            {tasks.map(task => (
              <div key={task.task_id} className="flex items-center justify-between p-3 bg-secondary/30 rounded-lg border border-border/40">
                <div>
                  <div className="font-medium text-sm text-foreground">{task.task_name}</div>
                  <div className="text-xs text-muted-foreground font-data mt-0.5">
                    {task.target} · {task.task_type} · {task.data_types.join(",")}
                  </div>
                </div>
                <StatusBadge status={task.status} />
              </div>
            ))}
            {tasks.length === 0 && (
              <div className="flex items-center justify-center h-24 text-muted-foreground text-sm">
                暂无采集任务
              </div>
            )}
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
