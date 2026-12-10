# Schema 契约加固变更说明

日期：2026-12-06
范围：free-for-creators 的 Schema-Driven Development（SDD）链路优化，共三轮（P0 → P1 → P2）

## 背景与目标

项目的真值来源是 `schema/*.json` + `data/*.json`，由一组确定性 Python 脚本生成 README / 站点 / llms，并经 CI 门禁校验。诊断发现四个会持续咬人的问题：

1. **契约分散** —— 同一份规则被 `build_readme.py`、`check_entry.py`、`experiences.py` 各自重述，改一处漏一处就静默漂移。
2. **严重级别打架** —— 同一交叉规则在一个脚本是 warning、另一个是 error，contributor 单独跑其中一个会得到相反结论。
3. **跨字段条件只存在注释里** —— `contains_cc0 → mixed`、`cc0 → attribution ≠ required` 等规则没有编码进 schema。
4. **展示文案分散** —— 枚举值的中英文标签散落在 `build_readme.py` 与 `build_llms.py`。

目标：让两份 JSON Schema 成为完整、唯一的**结构契约**，其余消费者从它读取，任何单边改动都让 CI 变红而非漂移。

## 改动明细

### P0 — 契约锁定 + 提案模板

| 文件 | 改动 |
| --- | --- |
| `tests/test_schema_contract.py`（新建） | 13 个用例锁定 entry / experience 两份 schema 与各消费者的枚举、字段、长度、展示标签一致 |
| `schema/entry.schema.json` | description 由 "Editor aid — authoritative validation lives in scripts/..." 改为准确表述（结构契约的单一真相源） |
| `schema/experience.schema.json` | 同上 |
| `CONTRIBUTING.md` | 新增 "Changing the schema" 章节，用 6 个 checkbox 列清改 schema 必须同步的所有消费者与门禁 |

### P1 — experiences 契约化

| 文件 | 改动 |
| --- | --- |
| `scripts/experiences.py` | 新增 `_load_contract()` 从 `experience.schema.json` 读 required/optional/enum/长度/pattern/version；删除 `LANGS`、`MIN/MAX_TITLE`、`MIN/MAX_BODY`、`MAX_TAGS`、`REQUIRED_FIELDS`、`ID_RE/HANDLE_RE/DATE_RE/EVIDENCE_RE` 等约 15 行硬编码；version 校验与 `--json` 输出改用 `VERSION` 常量 |

`REPO` 保留字面量 —— 它用于拼 `ISSUE_FORM` / `DISCUSSIONS` 链接，属于仓库标识而非 note 契约。

### P2 — 交叉规则 schema 化 + 严重级别统一

| 文件 | 改动 |
| --- | --- |
| `schema/entry.schema.json` | entry 定义加 `allOf`，6 条 draft-07 `if/then` 编码跨字段规则 |
| `scripts/build_readme.py` | 3 处交叉规则由 warning 升级为 error（含反向），措辞对齐 `check_entry.py` |
| `scripts/check_entry.py` | 补上反向 `monetization: not-allowed` → `license_family: noncommercial` 规则；更新 `check_coherence` docstring |
| `tests/test_schema_contract.py` | 新增 `CrossFieldSchemaTests`，锁定 schema 恰好 6 条 `if/then` 且每条都在 `check_entry` 报 error |
| `CONTRIBUTING.md` | 更新 cross-field 清单项为"必须是 schema 的 if/then 且两脚本都报 error" |

编码进 schema `allOf` 的 6 条交叉规则：

1. `contains_cc0: true` → `license_family: mixed`
2. `license_family: noncommercial` → `monetization: not-allowed`
3. `monetization: not-allowed` → `license_family: noncommercial`（反向）
4. `license_family: cc0` → `attribution ≠ required`
5. `license_checked` 存在 → `license_source` 必填
6. `license_source` 存在 → `license_checked` 必填

## 验证结果

| 检查 | P0 | P1 | P2 |
| --- | --- | --- | --- |
| `test_schema_contract.py` | 13/13 | 通过 | 通过（含新增交叉规则测试） |
| 相关模块单元测试 | 142 | 152 | 113 |
| `build_readme.py --validate-only` | 11 分类 221 条目，exit 0 | — | exit 0 |
| `check_entry.py --all --offline` | 221 条目 0 错 | — | exit 0 |
| `experiences.py --check` | — | exit 0 | — |

注：全量 `python3 -m unittest discover` 在本机沙箱被 SIGKILL（137），源于既有的网络 / Chrome 类测试卡死，与本次改动无关（新增测试无网络、独立跑通过）。CI 有完整网络与 Chrome，不受影响。

## 边界与后续

- **schema 的 `if/then` 目前是 editor aid**：编辑器（VS Code 等装了 JSON Schema 插件）在写 `data/*.json` 时会即时标红，但 CI 仍由 Python 执行这些规则 —— 项目坚持零第三方依赖，未引入 `jsonschema`。两者靠 `CrossFieldSchemaTests` 锁死，不会漂移。
- **可选后续**：若想"Python 直接执行 schema、彻底删掉 Python 里的结构判断"，需引入 `jsonschema`（纯 Python 但非标准库），属独立决策。

## 文件变更清单

新增：

- `tests/test_schema_contract.py`

修改：

- `schema/entry.schema.json`
- `schema/experience.schema.json`
- `scripts/experiences.py`
- `scripts/build_readme.py`
- `scripts/check_entry.py`
- `CONTRIBUTING.md`
