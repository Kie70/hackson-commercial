# CaseForge Showcase

CaseForge 的展示站。  
它不是一份普通研究博客，而是一个面向大学校园商赛的 AI 作战队展示页面：

- 首页解释我们看到了什么真实痛点
- 角色页解释为什么要把 AI 拆成五个职责
- 回放页展示一整次工作流如何交接
- 案例页展示最终能交到队伍手里的首版答辩材料

技术栈：Astro + Tailwind + Markdown content collection，适合直接部署到 Vercel。

## 本地启动

```bash
npm install
npm run dev
```

默认地址：

```text
http://localhost:4321
```

## 本地构建

```bash
npm run build
```

构建产物输出到：

```text
dist/
```

## 内容结构

```text
research-studio/
├── src/
│   ├── content/reports/         # 案例内容
│   ├── pages/index.astro        # 首页：问题、角色、工作流、证明、愿景
│   ├── pages/about.astro        # 方法页：团队怎么实际使用
│   ├── pages/architecture.astro # 角色页：五个 AI 角色的职责边界
│   ├── pages/replay/[slug].astro# 回放页：交接过程可视化
│   └── pages/reports/[slug].astro
├── public/
│   ├── figures/                 # 图表资源
│   └── decks/                   # 可下载的 PPT
└── astro.config.mjs
```

## 部署到 Vercel

```bash
git init
git add -A
git commit -m "init"
git remote add origin <your-repo>
git push -u origin main
```

然后在 Vercel 导入仓库即可。Astro 会被自动识别。

## 当前展示重点

当前站点重点不是“在线试用”或“开放所有人跑一遍”，而是把产品方向讲清楚：

- 为什么校园商赛队伍需要一套 AI 协作工作流
- 为什么不是一个聊天框就够了
- 为什么质疑角色会显著提高首版质量
- 这套结构未来如何长成更完整的校园产品

## 下一步最自然的扩展

- 扩更多赛道案例，例如咨询赛、营销赛、创业赛
- 加入评委问答训练页
- 加入战队记忆与赛道模板系统
- 加入真实队伍试用后的复盘记录
