# SDD 全局说明

SDD = Spec-Driven Development（规范驱动开发）或 Schema-Driven Development（Schema 驱动开发）。两种叫法指向同一个原则：**先写规格，再写实现，让规格成为可评审、可版本化、可执行的第一公民**，而不是写完代码就扔掉的脚手架。

## 它解决什么问题

AI 写代码越来越快，项目却越来越乱。根源是 **Vibe Coding 的四个痛点**：

| 痛点 | 表现 |
| --- | --- |
| 意图来源 | 一句话 prompt，随想随改，AI 猜来猜去 |
| 过程可见性 | 黑盒，改完才知道结果 |
| 漂移风险 | AI 顺手改掉不该动的逻辑，且无人察觉 |
| 可维护性 | 后人（甚至三个月后的自己）接不上 |

SDD 的解法是：把意图从聊天记录里**捞出来**，沉淀成一份可评审、可版本化的规格，每一步产出都成为下一步的输入依据。关了窗口，上下文不丢。

## 核心原则

1. **意图优先** —— 先定义 What（做什么）和 Why（为什么），再谈 How（怎么做）。Specify 阶段不谈技术栈。
2. **规格即真相源** —— 规格是单一真相源，不是第二真相源。所有实现和校验都从它派生。
3. **逐步精炼** —— 不是一次写完，而是多阶段细化（原则 → 规格 → 方案 → 任务 → 实现 → 收敛）。
4. **可执行 / 可验证** —— 规格要么机器可读（schema、类型、OpenAPI），要么有一道门禁验证实现符合规格。写完不校验的 spec 是形式主义。
5. **变更即提案** —— 每次变更收敛成一个可评审的单元（一份 diff / 一个 proposal），有明确的影响面清单。

## 标准工作流

```
Constitution → Specify → Plan + Tasks → Implement → Converge
    定红线        写规格        方案与任务      按任务实现    对照规格验收
                                                              ↑______缺口回补______|
```

- **Constitution**：定项目"基本法"（代码质量、测试标准、风格红线），整个项目只写一次。
- **Specify**：用自然语言描述要造什么，只讲 What/Why，不碰技术栈。
- **Plan + Tasks**：确定技术方案，拆成有依赖顺序的可执行任务清单。
- **Implement**：AI 按任务清单逐条实现，不越界。
- **Converge**：拿代码对照 spec 核对，发现缺口就补任务再跑一轮，直到 Converged——这是 Spec Kit 独有的、多数同类工具没有的"验收环节"。

## 两种落地形态

这是理解 SDD 的关键区分：

| | 文档型 spec | 机器可读 spec |
| --- | --- | --- |
| 载体 | Markdown（spec.md / proposal.md） | JSON Schema / OpenAPI / 类型定义 / protobuf |
| 读者 | 人 + AI 助手 | 机器（校验器、生成器、编译器） |
| 执行方式 | 靠 AI 自觉遵守 | 靠校验器强制，违规即失败 |
| 代表 | Spec Kit、OpenSpec | 本项目（free-for-creators） |
| 适用 | AI 生成代码、需人评审的变更 | 数据结构 / 接口 / 生成链路 |

一句话：**markdown spec 是"给人看的约定"，schema 是"给机器执行的契约"。** 能机器化的规则，就不要只写成 markdown——那是制造第二真相源。

## 工具生态

- **Spec Kit**（GitHub 官方，MIT）：六阶段流水线，`specify-cli`（uv/Python 安装），有 Constitution 与 Converge，严格但偏重。适合大项目、团队标准。
- **OpenSpec**（Fission-AI，MIT）：`propose → apply → archive`，每个变更一个文件夹（proposal + delta spec + tasks），归档时 delta 合并进主 specs。轻量、流式、适合小中型与 brownfield。
- **Kiro**（AWS）等：绑定各自 IDE 与模型，锁定性强，慎用。

三者解决的都是同一个问题（意图漂移），差异在仪式感重不重、锁不锁定工具链。

## 一个已落地的实例：free-for-creators

本项目没有引入 Spec Kit / OpenSpec 的 CLI，而是用了**机器可读 spec**这一形态，因为它本来就是"数据 + 确定性生成脚本"的项目，不是"AI 生成代码"的项目：

- `schema/entry.schema.json`、`schema/experience.schema.json` 是单一真相源；
- `build_readme.py`、`experiences.py` 从 schema 读字段、枚举、长度、pattern，不各自硬编码；
- 跨字段规则编码进 schema 的 `if/then`（editor aid），Python 侧保留同一条规则作为 CI 门禁（因 CI 不跑 JSON Schema 校验器）；
- `tests/test_schema_contract.py` 把"常量 ↔ schema 字段"的映射锁死，任何单边改动 CI 变红。

结论：**缺的不是工具，是"改规格时同步所有消费者"这道强制门。** 对已经机器化的项目，再叠一层 markdown spec 是倒退。

## 适用场景与边界

**值得用 SDD 的信号**：

- AI 辅助编码，且变更需他人评审；
- 数据结构 / 接口 / 生成链路驱动的项目；
- 团队协作，需要可追溯的"为什么这么设计"。

**用了反而过度（反模式）**：

- **spec 与实现两份漂移** —— spec 写完就再也不看，变成谎言；
- **spec 写太细** —— 把每个函数签名都写进 spec，退化成瀑布；
- **为仪式而仪式** —— 一次性脚本、纯内容型项目也套六阶段流水线；
- **已机器化的项目再叠 markdown** —— 制造第二真相源，反而要额外维护一致性。

**边界判断的一句话**：如果规则能被机器执行，就写成 schema 并用门禁强制；如果规则需要人判断（风格、证据、真实性），才写成文档/提案让人评审。
