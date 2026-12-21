# LIP v0.1 测试报告

- **项目**：LIP — Lighting Intent Protocol
- **版本**：v0.1 Draft
- **测试日期**：2026-12-21
- **仓库**：https://github.com/kudled001-source/lighting-intent-protocol
- **对应提交**：`6440493`（自然语言端到端 Demo）

---

## 1. 概要

| 指标 | 结果 |
|---|---|
| 测试用例总数 | **44** |
| 通过 | **44** |
| 失败 | 0 |
| 错误 | 0 |
| 跳过 | 0 |
| 通过率 | **100%** |
| 总执行耗时 | ≈ 2.1 s（三套件独立运行合计） |

四个测试分组全部通过，覆盖 LIP 协议核心引擎、硬件适配器骨架、REST 服务、MCP Server 以及自然语言端到端 Demo。

| 测试套件 | 路径 | 用例数 | 通过 | 耗时 |
|---|---|---:|---:|---:|
| SDK 核心库（含适配器） | `sdk/python/tests` | 28 | 28 | ≈ 506 ms |
| REST / MCP 服务 | `server/tests` | 7 | 7 | ≈ 1.15 s |
| 自然语言 Demo | `examples/nl-demo/tests` | 9 | 9 | ≈ 500 ms |
| **合计** | | **44** | **44** | **≈ 2.1 s** |

> 说明：各套件首个用例耗时偏高（SDK 首个 ≈115 ms、REST/MCP 首个 ≈786 ms）为模块冷启动开销（jsonschema / FastAPI TestClient 首次初始化），非用例本身逻辑耗时。

---

## 2. 测试环境

| 项 | 版本 / 值 |
|---|---|
| 操作系统 | Windows (win32) |
| Python | 3.13.x |
| jsonschema | 4.26.0 |
| fastapi | 0.168.3 |
| uvicorn | 0.58.0 |
| mcp | 2.x（MCPServer；兼容 v1 FastMCP） |
| pydantic | 2.14.4 |
| 测试框架 | Python 标准库 `unittest` |

无外部网络依赖：测试全部在本地内存引擎与 `TestClient` 中完成，不需要真实灯具、数据库或 LLM API。

---

## 3. 测试用例明细

### 3.1 SDK 核心库（14 个，`sdk/python/tests/test_engine.py`）

验证协议引擎的校验、分层冲突消解、TTL、租户隔离、硬约束与可解释性。

| # | 用例 | 验证点 | 结果 | 耗时 |
|---:|---|---|:---:|---:|
| 1 | `TestValidation.test_valid_examples_pass` | 合法示例 capability/intent 通过校验并成功执行 | PASS | 11.6 ms |
| 2 | `TestValidation.test_invalid_version_rejected` | 非法 LIP 版本被拒绝 | PASS | 4.0 ms |
| 3 | `TestValidation.test_unknown_intent_rejected` | 未知意图类型被拒绝 | PASS | 10.6 ms |
| 4 | `TestValidation.test_unknown_semantic_rejected` | 未知语义标签（非核心词表/非 `vendor:`）被拒绝 | PASS | 7.0 ms |
| 5 | `TestConflictResolution.test_safety_tier_cannot_be_overridden_by_agent` | T0 安全意图不可被 T3 AI 意图覆盖（规范 §9.2） | PASS | 14.3 ms |
| 6 | `TestConflictResolution.test_higher_tier_lower_number_wins_even_if_newer` | 低 tier 数值优先，即使时间更晚也不覆盖高层级 | PASS | 114.9 ms |
| 7 | `TestConflictResolution.test_same_tier_newer_wins` | 同 tier 内新者胜（规范 §5 规则 3） | PASS | 14.0 ms |
| 8 | `TestConstraintsAndExplain.test_energy_budget_is_soft_constraint` | `energy_budget_w` 为意图级软约束，记录单灯硬上限 | PASS | 11.2 ms |
| 9 | `TestConstraintsAndExplain.test_explain_available` | 每次执行生成可解释的用户理由 | PASS | 9.9 ms |
| 10 | `TestConstraintsAndExplain.test_release_falls_back` | 释放意图后回落到下一有效策略（规范 §9.3） | PASS | 15.6 ms |
| 11 | `TestTTLAndWindow.test_expired_intent_rejected` | 已过期意图被拒绝（规范 §9.3） | PASS | 11.3 ms |
| 12 | `TestTTLAndWindow.test_window_outside_hours_does_not_win` | 时间窗外的意图不生效（规范 §5 规则 4） | PASS | 10.5 ms |
| 13 | `TestTenantScope.test_cross_tenant_target_rejected` | 跨租户目标直接拒绝（规范 §9.4） | PASS | 10.3 ms |
| 14 | `TestTenantScope.test_wrong_zone_target_rejected` | 区域不匹配的目标被拒绝 | PASS | 10.1 ms |

### 3.1b 真实硬件适配器骨架（14 个，`sdk/python/tests/test_adapters.py`）

验证 DALI/D4i、Matter、DMX 命令映射、地址解析、Transport 注入与协议路由。

| # | 用例 | 验证点 | 结果 |
|---:|---|---|:---:|
| 15 | `TestDALIAdapter.test_address_parse` | DALI 短地址解析（`A:12` / `7`） | PASS |
| 16 | `TestDALIAdapter.test_map_produces_dali_commands` | 生成 DAPC + DT8 Tc 命令 | PASS |
| 17 | `TestDALIAdapter.test_dali_level_within_range` | DALI 亮度值在 1..254 内 | PASS |
| 18 | `TestDALIAdapter.test_mired_conversion` | 色温转 mired（4000K → 250） | PASS |
| 19 | `TestDALIAdapter.test_apply_uses_transport` | DALI 命令经 Transport 下发/记录 | PASS |
| 20 | `TestMatterAdapter.test_map_produces_cluster_commands` | 生成 LevelControl + ColorControl 集群命令 | PASS |
| 21 | `TestMatterAdapter.test_endpoint_parse` | Matter 节点/端点解析 | PASS |
| 22 | `TestMatterAdapter.test_callback_transport_receives_command` | CallbackTransport 收到命令 | PASS |
| 23 | `TestDMXAdapter.test_channel_parse` | DMX universe/channel 解析 | PASS |
| 24 | `TestDMXAdapter.test_map_produces_dmx_frame` | 生成 DMX 通道帧（值 0..255） | PASS |
| 25 | `TestRegistryAndRouter.test_registry_default_protocols` | 注册表默认含 4 种协议 | PASS |
| 26 | `TestRegistryAndRouter.test_router_selects_by_protocol` | 路由器按协议分发到不同适配器 | PASS |
| 27 | `TestRegistryAndRouter.test_unknown_protocol_falls_back` | 未知协议回退到模拟适配器 | PASS |
| 28 | `TestRegistryAndRouter.test_release_works` | release 生成 RECALL_MAX_LEVEL | PASS |

### 3.2 REST / MCP 服务（7 个，`server/tests/test_servers.py`）

验证参考服务的真实 HTTP 端点与 MCP 工具注册、调用链路。

| # | 用例 | 验证点 | 结果 | 耗时 |
|---:|---|---|:---:|---:|
| 29 | `TestRESTServer.test_health` | `GET /health` 返回 ok | PASS | 3.5 ms |
| 30 | `TestRESTServer.test_list_capabilities` | `GET /lip/v1/capabilities` 返回设备列表 | PASS | 3.0 ms |
| 31 | `TestRESTServer.test_apply_intent` | `POST /lip/v1/intents` 执行意图返回 applied | PASS | 142.9 ms |
| 32 | `TestRESTServer.test_explanation` | `GET /lip/v1/explanations/{id}` 返回决策轨迹 | PASS | 8.9 ms |
| 33 | `TestMCPServer.test_tool_names` | 5 个 MCP 工具以点号名注册（`lip.discover` 等，规范 §6） | PASS | 0.5 ms |
| 34 | `TestMCPServer.test_discover` | `lip.discover` 返回设备语义能力 | PASS | 0.9 ms |
| 35 | `TestMCPServer.test_apply_and_explain` | `lip.apply_intent` → `lip.explain` 完整链路 | PASS | 786.2 ms |

### 3.3 自然语言 Demo（9 个，`examples/nl-demo/tests/test_demo.py`）

验证自然语言解析与「NL → intent → MCP → 模拟灯具」端到端链路。

| # | 用例 | 验证点 | 结果 | 耗时 |
|---:|---|---|:---:|---:|
| 36 | `TestParser.test_room_and_mood` | 「会议室 + 专注」解析为 room/atmosphere/focus | PASS | 0.0 ms |
| 37 | `TestParser.test_illuminance_with_lux` | 「500 勒克斯」解析为 illuminance + target_lx | PASS | 0.1 ms |
| 38 | `TestParser.test_energy` | 「省电」解析为 energy + 房间 | PASS | 0.0 ms |
| 39 | `TestParser.test_safety_tier` | 「紧急疏散」解析为 tier 0 / system | PASS | 0.0 ms |
| 40 | `TestParser.test_release` | 「关闭所有灯」解析为 release + building 作用域 | PASS | 0.0 ms |
| 41 | `TestEndToEnd.test_nl_to_applied_plan` | 自然语言 → 成功执行到会议室设备 | PASS | 39.1 ms |
| 42 | `TestEndToEnd.test_capability_first` | 能力先于控制：白板区仅接收其声明支持的意图 | PASS | 40.4 ms |
| 43 | `TestEndToEnd.test_full_building_release` | 全楼 release 覆盖全部 6 台设备 | PASS | 39.3 ms |
| 44 | `TestEndToEnd.test_decision_trace` | 端到端执行产生可解释决策轨迹 | PASS | 40.5 ms |

---

## 4. 协议规则覆盖矩阵

| 规范条款 | 关键规则 | 覆盖用例 |
|---|---|---|
| §2 设计原则 | 能力先于控制 | 4、42 |
| §2 设计原则 | 安全即协议（硬约束） | 8 |
| §4 能力层 | Schema 与语义校验 | 1、4 |
| §5 意图层 | 意图类型校验 | 3、37 |
| §5 冲突消解 | 时间窗 / TTL 生效 | 12 |
| §5 冲突消解 | 同层排序（新者胜） | 7 |
| §6 REST | 6 个端点 | 29–32 |
| §6 MCP | 5 个工具点号命名与调用 | 33–35 |
| §7 适配器 | DALI/Matter/DMX 命令映射与 Transport | 15–28 |
| §9.1 语义词表 | 核心词表 + vendor 扩展 | 4 |
| §9.2 优先级 | 分层模型，安全不可覆盖 | 5、6、39 |
| §9.3 TTL | 过期拒绝 / release 回落 | 10、11、43 |
| §9.4 多租户 | 作用域越界拒绝 | 13、14 |
| 可解释性 | 决策轨迹 | 9、32、35、44 |

---

## 5. 复现方法

```bash
# 安装核心依赖
pip install jsonschema fastapi uvicorn mcp

# 运行全部 44 个测试
python -m unittest discover -s sdk/python/tests -v
python -m unittest discover -s server/tests -v
python -m unittest discover -s examples/nl-demo/tests -v
```

---

## 6. 结论与已知限制

**结论**：v0.1 的语义层协议参考实现质量稳定。44 个用例覆盖校验、分层优先级、TTL、租户隔离、硬约束、可解释性、REST/MCP 接口、DALI/Matter/DMX 适配器命令映射与自然语言端到端链路，全部通过，无失败、无错误、无跳过。

**已知限制 / 未覆盖**：
- 硬约束的**光生物安全 / 频闪**仅做参数记录与范围钳制，尚未做自动化合规判定（规划于 v0.3）。
- 适配器为**骨架**：命令映射与帧结构已实现并测试，但真实硬件帧传输由注入的 `Transport` 负责；尚未接入真实 DALI 网关 / Matter 控制器 / DMX 发射器。
- LLM 解析器需外部 API Key，测试中未覆盖在线调用路径（默认回退到规则解析器）。
- 并发意图提交、持久化与多进程状态同步未纳入本轮测试。

---

*本报告由测试结果自动生成整理，数据来源为 2026-12-21 本地全量测试运行。*
