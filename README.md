# clear-ai-tone

> 一个基于规则与本地脚本，先检测再改写的中文写作“去 AI 味”Skill。

## 项目简介

`clear-ai-tone` 是一个识别并清除中文文本“AI 味”的 Agent Skill。它不依赖禁用词黑名单，而是通过结构化规则清单与本地 Python 脚本，先客观扫描原文、定位问题，再依据最小干预原则改写。适用于 Claude Code、Cursor 等支持 Agent Skills 的环境。

## 核心特性

- 规则有据可依：`references/` 下整理多份规则文档，覆盖从词句到篇章结构的 AI 痕迹识别。
- 检测脚本本地化：`quick_scan.py` 与 `check_integrity.py` 无需调用大模型，即可扫描句长分布、套话密度、结构特征等，输出可复查的结果。
- 保留事实，最小改写：改写不引入原文没有的事实或数据，只针对命中的 AI 痕迹做最小调整。

## 目录结构

```
clear-ai-tone/
├── SKILL.md                 # Skill 入口
├── agents/openai.yaml       # Agent 配置示例
├── assets/icon.svg          # 项目图标
├── references/              # 规则参考文档（12 份）
└── scripts/                 # 检测脚本
    ├── check_integrity.py
    └── quick_scan.py
```

## 快速开始

放入 Agent Skills 路径（如 `~/.claude/skills/`），对话中提及“用 clear-ai-tone 检查这篇文章”即可触发。

本地运行检测脚本：

```bash
python scripts/quick_scan.py 你的文件.md
python scripts/check_integrity.py
```

## 设计思路

把“读着像 AI”这个模糊感受，拆解成可定位、可描述的句法或篇章特征，再针对命中特征做最小修改。例如段落开头直接下结论却不说明对象，脚本标出位置，改写时补上指代即可。
