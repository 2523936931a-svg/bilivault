## 这个 PR 做了什么

<!-- 简要说明改动内容与动机，例如：修复了…… / 新增了…… 命令 -->

## 关联 Issue

<!-- 例如 Closes #12 -->

## 自查清单

- [ ] 已运行 `python -m unittest discover -s tests -v`，全部通过
- [ ] 新增 / 修复的逻辑附带了离线测试（`tests/test_smoke.py`）
- [ ] 如改了 `viewer_assets/`，已重新 `build` 并检查亮色 / 深色与窄屏效果
- [ ] 已在 `CHANGELOG.md` 补充变更说明
- [ ] 未提交 `data/`、`viewer/`、`_pages/`、`archive.db`、`config/cookies.txt` 等本地数据
- [ ] 没有引入第三方运行时依赖（仍为纯标准库 + 纯静态前端）