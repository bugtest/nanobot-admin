# Nanobot Web Admin Interface

一个轻量级的 Flask Web 管理界面，用于管理 nanobot AI 助手框架。

## 功能特性

- **仪表盘**: 系统概览、会话统计、渠道状态
- **会话管理**: 查看、清空、删除会话
- **渠道状态**: 查看各聊天渠道启用状态
- **配置管理**: 查看 Agent、Provider、Tools 配置

## 快速开始

### 1. 安装依赖

```bash
cd nanobot
pip install -r web/admin/requirements.txt
```

或者直接安装 Flask:

```bash
pip install flask
```

### 2. 启动管理界面

```bash
# 默认端口 5000
./web/admin/run.sh

# 自定义端口
./web/admin/run.sh 8080

# 调试模式
DEBUG=true ./web/admin/run.sh
```

### 3. 访问界面

打开浏览器访问: http://localhost:5000

## 项目结构

```
web/admin/
├── app.py           # Flask 主应用
├── run.sh           # 启动脚本
├── requirements.txt # Python 依赖
├── templates/       # HTML 模板
│   ├── base.html
│   ├── index.html
│   ├── sessions.html
│   ├── config.html
│   └── channels.html
└── static/         # 静态资源
    ├── style.css
    └── app.js
```

## API 端点

| 端点 | 方法 | 描述 |
|------|------|------|
| `/api/status` | GET | 获取系统状态 |
| `/api/sessions` | GET | 列出所有会话 |
| `/api/sessions/<key>` | GET | 获取会话详情 |
| `/api/sessions/<key>` | DELETE | 清空会话 |
| `/api/config` | GET | 获取配置 |
| `/api/config/save` | POST | 保存配置 |
| `/api/channels` | GET | 获取渠道状态 |
| `/api/agents` | GET | 获取 Agent 配置 |
| `/api/providers` | GET | 获取 Provider 配置 |
| `/api/tools` | GET | 获取 Tools 配置 |

## 注意事项

- 管理界面需要能够读取 `~/.nanobot/config.json` 配置文件
- 会话数据存储在 `~/.nanobot/sessions/` 目录
- 管理界面为只读视图，修改配置功能需要 nanobot 服务配合
