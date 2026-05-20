# A股数据分析平台

<div align="center">

[![版本](https://img.shields.io/badge/version-0.1.0-blue.svg)](./backend/src/main.py)
[![Python](https://img.shields.io/badge/python-3.11+-green.svg)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.110-green.svg)](https://fastapi.tiangolo.com/)
[![React](https://img.shields.io/badge/React-19-blue.svg)](https://react.dev/)
[![License](https://img.shields.io/badge/license-MIT-yellow.svg)](LICENSE)

专为有经验的个人投资者打造的数据分析与回测工具

[功能介绍](#功能介绍) · [快速开始](#快速开始) · [使用指南](#使用指南) · [项目结构](#项目结构) · [API文档](#api文档) · [常见问题](#常见问题) · [开源贡献](#开源贡献)

</div>

---

## 你的贴心投资助手

你是否曾为这些问题烦恼？

- 想看看某只股票的历史走势，却找不到好用的工具
- 想验证自己的投资策略，却不知道怎么回测
- 各种数据分散在不同的网站，整合起来太麻烦

**这就是我们做这个平台的初衷** —— 让投资数据分析变得简单、直观、开箱即用。

---

## 功能介绍

### 行情数据，一目了然

- **K线图表** - 查看日/周/月K线，支持多种技术指标
- **实时行情** - 股票报价、涨跌幅、成交量实时更新
- **板块走势** - 行业板块涨跌排行榜，快速定位热点

### 回测验证心中有数

- **历史回测** - 用真实历史数据验证你的策略
- **多种指标** - 夏普比率、最大回撤、年化收益等
- **可视化报告** - 图表展示策略表现，一目了然

### 智能缓存，响应迅速

- 多数据源自动切换，本地缓存加速
- 不再长时间等待，数据秒级加载

### 界面简洁，上手即用

- 现代化Web界面，美观易读
- 无需复杂配置，安装后直接使用
- 支持暗色模式，护眼舒适

---

## 快速开始

### 环境要求

- [Docker](https://www.docker.com/) 已安装并运行
- 4GB+ 可用内存

### 启动服务（3步搞定）

```bash
# 1. 克隆项目
git clone https://github.com/your-repo/adata.git
cd adata

# 2. 一键启动
docker-compose up -d

# 3. 打开浏览器访问
#    前端界面：http://localhost:3000
#    API文档：http://localhost:8000/docs
```

> 💡 **提示**：首次启动会自动下载依赖镜像，请确保网络通畅。

### 停止服务

```bash
docker-compose down
```

### 更新版本

```bash
git pull origin main
docker-compose up -d --force-recreate
```

---

## 使用指南

### 查看股票K线

1. 在搜索框输入股票代码或名称（如 `000001` 或 `平安银行`）
2. 选择时间范围（日K/周K/月K）
3. 点击查询，图表即时呈现

### 板块行情

1. 点击「板块」标签
2. 查看行业板块涨跌排行
3. 点击板块名称，查看该板块下所有股票

### 运行回测

1. 点击「回测」标签
2. 选择策略类型和参数
3. 设置回测时间范围
4. 点击「开始回测」，等待结果

---

## 项目结构

```
adata/
├── backend/                    # 后端服务
│   ├── src/
│   │   ├── api/               # API路由层
│   │   │   └── routes/        # 各模块路由
│   │   │       ├── kline.py   # K线数据
│   │   │       ├── quote.py   # 实时行情
│   │   │       ├── sector.py  # 行业板块
│   │   │       ├── collection.py  # 数据采集
│   │   │       └── backtest.py    # 回测引擎
│   │   ├── core/              # 核心业务逻辑
│   │   ├── data/              # 数据层
│   │   │   ├── sources/       # 数据源适配器
│   │   │   ├── fetcher.py     # 数据获取
│   │   │   ├── redis_cache.py # 缓存
│   │   │   └── metadata.py    # 元数据
│   │   ├── backtest/          # 回测引擎
│   │   ├── main.py            # 应用入口
│   │   └── config.py          # 配置
│   ├── tests/                 # 测试
│   └── requirements.txt       # Python依赖
├── frontend/                   # 前端应用
│   ├── src/
│   │   ├── components/        # UI组件
│   │   ├── hooks/             # React Hooks
│   │   ├── pages/             # 页面
│   │   └── App.tsx            # 入口
│   ├── package.json
│   └── Dockerfile
├── docs/                      # 文档
├── data/                      # 数据存储
├── docker-compose.yml         # Docker编排
└── README.md
```

---

## 技术栈

| 分类 | 技术 | 说明 |
|------|------|------|
| **后端** | FastAPI + Python 3.11 | 高性能异步API |
| | DuckDB + Redis | 数据存储与缓存 |
| | AKShare + Baostock | 金融数据源 |
| **前端** | React 19 + TypeScript | 现代Web应用 |
| | Vite + TailwindCSS | 快速构建 |
| | ECharts | 图表可视化 |
| **部署** | Docker Compose | 一键部署 |

---

## API文档

服务启动后访问 **http://localhost:8000/docs** 查看完整API文档（Swagger UI）。

### 常用接口

| 接口 | 路径 | 说明 |
|------|------|------|
| 健康检查 | `GET /health` | 服务是否正常运行 |
| K线数据 | `GET /api/kline` | 历史K线查询 |
| 实时行情 | `GET /api/quote` | 当前报价 |
| 板块信息 | `GET /api/sector` | 行业板块 |
| 回测 | `POST /api/backtest` | 执行回测 |
| WebSocket | `WS /ws` | 实时数据推送 |

---

## 常见问题

### Q: 支持哪些股票？

A: 目前支持沪深A股主要股票，数据来源于AKShare和Baostock。

### Q: 数据多久更新一次？

A: 行情数据实时采集，缓存后供查询使用。具体更新频率取决于数据源。

### Q: 支持手机访问吗？

A: 支持，界面已做响应式设计，手机和平板也能正常使用。

### Q: 可以回测哪些策略？

A: 平台提供基础的均线策略、金叉死叉等常见策略，也支持自定义策略（需要编写Python代码）。

---

## 开源贡献

欢迎提交 Issue 和 Pull Request！

```bash
# 1. Fork 本仓库

# 2. 创建特性分支
git checkout -b feature/your-feature

# 3. 提交更改
git commit -m 'Add some feature'

# 4. 推送分支
git push origin feature/your-feature

# 5. 创建 Pull Request
```

---

## 许可证

本项目基于 [MIT License](LICENSE) 开源，你可以自由使用、修改和分发。

---

## 致谢

特别感谢以下开源项目：

- [AKShare](https://github.com/akfamily/akshare) - 专业金融数据接口
- [FastAPI](https://github.com/tiangolo/fastapi) - 优雅的Python Web框架
- [Lightweight Charts](https://tradingview.github.io/lightweight-charts/) - 高性能K线图
- [shadcn/ui](https://ui.shadcn.com/) - 精美的React组件库