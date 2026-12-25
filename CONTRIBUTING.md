# 参与贡献 BiliVault

感谢你愿意改进 BiliVault！无论是修 bug、加功能、改文档还是提建议都很欢迎。

## 开发环境

- Python 3.10+
- 运行时代码**只用标准库**（不要引入 `requests`、`beautifulsoup4` 等第三方依赖）
- `yt-dlp` / `ffmpeg` 只用于下载视频，属于可选外部程序

```bash
git clone https://github.com/2523936931a-svg/bilivault.git
cd bilivault
python -m unittest discover -s tests -v
python -m compileall -q bilivault tests
```

## 提交前自查

- 新增 / 修复逻辑尽量附带**离线测试**（写在 `tests/test_smoke.py`，不联网，用合成数据）
- 如果改了 `bilivault/viewer_assets/`，运行 `python -m bilivault build` 重建 `viewer/`，
  并检查亮色 / 深色、桌面 / 窄屏下的显示效果
- 在 `CHANGELOG.md` 顶部补一条变更说明
- 不要在仓库里提交 `config/cookies.txt`、`data/`、`viewer/`、`_pages/`、`archive.db`（都已在 `.gitignore` 中）
- 旧存档没有数据时 `tests` 仍应全部通过

## 代码风格

- 4 空格缩进，文件保持 UTF-8；核心逻辑放在 `bilivault/` 包内，CLI 只负责参数解析与输出
- 用户可见文案、注释用中文；函数保持短小，命名直白
- 前端不引入构建工具与第三方库，保持纯 HTML/CSS/JS 可直接离线打开

## 提交 PR

1. 从 `main` 开一个分支；
2. 提交信息说明「改了什么 / 为什么」；
3. PR 描述里关联对应 Issue，并勾选自查清单；
4. 大改动尽量拆成多个小 PR，方便 review。

## 报告问题

- 使用 [Issue 模板](https://github.com/2523936931a-svg/bilivault/issues/new/choose)；
- **不要**在 Issue 里贴 Cookie、`SESSDATA`、`bili_jct` 或他人的个人隐私信息；
- 涉及抓取失败的问题，请附上命令、报错日志（可打码）与发生时间。