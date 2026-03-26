# xhs-content-pipeline

一个本地脚本项目：内置 100 本经典书单，每天自动推荐 1 本书，生成可直接发布的读书介绍文案，并把标题和正文排版成多张图片。

## 用法

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python3 main.py
```

查看 100 本书目录：

```bash
python3 main.py --list
```

## AI 配置

在项目根目录新建 `.env`：

```bash
LLM_BASE_URL=https://openrouter.ai/api/v1
LLM_API_KEY=你的key
LLM_MODEL=openrouter/free
```

然后直接运行：

```bash
python3 main.py
```

如果没配 `.env`，脚本会自动退回本地模板生成。

## 输出

- 终端直接打印当天推荐结果
- `output/summary.md`
- `output/<书名>/01.png`
- `output/<书名>/02.png`

## 自动存小红书草稿

先确保你已经在这台电脑登录过小红书创作平台：

```bash
python3 save_to_draft.py --login
```

然后直接生成当天内容并保存到草稿箱：

```bash
python3 save_to_draft.py
```

这个命令会按书单顺序取“下一本还没进过草稿箱的书”，不会重复。

指定某本书：

```bash
python3 save_to_draft.py --index 5
```

如果某本书已经进过草稿箱，默认会拦住；确实要重发再加：

```bash
python3 save_to_draft.py --index 5 --force
```

安装 macOS 每日定时任务，例如每天 `09:00` 自动存草稿：

```bash
python3 install_schedule.py --time 09:00
```

默认会把草稿生成结果输出到 `output/drafts/<书名>/`。
进度状态会记录在 `output/draft_state.json`。

## 可调参数

- `LLM_BASE_URL` / `LLM_API_KEY` / `LLM_MODEL`：接入兼容 OpenAI 的模型服务
- `XHS_CREATOR_HOME_URL` / `XHS_CREATOR_LOGIN_URL` / `XHS_CREATOR_PUBLISH_URL`：小红书创作页地址
- `python3 main.py --date 2026-03-26`：指定某一天的书
- `python3 main.py --index 18`：直接指定第几本书

## 说明

- 默认从 `2026-01-01` 开始循环 100 本书，每天 1 本。
- 没配 AI 时，会用本地模板生成读书推荐文案。
