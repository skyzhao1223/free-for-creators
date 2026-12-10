# free-for-creators 项目全局说明

一份对 free-for-creators（下称 ffc）的架构总览：它是什么、怎么组织、数据如何流动、由哪些门禁守护。

## 项目是什么

ffc 是一个**许可透明的创作者免费素材目录**，中英双语，发布在 GitHub Pages。它回答创作者在用一个"免费"素材前最该问、却最难从素材站首页看出来的问题：

1. **什么许可？** → `license` / `license_family` 列
2. **要不要署名？** → `attribution` 列
3. **能不能商用（货币化）？** → `monetization` 列

再加一个 `signup`（下载要不要注册）。

规模：221 个资源 / 11 个分类，全部条目以 JSON 存放在 `data/`，仓库本体 CC0 许可。条目覆盖音乐、音效、素材、照片、字体、图标、配色、视频制作、样机模板、3D 资产、搜索引擎。

## 目录结构

| 路径 | 职责 |
| --- | --- |
| `data/*.json` | **内容真相源** —— 11 个分类文件，每个条目一条记录 |
| `data/experiences/notes.json` | 第二数据线：创作者一手体验笔记（field notes） |
| `schema/entry.schema.json` | 条目的**结构契约**（字段、枚举、长度、交叉规则） |
| `schema/experience.schema.json` | 体验笔记的结构契约 |
| `scripts/*.py` | 17 个脚本：校验、生成、CI 辅助（见下） |
| `site/index.html` | 手写的单页应用（搜索 + 按 license/attribution 过滤） |
| `site/*`（生成部分） | 部署时由脚本生成、gitignored 的产物 |
| `tests/*.py` | 单元测试，锁契约与行为 |
| `.github/workflows/*.yml` | 7 个 GitHub Actions 工作流 |
| `assets/` | banner 与社交预览图 |
| `README.md` / `README.zh-CN.md` | 生成的中英双语文档 |
| `contributors.json` | 贡献者名单（发布时自动收集） |
| `docs/` | 审计与说明文档（不进 CI） |
| `free-for-creators-explainer/` | 宣传视频的素材工程 |

## 核心数据模型

一个 entry（条目）的关键字段：

- **身份**：`name`、`url`（HTTPS、无追踪参数、无 fragment、全库唯一）
- **许可**：`license`（自由文本，引用源的叫法）、`license_family`（受控枚举：`cc0` / `permissive` / `cc-by` / `site-free` / `mixed` / `noncommercial`）
- **使用条件**：`attribution`（`required` / `not-required` / `varies`）、`monetization`（`allowed` / `conditional` / `varies` / `not-allowed`）、`signup`
- **补充**：`notes` / `notes_zh`、`description` / `description_zh`、`submitted_by`、`contains_cc0`、`skip_linkcheck`、`linkcheck_js`、`license_checked` / `license_source`

两条数据线：

1. **entries** —— `data/*.json`，主目录。
2. **field notes** —— `data/experiences/notes.json`，创作者对某个 entry 的一手体验（做了什么、许可实际如何、踩了什么坑），每条锚定到 `entry_url`，并回链到本仓库的 issue / discussion / PR。

## 单一真相源与契约

这是本项目的 SDD 落地核心：

- `data/*.json` 是**内容**真相源，`schema/*.json` 是**契约**真相源。
- `build_readme.py`、`experiences.py` 从 schema 读字段、枚举、长度、pattern，**不各自硬编码**。
- 跨字段规则编码进 `schema/entry.schema.json` 的 `allOf`（6 条 `if/then`），给编辑器即时提示；CI 仍由 Python 执行同一条规则（因 CI 不跑 JSON Schema 校验器）。
- `tests/test_schema_contract.py` 把「脚本常量 ↔ schema 字段」的映射锁死，任何单边改动 CI 变红。

## 生成链路

```
data/*.json ── build_readme.py ──▶ README.md / README.zh-CN.md   （生成后提交）
            ── build_site.py   ──▶ site/data/*.json + all.html    （部署时生成，gitignored）
                                     + sitemap.xml + social-preview.png
            ── build_llms.py   ──▶ llms.txt / llms-full.txt       （部署时生成，gitignored）
```

- **手写**：`site/index.html`（SPA）、`site/404.html`、`site/robots.txt`、所有脚本与 schema。
- **生成并提交**：`README.md`、`README.zh-CN.md`、`contributors.json`。
- **生成但不提交（gitignored）**：`site/data/`、`all.html`、`changelog.html`、`feed.xml`、`sitemap.xml`、`social-preview.png`、`llms.txt`、`llms-full.txt` —— 原因是它们的内容依赖"最后触碰 data/ 的那次 commit"，提交的副本永远对不上 CI 计算值（见下）。

## 校验门禁（分层）

| 层 | 脚本 | 管什么 |
| --- | --- | --- |
| 结构 | `build_readme.py --validate-only` | 字段/枚举/长度/交叉规则（从 schema 读） |
| 质量与语义 | `check_entry.py` | 无证据的营销词、模糊数量、`conditional` 必须记录条件、URL 唯一性、许可出处成对、许可审计 |
| 第二数据线 | `experiences.py --check`、`sync_experiences.py --check` | note 锚定真实 entry、有仓库内 thread、读起来像故事 |
| 贡献者 | `sync_contributors.py --check` | contributors.json 合法 |
| PR 合约 | `check_pr.py` | 每个 PR 只加一个 entry、路径白名单、模板合规 |
| 链接 | `linkcheck.py`、`pr_linkcheck.py` | URL 可达、无追踪参数、软 404 |
| 响应式 | `check_responsive.py` | 真实 Chrome 下任何宽度不横向溢出 |

严重级别：结构/语义违规多为 error（阻断），翻译缺失、`signup` 未知等为 warning（不阻断）。

## CI 工作流（7 个）

| 工作流 | 触发 | 职责 |
| --- | --- | --- |
| `ci.yml` | PR / push | 单测 + 全部校验 + 构建 + 条件性 Chrome 响应式 |
| `pages.yml` | 发布输入 | 收集贡献者、重生成、渲染 banner、构建并部署站点 |
| `pr-contract.yml` | PR | 合约：单条目、模板、provenance |
| `pr-linkcheck.yml` | PR | 只查新增条目的链接 |
| `linkcheck.yml` | 每周 | 全量链接检查，发现死链开 issue |
| `license-audit.yml` | 每月 | 许可出处审计，按风险排序出 issue |
| `experiences.yml` | 议题 | 收集并落 field note 提案 |

## 关键设计决策

这些是项目反复出现、写进代码注释的"宪法"，改动它们意味着改项目本质：

1. **生成物不提交，除非是文档** —— 生成产物若含"自己的 commit 日期"就永不提交，否则每次数据改动都会卡在自己的 sync check 上。
2. **零第三方依赖（Stdlib only）** —— 所有脚本只用标准库，贡献者无需 pip/npm。这也是"CI 不跑 JSON Schema 校验器、由 Python 执行规则"的原因。
3. **文档即契约 + 测试锁定** —— 契约以 schema 为准，测试把「文档/模板 ↔ 实现」锁死（如 `test_pr_contract.py` 重读 PR 模板、`test_schema_contract.py` 锁 schema）。
4. **校验分层** —— schema 管结构、`check_entry.py` 管语义，机器能表达的交给 schema，需要人判断的（风格、证据、真实性）留在 Python。
5. **不删除，而是标注** —— 无法读到许可条款的条目保留并标"未验证"，绝不为了条目数干净而删掉，因为"可见的缺口"好过"不可见的错误"。

## 常用命令

```bash
python3 scripts/build_readme.py --validate-only   # 只校验数据
python3 scripts/build_readme.py --check           # README 是否与 data/ 同步
python3 scripts/build_readme.py                   # 重新生成 README
python3 scripts/check_entry.py --all --offline    # 审计全部条目质量
python3 scripts/experiences.py --check            # 校验 field notes
python3 scripts/build_site.py                     # 构建站点产物
python3 -m unittest discover -s tests -t .        # 跑全部单测
```
