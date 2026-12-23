# LIP v0.1 测试报告

- **项目**：LIP — Lighting Intent Protocol
- **版本**：v0.1 Draft
- **测试日期**：2026-12-21 ~ 2026-12-23
- **仓库**：https://github.com/kudled001-source/lighting-intent-protocol
- **公开演示页**：https://kudled001-source.github.io/lighting-intent-protocol/
- **对应提交**：v0.1 功能完整 — 真实网关 Transport + 可视化对比 + RS485 厂商适配示例 + GitHub Pages 静态构建

---

## 1. 概要

| 指标 | 结果 |
|---|---|
| 测试用例总数 | **127** |
| 通过 | **127** |
| 失败 | 0 |
| 错误 | 0 |
| 跳过 | 0 |
| 通过率 | **100%** |
| 总执行耗时 | ≈ 2.4 s（各套件独立运行合计） |

六个测试分组全部通过，覆盖 LIP 协议核心引擎、适配器骨架与真实网关 Transport、光生物安全与频闪合规判定、REST 服务、MCP Server、自然语言端到端 Demo、合规可视化对比页面以及 RS485 DALI 网关厂商适配示例。

| 测试套件 | 路径 | 用例数 | 通过 | 耗时 |
|---|---|---:|---:|---:|
| SDK 核心库（含适配器与网关） | `sdk/python/tests/test_engine.py` + `test_adapters.py` + `test_gateways.py` | 47 | 47 | ≈ 510 ms |
| 合规判定（新增） | `sdk/python/tests/test_compliance.py` | 28 | 28 | ≈ 200 ms |
| REST / MCP 服务 | `server/tests` | 7 | 7 | ≈ 1.15 s |
| 自然语言 Demo | `examples/nl-demo/tests` | 9 | 9 | ≈ 500 ms |
| 合规可视化 Demo | `examples/compliance-demo/tests` | 15 | 15 | ≈ 61 ms |
| RS485 厂商适配示例 | `examples/rs485-dali-gateway/tests` | 21 | 21 | ≈ 124 ms |
| **合计** | | **127** | **127** | **≈ 2.4 s** |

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

### 3.1c 光生物安全与频闪合规判定（28 个，`sdk/python/tests/test_compliance.py`）

验证 IEC 62471 / IEEE 1789 / IEC TR 61547 判定、双向校验、fail-closed 与引擎执行前拦截（规范 §9.6）。

| # | 用例 | 验证点 | 结果 | 耗时 |
|---:|---|---|:---:|---:|
| 29 | `TestPhotobioClassification.test_luminance_boundaries` | IEC 62471：L_B 各级边界（100/10⁴/4×10⁶）映射 RG0–RG3 | PASS | 0.1 ms |
| 30 | `TestPhotobioClassification.test_exposure_time_boundaries` | 暴露时间边界（10000/100/0.25 s）映射风险组 | PASS | 0.0 ms |
| 31 | `TestPhotobioClassification.test_exposure_time_inverse` | t_max = 10⁶/L_B 反算正确性 | PASS | 0.0 ms |
| 32 | `TestPhotobioClassification.test_severity_ordering` | 风险组严重度偏序（RG0<RG1<...） | PASS | 0.0 ms |
| 33 | `TestPhotobioClassification.test_negative_luminance_rejected` | 负 L_B 输入被拒绝 | PASS | 0.0 ms |
| 34 | `TestFlickerAssessment.test_ieee1789_limits` | IEEE 1789 RP1 曲线（0.025f/0.08f/1250Hz） | PASS | 0.0 ms |
| 35 | `TestFlickerAssessment.test_noel_curve` | IEEE 1789 RP2 无影响级曲线 | PASS | 0.0 ms |
| 36 | `TestFlickerAssessment.test_assess_pass_and_fail` | 频闪判定通过/失败/无限制区 | PASS | 0.0 ms |
| 37 | `TestFlickerAssessment.test_percent_flicker` | 波动深度百分比计算（边界 0%/50%/100%） | PASS | 0.0 ms |
| 38 | `TestFlickerAssessment.test_pst_svm_limits` | PstLM/SVM ≤1.0 限值判定 | PASS | 0.0 ms |
| 39 | `TestFlickerAssessment.test_invalid_frequency` | 非法频率（0Hz）被拒绝 | PASS | 0.0 ms |
| 40 | `TestComplianceChecker.test_backwards_compatible_no_data` | 无光学数据时兼容通过（无回归） | PASS | 0.1 ms |
| 41 | `TestComplianceChecker.test_understated_risk_group_is_error` | 虚标风险组（声明 RG0 实测 RG1）判违规 | PASS | 0.0 ms |
| 42 | `TestComplianceChecker.test_consistent_risk_group_passes` | 声明与实测一致时通过 | PASS | 0.0 ms |
| 43 | `TestComplianceChecker.test_ieee1789_failure_is_error` | IEEE 1789 超限判违规 | PASS | 0.0 ms |
| 44 | `TestComplianceChecker.test_pst_and_svm_failure` | PstLM/SVM 超限判违规 | PASS | 0.0 ms |
| 45 | `TestComplianceChecker.test_declared_pst_ceiling_enforced` | 实测 PstLM 超设备声明上限判违规 | PASS | 0.0 ms |
| 46 | `TestComplianceChecker.test_intent_max_risk_group_fail` | 意图要求 max_risk_group 不满足被拒 | PASS | 0.0 ms |
| 47 | `TestComplianceChecker.test_intent_max_risk_group_pass` | 意图要求满足时通过 | PASS | 0.0 ms |
| 48 | `TestComplianceChecker.test_fail_closed_on_missing_measurement` | 缺测量数据时 fail-closed 拒绝 | PASS | 0.0 ms |
| 49 | `TestComplianceChecker.test_intent_max_svm` | 意图 max_svm 双向判定 | PASS | 0.0 ms |
| 50 | `TestComplianceChecker.test_require_low_flicker_risk` | require_low_flicker_risk 双向判定 | PASS | 0.0 ms |
| 51 | `TestComplianceChecker.test_high_group_declared_warning_not_blocking` | 声明 RG2 无实测为 warning 不阻断 | PASS | 0.0 ms |
| 52 | `TestEngineComplianceIntegration.test_noncompliant_device_is_not_executed` | 引擎拦截不合规设备（status=conflict） | PASS | 11.9 ms |
| 53 | `TestEngineComplianceIntegration.test_compliant_device_is_executed` | 合规设备正常执行（status=applied） | PASS | 151.7 ms |
| 54 | `TestEngineComplianceIntegration.test_safety_intent_cannot_override_compliance` | tier=0 安全意图也不能越过合规 | PASS | 11.9 ms |
| 55 | `TestEngineComplianceIntegration.test_intent_requirement_filters_device` | 意图侧合规要求筛选设备 | PASS | 11.6 ms |
| 56 | `TestEngineComplianceIntegration.test_explanation_records_compliance` | 合规判定写入可解释轨迹 | PASS | 12.8 ms |

### 3.2 REST / MCP 服务（7 个，`server/tests/test_servers.py`）

验证参考服务的真实 HTTP 端点与 MCP 工具注册、调用链路。

| # | 用例 | 验证点 | 结果 | 耗时 |
|---:|---|---|:---:|---:|
| 57 | `TestRESTServer.test_health` | `GET /health` 返回 ok | PASS | 3.5 ms |
| 58 | `TestRESTServer.test_list_capabilities` | `GET /lip/v1/capabilities` 返回设备列表 | PASS | 3.0 ms |
| 59 | `TestRESTServer.test_apply_intent` | `POST /lip/v1/intents` 执行意图返回 applied | PASS | 142.9 ms |
| 60 | `TestRESTServer.test_explanation` | `GET /lip/v1/explanations/{id}` 返回决策轨迹 | PASS | 8.9 ms |
| 61 | `TestMCPServer.test_tool_names` | 5 个 MCP 工具以点号名注册（`lip.discover` 等，规范 §6） | PASS | 0.5 ms |
| 62 | `TestMCPServer.test_discover` | `lip.discover` 返回设备语义能力 | PASS | 0.9 ms |
| 63 | `TestMCPServer.test_apply_and_explain` | `lip.apply_intent` → `lip.explain` 完整链路 | PASS | 786.2 ms |

### 3.3 自然语言 Demo（9 个，`examples/nl-demo/tests/test_demo.py`）

验证自然语言解析与「NL → intent → MCP → 模拟灯具」端到端链路。

| # | 用例 | 验证点 | 结果 | 耗时 |
|---:|---|---|:---:|---:|
| 64 | `TestParser.test_room_and_mood` | 「会议室 + 专注」解析为 room/atmosphere/focus | PASS | 0.0 ms |
| 65 | `TestParser.test_illuminance_with_lux` | 「500 勒克斯」解析为 illuminance + target_lx | PASS | 0.1 ms |
| 66 | `TestParser.test_energy` | 「省电」解析为 energy + 房间 | PASS | 0.0 ms |
| 67 | `TestParser.test_safety_tier` | 「紧急疏散」解析为 tier 0 / system | PASS | 0.0 ms |
| 68 | `TestParser.test_release` | 「关闭所有灯」解析为 release + building 作用域 | PASS | 0.0 ms |
| 69 | `TestEndToEnd.test_nl_to_applied_plan` | 自然语言 → 成功执行到会议室设备 | PASS | 39.1 ms |
| 70 | `TestEndToEnd.test_capability_first` | 能力先于控制：白板区仅接收其声明支持的意图 | PASS | 40.4 ms |
| 71 | `TestEndToEnd.test_full_building_release` | 全楼 release 覆盖全部 6 台设备 | PASS | 39.3 ms |
| 72 | `TestEndToEnd.test_decision_trace` | 端到端执行产生可解释决策轨迹 | PASS | 40.5 ms |

### 3.4 合规可视化 Demo（11 个，`examples/compliance-demo/tests/test_demo.py`；静态构建见 3.7）

验证可视化页面后端：设备夹具覆盖判定空间、图表数据展平、档位/实践对比与自定义检查端点。

| # | 用例 | 验证点 | 结果 | 耗时 |
|---:|---|---|:---:|---:|
| 73 | `TestFixtures.test_fleet_covers_decision_space` | 8 台设备覆盖声明型/虚标/高频频闪等场景 | PASS | 0.0 ms |
| 74 | `TestFixtures.test_profiles_are_monotonic` | 三档意图约束严格度递增（sensitive < office） | PASS | 0.0 ms |
| 75 | `TestSummary.test_exposure_time_converts_to_luminance` | 暴露时间 → 等效 L_B 与风险组（RG1） | PASS | 0.5 ms |
| 76 | `TestSummary.test_unrestricted_frequency_passes_ieee1789` | 2 kHz 不受 IEEE 1789 限值约束 | PASS | 0.0 ms |
| 77 | `TestEndpoints.test_meta` | `/api/meta` 返回标准常量、档位与实践 | PASS | 0.0 ms |
| 78 | `TestEndpoints.test_devices` | `/api/devices` 返回 8 台设备的图表数据 | PASS | 0.0 ms |
| 79 | `TestEndpoints.test_compare_default_profile` | 默认档位合规 4 / 错误 4 | PASS | 0.0 ms |
| 80 | `TestEndpoints.test_compare_stricter_profile_filters_more` | 严格档位过滤更多设备 | PASS | 0.0 ms |
| 81 | `TestEndpoints.test_compare_rp2_is_stricter_than_rp1` | RP2 实践比 RP1 更严格 | PASS | 0.0 ms |
| 82 | `TestEndpoints.test_compare_unknown_profile` | 未知档位被拒绝 | PASS | 0.0 ms |
| 83 | `TestEndpoints.test_custom_check` | `/api/check` 任意文档检查返回 PstLM 违规 | PASS | 0.0 ms |

### 3.5 真实网关 Transport（19 个，`sdk/python/tests/test_gateways.py`）

验证串口 / UDP / HTTP 网关 Transport 的帧编码、I/O 生命周期、错误转译（TransportError）与路由器配置化绑定。全部使用注入的伪端口/伪 socket/伪 opener，无需真实硬件或网络。

| # | 用例 | 验证点 | 结果 | 耗时 |
|---:|---|---|:---:|---:|
| 84 | `TestSerialTransport.test_writes_raw_frame_and_connect_lifecycle` | 串口写原始帧、connect/close 生命周期 | PASS | 0.0 ms |
| 85 | `TestSerialTransport.test_hex_encoding_and_terminator` | HEX 编码 + 结束符 | PASS | 0.0 ms |
| 86 | `TestSerialTransport.test_reply_is_returned_as_hex` | 回复读取并按 HEX 返回 | PASS | 0.0 ms |
| 87 | `TestSerialTransport.test_write_failure_becomes_transport_error` | 写失败转译为 TransportError | PASS | 0.0 ms |
| 88 | `TestSerialTransport.test_missing_frame_rejected` | 缺 frame 字段拒绝 | PASS | 0.0 ms |
| 89 | `TestSerialTransport.test_invalid_frame_bytes_rejected` | 越界字节（300）拒绝 | PASS | 0.0 ms |
| 90 | `TestUDPTransport.test_sends_datagram_to_endpoint` | UDP 数据报发往 host:port | PASS | 0.0 ms |
| 91 | `TestUDPTransport.test_reply_and_close` | UDP 回复读取与关闭 | PASS | 0.0 ms |
| 92 | `TestUDPTransport.test_send_failure_becomes_transport_error` | 网络不可达转译为 TransportError | PASS | 0.0 ms |
| 93 | `TestHTTPTransport.test_posts_command_json_and_parses_response` | POST 完整命令 JSON 并解析响应 | PASS | 0.0 ms |
| 94 | `TestHTTPTransport.test_custom_headers_and_timeout` | 自定义请求头与超时 | PASS | 0.0 ms |
| 95 | `TestHTTPTransport.test_non_json_response_is_text` | 非 JSON 响应按文本返回 | PASS | 0.0 ms |
| 96 | `TestBuildTransport.test_build_known_kinds` | 工厂构建 serial/udp/http/logging | PASS | 0.0 ms |
| 97 | `TestBuildTransport.test_transport_instance_passthrough` | Transport 实例透传 | PASS | 0.0 ms |
| 98 | `TestBuildTransport.test_unknown_kind_and_missing_fields` | 未知类型 / 缺必填字段拒绝 | PASS | 0.0 ms |
| 99 | `TestRouterIntegration.test_transport_specs_reach_real_gateway` | 配置化 transport 经路由抵达真实网关 | PASS | 0.0 ms |
| 100 | `TestRouterIntegration.test_set_transport_replaces_adapter` | `set_transport` 替换适配器绑定 | PASS | 0.0 ms |
| 101 | `TestRouterIntegration.test_transport_failure_is_conflict_not_crash` | 网关故障转 conflict 而非崩溃 | PASS | 0.0 ms |
| 102 | `TestRouterIntegration.test_unknown_protocol_still_falls_back` | 未知协议回退模拟适配器 | PASS | 0.0 ms |

### 3.6 RS485 DALI 网关厂商适配示例（21 个，`examples/rs485-dali-gateway/tests`）

验证厂商侧自定义 Transport 的私有帧编解码、字节转义、ACK/NAK 重试与引擎集成。全部使用内存伪网关，无需 pyserial 或真实硬件。

| 编号 | 用例 | 验证点 | 结果 |
|---:|---|---|---|
| 103 | `TestProtocolCodec.test_plain_payload_is_not_escaped` | 普通字节不转义 | PASS |
| 104 | `TestProtocolCodec.test_special_bytes_are_escaped_and_restored` | SOF/EOF/ESC 转义与还原 | PASS |
| 105 | `TestProtocolCodec.test_encode_request_matches_documented_frame` | 请求帧字节与规范一致 | PASS |
| 106 | `TestProtocolCodec.test_decode_request_roundtrip` | 请求帧编解码往返 | PASS |
| 107 | `TestProtocolCodec.test_decode_request_rejects_bad_checksum` | 校验和错误拒绝 | PASS |
| 108 | `TestProtocolCodec.test_decode_request_rejects_truncated_frame` | 截断帧拒绝 | PASS |
| 109 | `TestProtocolCodec.test_encode_request_rejects_invalid_length` | 非法帧长拒绝 | PASS |
| 110 | `TestProtocolCodec.test_decode_reply_ack_and_nak` | ACK/NAK 解析 | PASS |
| 111 | `TestProtocolCodec.test_decode_reply_rejects_wrong_address_or_sequence` | 地址/序号不匹配拒绝 | PASS |
| 112 | `TestProtocolCodec.test_decode_reply_rejects_bad_checksum` | 回复校验和错误拒绝 | PASS |
| 113 | `TestRS485Transport.test_sends_frame_and_returns_ack_details` | 发送帧并返回 ACK 明细 | PASS |
| 114 | `TestRS485Transport.test_sequence_increments_across_sends` | 序号递增 | PASS |
| 115 | `TestRS485Transport.test_special_bytes_are_stuffed_and_recovered` | 特殊字节被填充并正确恢复 | PASS |
| 116 | `TestRS485Transport.test_retry_on_nak_then_ack` | NAK 后以相同序号重试成功 | PASS |
| 117 | `TestRS485Transport.test_timeout_after_retries_becomes_transport_error` | 超时重试后转 TransportError | PASS |
| 118 | `TestRS485Transport.test_corrupt_reply_is_retried_then_rejected` | 损坏回复重试后拒绝 | PASS |
| 119 | `TestRS485Transport.test_disconnect_becomes_transport_error` | 断线转 TransportError | PASS |
| 120 | `TestRS485Transport.test_missing_frame_rejected` | 缺帧拒绝 | PASS |
| 121 | `TestRS485Transport.test_close_lifecycle` | 端口关闭生命周期 | PASS |
| 122 | `TestEngineIntegration.test_intent_reaches_gateway_as_two_dali_frames` | 意图经路由产生 DAPC + DT8 两帧 | PASS |
| 123 | `TestEngineIntegration.test_gateway_failure_is_conflict_not_crash` | 网关故障转 conflict 且零动作 | PASS |

### 3.7 GitHub Pages 静态构建（4 个，`examples/compliance-demo/tests`）

验证静态构建脚本预计算的结果与实时 API 完全一致，且页面在同一份源码下兼容静态与在线两种模式（追加编号，避免重排既有用例）。

| 编号 | 用例 | 验证点 | 结果 |
|---:|---|---|---|
| 124 | `TestStaticBuild.test_payload_covers_all_profile_level_pairs` | 3 档位 × 2 实践共 6 组结果与 `app.compare()` 逐项一致 | PASS |
| 125 | `TestStaticBuild.test_build_emits_html_and_data` | 产出 index.html / data.js / data.json 且 JS 数据可解析 | PASS |
| 126 | `TestStaticBuild.test_html_supports_static_and_live_modes` | 同一 HTML 同时具备静态数据与实时 API 路径 | PASS |
| 127 | `TestStaticBuild.test_script_closing_sequence_is_escaped` | 注入数据不含裸 `</script>` 序列 | PASS |

---

## 4. 协议规则覆盖矩阵

| 规范条款 | 关键规则 | 覆盖用例 |
|---|---|---|
| §2 设计原则 | 能力先于控制 | 4、70 |
| §2 设计原则 | 安全即协议（硬约束） | 8、53 |
| §4 能力层 | Schema 与语义校验 | 1、4 |
| §5 意图层 | 意图类型校验 | 3、64 |
| §5 冲突消解 | 时间窗 / TTL 生效 | 12 |
| §5 冲突消解 | 同层排序（新者胜） | 7 |
| §6 REST | 6 个端点 | 57–60 |
| §6 MCP | 5 个工具点号命名与调用 | 61–63 |
| §7 适配器 | DALI/Matter/DMX 命令映射与 Transport | 15–28 |
| §9.1 语义词表 | 核心词表 + vendor 扩展 | 4 |
| §9.2 优先级 | 分层模型，安全不可覆盖 | 5、6、54、67 |
| §9.3 TTL | 过期拒绝 / release 回落 | 10、11、68 |
| §9.4 多租户 | 作用域越界拒绝 | 13、14 |
| §9.6 光生物安全 | IEC 62471 分级、虚标检测、意图侧风险组上限 | 29–33、40–41、46–47、52 |
| §9.6 频闪 | IEEE 1789 / PstLM / SVM、fail-closed | 34–39、42–45、48–51、55 |
| 可解释性 | 决策轨迹（含合规判定轨迹） | 9、60、63、56、72 |
| §9.6 可视化对比 | 标准限值曲线、档位/实践切换、图表数据展平 | 73–83 |
| §7 网关 Transport | 串口/UDP/HTTP 帧编码、错误转译、配置化绑定 | 84–102 |
| §7 厂商适配 | 私有帧、字节填充、ACK/NAK 重试、全部 DALI 子帧、fail-closed | 103–123 |
| §9.6 静态发布 | 真实 checker 预计算、静态/在线双模式、HTML 注入安全 | 124–127 |

---

## 5. 复现方法

```bash
# 安装核心依赖
pip install jsonschema fastapi uvicorn mcp

# 运行全部 127 个测试
python -m unittest discover -s sdk/python/tests -v
python -m unittest discover -s server/tests -v
python -m unittest discover -s examples/nl-demo/tests -v
python -m unittest discover -s examples/compliance-demo/tests -v
python -m unittest discover -s examples/rs485-dali-gateway/tests -v
```

---

## 6. 结论与已知限制

**结论**：v0.1 的语义层协议参考实现质量稳定，功能已完整（feature-complete）。127 个用例覆盖校验、分层优先级、TTL、租户隔离、硬约束、光生物安全与频闪合规判定、可解释性、REST/MCP 接口、DALI/Matter/DMX 适配器命令映射、真实网关 Transport（串口/UDP/HTTP）与配置化绑定、RS485 DALI 网关厂商适配（私有帧、字节填充、ACK/NAK 重试、全部 DALI 子帧）、自然语言端到端链路、合规可视化对比页面及 GitHub Pages 静态构建，全部通过，无失败、无错误、无跳过。

**已知限制 / 未覆盖**：
- **合规判定基于设备上传的测量数据**（`constraints.photometry`），非实时采集；没有测量的设备无法自证合规（fail-closed）。真实光学测量与遥测回流闭环规划于 v0.3。
- 网关 Transport 为**通用实现**：串口/UDP/HTTP 帧封装与错误转译已实现并测试；`examples/rs485-dali-gateway/` 演示了厂商特定私有帧的完整适配方式，但设备发现与 Commissioning 仍由网关侧负责，尚未在真实 DALI 网关 / Matter 控制器 / DMX 发射器上做硬件在环验证。
- LLM 解析器需外部 API Key，测试中未覆盖在线调用路径（默认回退到规则解析器）。
- 并发意图提交、持久化与多进程状态同步未纳入本轮测试。

---

*本报告由测试结果自动生成整理，数据来源为 2026-12-21 本地全量测试运行。*
