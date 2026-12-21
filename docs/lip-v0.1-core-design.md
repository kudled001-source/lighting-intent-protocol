# LIP v0.1 — Lighting Intent Protocol 核心设计规范

- **状态**: Draft v0.1（核心设计已定稿；5 项关键决策已决议，见第 9 节）
- **定位**: 面向 AI 时代的开源照明控制协议，语义层 / 意图层协议
- **许可证**: 建议 Apache-2.0（与 ALPINE 对齐，利于生态采用）
- **MVP 范围**: 能力层（Capability）+ 意图层（Intent）
- **交互范式**: JSON Schema + REST / MCP

---

## 1. 定位与边界

LIP 不是又一套传输协议，而是**架在现有协议之上的语义层**。它标准化三件现有协议都没做的事：

1. AI 如何读懂一盏灯"能做什么"（能力自描述）
2. AI 如何下达"想要什么效果"而非"调哪个参数"（意图）
3. 意图如何安全、可解释地收敛为执行（闭环与约束）

**边界声明**：LIP 不定义物理层、链路层、寻址方式与线缆规范。DALI/D4i、Matter、DMX/sACN、BLE Mesh 是 LIP 的执行末端，通过桥接层接入。LIP 与 TALQ 是互补关系——TALQ 管 CMS 到网关的指令式管理，LIP 管 AI 到语义层的意图表达。

---

## 2. 设计原则

| 原则 | 含义 |
|---|---|
| 意图与执行解耦 | AI 说"做什么"，本地控制器决定"怎么做"；断网时本地仍可运行 |
| 安全即协议 | 光生物安全、频闪、功率上限是 Schema 内的硬约束，不可被意图覆盖；执行前自动判定合规（见 §9.6） |
| 可解释性 | 每次意图执行都附带决策理由、影响范围与使用的上下文 |
| 隐私优先 | 上下文尽量本地推理，默认不上云；意图可脱敏上报 |
| 能力先于控制 | 任何意图必须落到已声明能力的交集内，否则拒绝并说明 |

---

## 3. 架构总览

```
┌─────────────────────────────────────────────┐
│  AI Agent / LLM        （语义意图源）       │
└────────────────────┬────────────────────────┘
                     │ JSON / MCP
┌────────────────────▼────────────────────────┐
│  LIP 核心（v0.1 实现两层，虚线为后续）      │
│  ┌───────────────────────────────────────┐  │
│  │ 意图层 Intent                         │  │
│  │  词汇表 · 目标 · 约束 · 优先级 · 冲突 │  │
│  ├───────────────────────────────────────┤  │
│  │ 能力层 Capability                     │  │
│  │  身份 · 位置 · 能力 · 状态 · 约束     │  │
│  ├╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌┤  │
│  ┆ 上下文层 Context  （v0.2，规划）      ┆  │
│  ├╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌┤  │
│  ┆ 自适应闭环 Adaptive（v0.3，规划）    ┆  │
│  └───────────────────────────────────────┘  │
└────────────────────┬────────────────────────┘
                     │ 语义 → 参数映射
┌────────────────────▼────────────────────────┐
│  桥接层 / Adapter                           │
│  Matter │ DALI/D4i │ DMX/sACN │ BLE Mesh    │
└─────────────────────────────────────────────┘
```

---

## 4. 能力层规范（Capability Schema）

能力层是 AI 可读的设备自描述。核心字段：

| 字段 | 类型 | 说明 |
|---|---|---|
| `id` | string (URN) | 设备全局唯一标识 |
| `type` | enum | `luminaire` / `sensor` / `controller` / `group` |
| `location` | object | 建筑/楼层/房间/区域的空间语义 |
| `semantics` | string[] | 语义角色标签，核心词表 + `vendor:` 命名空间扩展（见 9.1） |
| `capabilities` | object[] | 可接受的意图类型及其参数范围 |
| `telemetry` | string[] | 可上报的状态量 |
| `constraints` | object | 安全与物理硬约束 |
| `bridge` | object | 底层协议与地址（对 AI 透明） |

### 示例

```json
{
  "lip": "1.0",
  "id": "urn:lip:h1:3f:open-office:north:lum-001",
  "tenant": "acme-hq",
  "type": "luminaire",
  "location": { "building": "H1", "floor": 3, "room": "open-office", "zone": "north-window" },
  "semantics": ["task", "ambient", "vendor:acme:retail-highlight"],
  "capabilities": [
    {
      "intent": "illuminance",
      "range_lx": [100, 750],
      "spectrum": { "cct_k": [2700, 6500], "cri_min": 80 },
      "dimming": "continuous"
    },
    {
      "intent": "atmosphere",
      "supported": ["focus", "relax", "energize"]
    }
  ],
  "telemetry": ["power_w", "temperature_c", "operating_hours", "faults"],
  "constraints": {
    "max_power_w": 65,
    "flicker_pst_lm_max": 1.0,
    "photobiological_risk_group": "RG0"
  },
  "bridge": { "protocol": "dali-2", "address": "A:12" }
}
```

**关键点**：`bridge` 字段让 AI 无需理解 DALI 地址或 Matter Cluster，`constraints` 把安全边界写进协议而非实现细节。

---

## 5. 意图层规范（Intent Schema）

意图层定义"想要什么效果"。v0.1 的意图词汇表（最小集）：

| 意图 | 语义 | 关键参数 |
|---|---|---|
| `illuminance` | 达到目标照度 | `target_lx`, `cct_k` |
| `atmosphere` | 氛围模式 | `mood`: focus / relax / energize |
| `accent` | 突出主体 | `target`, `contrast_ratio` |
| `circadian` | 节律照明 | `phase`, `melanopic_ratio` |
| `energy` | 节能优先 | `budget_w`, `comfort_floor` |
| `release` | 释放/恢复默认 | `scope` |

### 示例

```json
{
  "lip": "1.0",
  "intent_id": "int-20261221-001",
  "tenant": "acme-hq",
  "tier": 3,
  "intent": "atmosphere",
  "target": { "zone": "north-window", "scope": "room" },
  "value": "focus",
  "constraints": {
    "energy_budget_w": 300,
    "window": "09:00-12:00",
    "respect_circadian": true
  },
  "ttl_seconds": 14400,
  "explain": "上午专注场景，优先提升警觉度同时控制能耗",
  "source": "agent"
}
```

`priority` 已被分层模型取代：用 `tier`（0-3，见 9.2）+ `source` 表达权限层级，不再由 AI 自赋数值。

### 冲突消解规则（确定性）

多个意图作用于同一目标时，按以下顺序收敛：

1. **硬约束优先**：`constraints` 中的安全项不可被任何意图覆盖
2. **层级优先**：`tier` 数值低者胜（T0 安全 > T1 策略 > T2 用户 > T3 AI），下层永不覆盖上层
3. **同层排序**：同 tier 内按 `source` 权限、再按时间（新者胜）与能耗预算（更低者胜）收敛
4. **时间窗口**：仅当前时间落在 `window` 内、且未超过 `ttl_seconds` 的意图生效
5. **作用域校验**：`target` 必须在调用者 `tenant` 的授权子树内，越界直接拒绝（见 9.4）
6. **无法收敛**：返回 `conflict` 状态 + 冲突意图列表 + 建议，绝不静默覆盖

---

## 6. 交互范式：JSON Schema + REST / MCP

### REST 端点（v0.1）

| 方法 | 路径 | 用途 |
|---|---|---|
| `GET` | `/lip/v1/capabilities` | 发现全部设备能力 |
| `GET` | `/lip/v1/capabilities/{id}` | 查询单设备能力 |
| `POST` | `/lip/v1/intents` | 提交意图，返回 `intent_id` 与执行计划 |
| `GET` | `/lip/v1/intents/{id}` | 查询意图执行状态 |
| `GET` | `/lip/v1/explanations/{id}` | 获取决策解释 |
| `POST` | `/lip/v1/intents/{id}/release` | 释放意图，恢复上级策略 |

### MCP Tools（面向 AI Agent）

| Tool | 说明 |
|---|---|
| `lip.discover` | 列出可用设备及语义能力 |
| `lip.describe_capability` | 返回某设备的完整能力描述 |
| `lip.apply_intent` | 提交一个意图，返回计划与解释 |
| `lip.explain` | 解释某次意图的决策依据 |
| `lip.release` | 释放意图 |

MCP 是 LIP 的关键差异化——它让 LIP 原生对接主流 AI Agent 生态，D4i/Matter/TALQ 都没做这一层。

---

## 7. 与现有标准的关系

| 协议 | 关系 | 桥接方式 |
|---|---|---|
| DALI / D4i | 执行末端，提供资产/诊断/能耗数据 | 能力层 `bridge.protocol = dali-2` |
| Matter | 执行末端，提供跨生态连接 | 映射到 Level Control / Color Control Cluster |
| TALQ | 上层互补，管 CMS↔网关管理 | LIP 意图可下发为 TALQ 指令 |
| DMX / sACN | 执行末端（舞台/景观） | 意图映射为 DMX 通道值 |
| GDTF / UDR | 语义模型参考 | 借鉴设备语义描述思路 |

---

## 8. MVP 范围与路线图

### v0.1（当前）
- [x] 能力层 Schema 定稿
- [x] 意图层词汇表与冲突消解定稿
- [x] JSON Schema 文件与校验器
- [x] REST 参考实现（含模拟桥接）
- [x] MCP Server 参考实现
- [x] 自然语言端到端演示：AI 调用 LIP 控制模拟灯具
- [x] 真实硬件适配器骨架（DALI/D4i、Matter、DMX/sACN）
- [x] 真实网关 Transport 实现（串口 / UDP / 厂商 HTTP SDK）+ 配置化路由绑定
- [x] 光生物安全与频闪自动合规判定（见 §9.6，由 v0.3 提前）
- [x] 合规判定可视化对比页面

**v0.1 功能已完整**（feature-complete）。

### v0.2（规划）
- 上下文层：人/空间/环境/能耗的标准化语义
- 更丰富的意图词汇（场景理解、多目标优化）

### v0.3（规划）
- 自适应闭环：可解释性、回滚、学习反馈
- 测量反馈回路（遥测 → 合规重判）
- ~~真实网关 Transport 实现（串口 / UDP / 厂商 SDK）~~ 已提前至 v0.1 完成

---

## 9. 关键决策（已决议 v0.1）

以下五项曾为开放问题，现已决议并生效。

### 9.1 语义词表 —— 混合模式
核心语义角色采用固定词表，同时允许厂商命名空间扩展。
- 核心词表（封闭枚举）：`task` / `ambient` / `accent` / `focus` / `wash` / `emergency` / `circulation`
- 厂商扩展：以 `vendor:` 前缀，如 `vendor:acme:retail-highlight`
- AI 遇到未知 `vendor:` 标签时降级为通用处理，不得据此执行安全敏感动作

### 9.2 优先级 —— 分层模型
优先级不是单一数字，而是 `(tier, source, time)` 三元组。层级固定：

| tier | 层级 | 来源 | 可否被覆盖 |
|---|---|---|---|
| 0 | Safety 安全与应急 | 系统级 | 不可覆盖 |
| 1 | Policy 策略引擎 | 建筑管理 / 节能规则 | 仅同级更高权限 |
| 2 | User 用户偏好 | 用户显式设定 | 同级更新者胜 |
| 3 | Agent AI 意图 | AI 自动生成 | 可被任意上层覆盖 |

跨层一律低 tier 数值优先；同层内按 source 权限、时间、能耗预算收敛。AI 永远不能覆盖安全与策略层。

### 9.3 意图过期时间 —— 定义，按类型设默认值
每个意图携带 `ttl_seconds` 或 `expires_at`。默认值：
- `atmosphere` / `accent`：14400 秒（4 小时）
- `illuminance`：无默认过期，需显式 `release`
- `energy`：一个调度周期
- `release` / 安全类：永不过期

过期后自动回落到上一级有效策略，而非停留在最后状态。

### 9.4 多租户作用域 —— tenant 字段 + 树形作用域
- 每个 intent 与 capability 均带 `tenant` 字段
- 作用域为树形：`campus > building > floor > room > zone`
- 意图的 `target` 必须落在调用者 `tenant` 的授权子树内，越界直接拒绝
- 协议只定义作用域声明格式与越界检查规则；实际鉴权交给控制器/网关（与 Matter ACL 思路一致）

### 9.5 认证机制 —— 渐进式自认证
- v0.1 起提供免费的 conformance test suite
- 三级认证：LIP-Core（设备/能力）、LIP-Adapter（桥接实现）、LIP-Agent（AI 客户端）
- 通过测试的实现可在仓库注册，公开声明合规等级
- 生态成熟后再讨论成立联盟或基金会

### 9.6 光生物安全与频闪自动合规判定 —— 双向硬约束
把 §2"安全即协议"从"仅记录参数"升级为**执行前自动判定**，违规意图在 adapter 执行前被拦截（产生 `conflict` + `compliance` 轨迹，绝不静默执行）。

**采用的国际标准（阈值为常量，可随标准修订单点更新）：**
- **IEC 62471 / EN 62471**（蓝光危害）：按蓝光加权辐亮度 `L_B` 分级，RG0 <100、RG1 100–10⁴、RG2 10⁴–4×10⁶、RG3 ≥4×10⁶ W·m⁻²·sr⁻¹；最大暴露时间 `t_max = 10⁶/L_B`（0.25 s 对应人眼瞬目闪避反应）。
- **IEEE 1789-2015**（频闪）：百分比波动深度 vs 频率曲线。RP1 低风险：f<90 Hz 时 PF<0.025·f，90–1250 Hz 时 PF<0.08·f，>1250 Hz 不限制；RP2 无影响级：0.010·f / 0.0333·f（≤3000 Hz）。默认用 RP1。
- **IEC TR 61547-1**：`PstLM` ≤ 1.0（短时闪烁严重度）。
- **IEC TR 61547-2**：`SVM` ≤ 1.0（频闪效应可见度）。

**双向校验：**
1. **设备侧**——`constraints.photometry` 携带实测数据（L_B 或暴露时间、频闪百分比/频率、PstLM、SVM）。校验实测风险组不得比声明的 `photobiological_risk_group` 更危险（防止虚标 `PHOTOBIO_UNDERSTATED`），且实测值不得超过标准限值与设备声明上限。
2. **意图侧**——意图可在 `constraints` 要求 `max_risk_group` / `max_pst_lm` / `max_svm` / `require_low_flicker_risk`；目标设备不满足即拒绝。

**关键规则：**
- **安全不可绕过**：即便 tier=0 安全意图，若设备不合规同样被拦截——合规是物理底线，不是优先级问题。
- **Fail-closed**：意图明确要求某指标但设备无对应测量数据时，判为违规（无法自证合规即拒绝）。
- **无数据即兼容**：设备与意图均无光学数据/要求时判定通过，向后兼容既有文档。
- **告警分级**：声明 RG2/RG3 但无实测仅产生 warning（舞台/工业灯具合法），不阻断；意图设上限时则升级为阻断。

判定结果写入 `ExecutionPlan.trace.devices[].compliance`（含每条 `checks` 与 `errors`/`warnings`），供 `lip.explain` 与 REST 审计使用。

---

*文档由 WorkBuddy 生成，作为 LIP 项目核心设计基准。后续变更请在此文件上迭代。*
