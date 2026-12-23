# AI 会调光，但不懂「我要专注」——LIP 补上照明协议的语义层

> 一句话定位：LIP（Lighting Intent Protocol）不替代 DALI、Matter 或 DMX，而是架在它们之上，让 AI 与人用同一套「意图」语言描述想要的光，并把意图安全地翻译成具体总线命令。

## 从一个很普通的请求开始

对 AI 助手说一句「把会议室灯光调成专注模式」，它应该做什么？

如果面前是一套 DALI 系统，它得先知道：哪几盏灯在这个房间、地址 `A:12` 的镇流器支持 DAPC 还是只能开关、色温走不走 DT8、亮度 400 lx 对应哪个 DAPC 数值、这盏灯声明的蓝光危害等级是多少、当前有没有人已经锁定了安全策略。

这些问题的答案，今天散落在设备说明书、网关私有接口和调试表格里。现有照明协议能很好地回答「把地址 12 调到 156」，却不回答「这个房间能做什么」和「为什么不能这样做」。

## 不缺传输协议，缺的是语义层

| 协议 | 擅长什么 | 对 AI 的缺口 |
|---|---|---|
| DALI / D4i | 灯具内数据、资产与能耗 | 命令导向，没有语义意图 |
| Matter | 跨生态互操作 | 设备模型，不是意图模型 |
| TALQ | 管理平台 ↔ 网关 | 户外照明，仍是命令式 |
| DMX / sACN | 舞台灯光的传输 | 原始通道值，没有语义 |

它们都是优秀的「动词」，但没有「主语能做什么」和「目的是什么」。于是每个 AI 应用都在重复造轮子：自己爬设备清单、自己写提示词解释 DALI 地址、自己硬编码安全限制。

LIP 的选择是**不做传输层**，而是补上这一层语义：

![LIP 分层架构图](images/LIP-architecture.png)

*图：调用方通过 MCP / REST 提交意图，LIP Core 完成能力匹配、冲突消解与合规判定，再由协议适配器与 Transport 翻译成真实总线命令；安全与合规贯穿全链路。*

## 三个关键设计

**能力先于控制。** 每盏灯先用一份机器可读的 Capability 文档声明自己：支持的意图类型、照度与色温范围、光学测量数据、风险组、最大功率、以及总线协议和地址。AI 只能提出设备能力范围内的意图，不靠猜。语义词表采用「核心枚举 + `vendor:` 扩展」，未知标签降级处理，不给生态加锁。

**安全即协议，而不是应用层的自觉。** 光生物安全（IEC 62471 蓝光危害风险组）和频闪（IEEE 1789、PstLM、SVM）直接写进约束与校验链路。冲突消解按 `(tier, source, time)` 排序——`tier 0 safety > 1 policy > 2 user > 3 AI`，安全策略不可被 AI 覆盖；缺少测量数据的设备触发 fail-closed，不会静默放行。合规判定在意图落地前自动执行，同一批灯具在不同用途档位（通用 / 办公 / 敏感人群）下的通过情况，可以在[公开对比页](https://kudled001-source.github.io/lighting-intent-protocol/)上一目了然。

**决策可解释。** 每次意图执行都带一条理由轨迹：候选设备、合规检查、胜出者、被拒原因。配合 TTL 与树形租户作用域（`campus > building > floor > room > zone`），AI 可以放心地让出控制权，人也能事后追问「为什么是这盏灯被调亮了」。

![LIP 意图执行时序与决策轨迹](images/LIP-execution-trace.png)

*图：一次 `lip.apply_intent` 的完整时序——作用域与能力匹配、按 tier 消解冲突、合规判定、翻译成 `DeviceCommand` 并送达总线；下方是随执行返回的 `ExecutionPlan.trace`，以及三条 fail-closed 分支。*

## 对 AI Agent 原生友好

LIP 自带 MCP Server，暴露 5 个工具：`lip.discover`、`lip.describe_capability`、`lip.apply_intent`、`lip.explain`、`lip.release`；同时提供 JSON Schema 与 FastAPI REST 参考实现。智能体不需要理解 DAPC 帧或 DMX 通道，只需要表达意图并读取解释。

如果厂商想接入，改动也停在边界上：LIP 把意图翻译成 `DeviceCommand`，厂商只需实现 `Transport.send()` 把帧送到自己的总线。仓库里给出一个完整的 [RS485 DALI 网关适配示例](https://github.com/kudled001-source/lighting-intent-protocol/tree/master/examples/rs485-dali-gateway)：私有帧封装、字节填充、ACK/NAK 重试、全部 DALI 子帧（DAPC + DT8）覆盖，核心协议零改动。

## 边界与现状

LIP 明确**不做**的事：不定义新的物理传输、不负责设备发现与 Commissioning、不替网关做厂商私有帧规范。这些本就属于网关和既有标准的职责。

v0.1 已功能完整（feature-complete）：核心规范、JSON Schema、Python SDK、REST、MCP Server、自然语言端到端 Demo、DALI/Matter/DMX 适配器、串口/UDP/HTTP 网关 Transport、光生物安全与频闪自动合规判定、合规可视化页面，127 个测试全部通过。上下文层与自适应闭环规划在 v0.2 / v0.3。

## 欢迎一起把语义层做实

- 仓库：[github.com/kudled001-source/lighting-intent-protocol](https://github.com/kudled001-source/lighting-intent-protocol)
- 在线合规对比页：[kudled001-source.github.io/lighting-intent-protocol](https://kudled001-source.github.io/lighting-intent-protocol/)
- 核心设计文档：[docs/lip-v0.1-core-design.md](https://github.com/kudled001-source/lighting-intent-protocol/blob/master/docs/lip-v0.1-core-design.md)

如果你在做照明网关、智能空间或 AI Agent，欢迎提 Issue 聊聊：哪些语义是真实项目里最缺的？哪类设备的 Capability 最难描述？协议的价值不在纸面，而在足够多的真实设备愿意用同一种方式开口说话。
