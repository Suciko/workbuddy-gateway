# AntiGravity 管理员模型接入设计

## 背景

云端 New API `v1.0.0-rc.15` 已存在 `Antigravity-Proxy` 渠道，但当前配置没有形成完整可用链路：

- 渠道和能力属于 `admin` 分组，而超级管理员与普通管理员仍属于 `default` 分组；
- 管理员需要单独的 `admin` 令牌，现有普通 API Key 不能同时路由国内与 AntiGravity 模型；
- 渠道登记了内部上游模型名，模型广场数据和展示别名没有完全隔离；
- Claude 与 Gemini 已写入一版倍率，但部分价格不是当前官方 API 价格；
- 新增或提升管理员后没有自动授权机制。

本设计使用 New API 原生分组和 `auto` 路由解决这些问题，不修改 New API 源码或镜像。

## 目标

- 超级管理员（角色 `100`）和普通管理员（角色 `10`）登录后能在模型广场看到 8 个精选 AntiGravity 模型。
- 管理员使用一个普通 API Key 即可同时调用现有国内模型和 AntiGravity 模型。
- 普通用户与未登录访客看不到 AntiGravity 模型，也无法调用这些模型。
- 新增、提升或降级管理员时，权限自动随角色变化，无需重新运行配置脚本。
- 模型广场和实际扣费采用 2026-07-10 核对的 Anthropic、Google 官方 API 价格。
- 安装过程可重复执行、可验证、可回滚，不影响国内渠道、用户额度或历史日志。

## 非目标

- 不公开展示 AntiGravity 模型卡片。
- 不开放 AntiGravity 返回的全部 15 个原始模型。
- 不修改 AntiGravity 的账号调度、OAuth、限流或故障转移逻辑。
- 不调整现有国内模型的渠道、权限或价格。
- 不维护自定义 New API 镜像。

## 总体架构

请求仍按现有链路转发：

```text
管理员普通 API Key
        |
        v
New API auto 分组
        |
        +---- default ----> 国内渠道 ----> local_proxy :8000
        |
        +---- admin ------> AntiGravity ----> antigravity-proxy :8002
```

普通用户同样可以使用 `auto`，但其可用分组中不包含 `admin`，因此 `auto` 只会选择 `default` 国内渠道。

## 模型集合与上游映射

New API 渠道的 `models` 字段只登记以下 8 个对外名称。内部模型 ID 仅存在于 `model_mapping` 中，不生成能力记录或模型广场卡片。

| 对外模型名 | AntiGravity 上游模型 ID | 说明 |
|---|---|---|
| `claude-opus-4-6-thinking` | `claude-opus-4-6-thinking` | Claude Opus 4.6，开启思考 |
| `claude-sonnet-4-6` | `claude-sonnet-4-6` | Claude Sonnet 4.6 |
| `gemini-3.1-pro-high` | `gemini-3.1-pro-high` | Gemini 3.1 Pro，高推理档 |
| `gemini-3.1-pro-low` | `gemini-3.1-pro-low` | Gemini 3.1 Pro，低推理档 |
| `gemini-3.5-flash-high` | `gemini-3-flash-agent` | Gemini 3.5 Flash，高推理档 |
| `gemini-3.5-flash-medium` | `gemini-3.5-flash-low` | Gemini 3.5 Flash，中推理档 |
| `gemini-3.5-flash-low` | `gemini-3.5-flash-extra-low` | Gemini 3.5 Flash，低推理档 |
| `gemini-3-flash` | `gemini-3-flash` | Gemini 3 Flash Preview |

安装前必须调用 AntiGravity `/v1/models`，确认表中所有上游模型 ID 均存在。缺少任何目标时终止安装，不写数据库。

## 渠道与模型广场配置

### AntiGravity 渠道

- 名称：`Antigravity-Proxy`
- 类型：Anthropic 渠道（`type = 3`）
- 地址：`http://127.0.0.1:8002`
- 分组：`admin`
- 状态：启用
- 权重：`1`
- 优先级：`0`
- 自动禁用：关闭
- 模型：仅包含 8 个对外名称
- 模型映射：按上一节将展示别名映射到真实上游 ID

`abilities` 表中该渠道只保留 8 条 `admin` 能力，且 `enabled = 1`、`weight = 1`。现有的 `gemini-3-flash-agent`、`gemini-3.5-flash-extra-low` 等内部能力记录删除，避免内部名称进入模型广场。

### 模型元数据

`models` 表为 8 个对外名称各保留一条启用记录：

- Claude 模型关联 Anthropic 供应商和 Anthropic 图标；
- Gemini 模型关联 Google 供应商和 Google 图标；
- 描述明确标注系列与推理档位；
- 支持端点为 OpenAI Chat Completions 与 Anthropic Messages；
- 不登记内部映射目标为独立模型。

供应商按名称幂等更新，不依赖固定主键；已有 Anthropic、Google 记录时复用。

## 角色、分组与普通 API Key

### 可用分组

配置保持 `admin` 为非公开分组：

- 全局用户可用分组包含现有分组以及 `auto`；
- 全局列表不加入 `admin`；
- `GroupRatio` 合并加入 `admin: 1.0`；
- `AutoGroups` 合并加入 `default` 和 `admin`；
- 新令牌默认使用 `auto`。

New API 会按用户自身分组过滤 `AutoGroups`：

- 普通用户的可用集合不含 `admin`，`auto` 只能落到 `default`；
- 管理员自身分组为 `admin`，`auto` 可以落到 `default` 或 `admin`。

这使同一个 API Key 能按请求模型自动选择国内或 AntiGravity 渠道，同时保持普通用户隔离。

### 管理员角色同步

SQLite 中创建带固定命名空间的幂等触发器，角色 `10` 和 `100` 均视为管理员：

- 新增管理员时将用户分组设为 `admin`；
- 用户被提升为管理员时将分组设为 `admin`；
- 管理员记录被更新但分组不是 `admin` 时纠正为 `admin`；
- 任意非管理员用户被写成 `admin` 分组时恢复为 `default`，覆盖管理员降级和手工误配置两种情况；
- 提升管理员时，将其现有空分组、`default` 或 `admin` 令牌迁移为 `auto`；
- `vip` 和其他显式自定义令牌保持原样。

首次安装执行同样的一次性迁移，覆盖所有现有角色 `10`、`100` 用户及其普通令牌。现有 AntiGravity 专用令牌也转为 `auto`，不再要求单独维护。

降级用户的 `auto` 令牌可以保留；由于用户已不再拥有 `admin` 分组，后续请求只会匹配 `default`，从权限上立即失去 AntiGravity 访问能力。

## 官方价格设计

所有价格单位均为美元/百万 Token。价格来源：

- Anthropic 官方价格：<https://platform.claude.com/docs/en/about-claude/pricing>
- Google Gemini 官方价格：<https://ai.google.dev/gemini-api/docs/pricing>

### 标准价格

| 对外模型名 | 输入 | 输出 | 缓存读取 |
|---|---:|---:|---:|
| `claude-opus-4-6-thinking` | $5.00 | $25.00 | $0.50 |
| `claude-sonnet-4-6` | $3.00 | $15.00 | $0.30 |
| `gemini-3.1-pro-high` | $2.00 | $12.00 | $0.20 |
| `gemini-3.1-pro-low` | $2.00 | $12.00 | $0.20 |
| `gemini-3.5-flash-high` | $1.50 | $9.00 | $0.15 |
| `gemini-3.5-flash-medium` | $1.50 | $9.00 | $0.15 |
| `gemini-3.5-flash-low` | $1.50 | $9.00 | $0.15 |
| `gemini-3-flash` | $0.50 | $3.00 | $0.05 |

High、Medium、Low 是推理强度别名，不是独立官方计价 SKU，同系列使用相同单位价格。Gemini 输出价格包含思考 Token。

### Gemini 3.1 Pro 阶梯价

`gemini-3.1-pro-high` 与 `gemini-3.1-pro-low` 使用 New API `tiered_expr` 精确计费：

- 上下文长度不超过 200K：输入 $2、输出 $12、缓存读取 $0.20；
- 上下文长度超过 200K：输入 $4、输出 $18、缓存读取 $0.40。

计费条件使用 New API 的完整上下文长度变量 `len`，避免缓存 Token 被从普通输入中扣除后误判阶梯。模型描述同时写明两档价格。

### New API 倍率换算

New API 的输入展示价为 `2 * ModelRatio` 美元/百万 Token，因此基础配置为：

| 模型系列 | ModelRatio | CompletionRatio | CacheRatio |
|---|---:|---:|---:|
| Claude Opus 4.6 | 2.5 | 5 | 0.1 |
| Claude Sonnet 4.6 | 1.5 | 5 | 0.1 |
| Gemini 3.1 Pro | 1.0 | 6 | 0.1 |
| Gemini 3.5 Flash | 0.75 | 6 | 0.1 |
| Gemini 3 Flash | 0.25 | 6 | 0.1 |

Gemini 3.1 Pro 的基础倍率保留为标准档参考值和兼容配置，实际扣费由阶梯表达式结算。模型卡标记为“动态计费”，模型描述明确列出不超过 200K 与超过 200K 的两档官方价格。

AntiGravity 当前响应会报告普通输入、输出和缓存读取 Token，并将缓存创建 Token 固定为 `0`。因此本次配置准确结算缓存读取，不虚构缓存写入费用。Claude 4.6 的完整 1M 上下文使用同一标准单位价，不套用旧版长上下文加价。

所有价格选项都采用“读取现有 JSON、只更新目标 8 个键、写回”的合并方式，禁止覆盖国内模型配置。

## 配置工具

重构现有 `setup_antigravity_channel.py` 为单一、幂等的配置入口，至少支持：

- 指定数据库路径；
- 只读预检与变更摘要；
- 显式应用变更；
- 在单个数据库事务内执行；
- 输出记录数和配置摘要，但不输出令牌、渠道密钥或用户密钥；
- 连续执行时复用渠道、供应商和模型记录，不产生重复数据。

工具负责以下范围：

1. 检查数据库结构和 AntiGravity 模型接口；
2. 幂等更新渠道、模型映射、能力、供应商和模型元数据；
3. 合并更新价格与分组选项；
4. 创建或替换角色同步触发器；
5. 迁移现有管理员及其普通令牌；
6. 输出可供部署脚本验证的结构化结果。

## 部署流程

1. 在本地数据库副本上执行只读预检和完整测试。
2. 将配置工具同步至云端项目目录。
3. 确认 AntiGravity `/v1/models` 包含全部 8 个别名所需的上游 ID。
4. 使用 SQLite 在线备份生成带时间戳的 `one-api.db` 备份，并限制备份文件权限。
5. 再次执行只读预检，记录预计变更。
6. 运行显式应用模式，在一个事务中完成数据库变更。
7. 仅重启 New API 容器，使分组、价格和模型广场缓存重新加载。
8. 运行权限、模型广场、价格和调用验收。
9. 任一关键验收失败时，停止 New API、恢复备份、重新启动并验证原配置。

## 错误处理与安全

- AntiGravity 不在线、模型清单不完整或数据库结构不兼容时，在写入前终止。
- 任一 SQL 操作失败时回滚整个事务。
- 不记录完整 New API Key、用户令牌、AntiGravity OAuth 信息或渠道密钥。
- 不删除国内渠道、国内能力、国内模型元数据或国内价格键。
- 删除范围仅限 `Antigravity-Proxy` 渠道的非目标能力和本设计创建的触发器。
- 备份恢复必须校验目标绝对路径位于云端项目目录内。
- New API 健康检查失败时不继续调用测试，直接进入回滚。

## 测试与验收

### 本地配置测试

- 在临时数据库副本运行配置工具，不直接修改开发数据库。
- 断言渠道 `models` 恰好为 8 个对外名称，映射值正确。
- 断言该渠道的启用能力恰好为 8 条，均属于 `admin`。
- 断言国内渠道、能力和价格 JSON 中的非目标键完全不变。
- 断言角色 `10`、`100` 用户成为 `admin`，其普通令牌迁移为 `auto`，`vip` 令牌不变。
- 模拟新增、提升、降级和将非管理员误设为 `admin`，验证触发器、权限撤销与令牌迁移行为。
- 连续应用两次，断言渠道、能力、供应商、模型和触发器数量不增加。
- 对 Gemini 3.1 Pro 在 `200000` 与 `200001` 上下文边界运行阶梯计费测试。

### 云端只读验收

- 未登录 `/api/pricing` 仍只返回现有 9 个国内模型。
- 超级管理员和普通管理员登录后的 `/api/pricing` 返回 9 个国内模型加 8 个 AntiGravity 模型。
- 管理员可用分组包含 `auto` 与 `admin`；普通用户不包含 `admin`。
- 8 个模型的供应商、描述、端点和价格与设计表一致。
- 数据库中不存在该渠道的内部模型能力记录。

### 云端调用验收

使用现有令牌且不输出令牌值：

- 超级管理员普通 API Key 通过 `auto` 调用一个国内模型成功；
- 同一个 Key 调用一个 Claude 模型成功；
- 同一个 Key 调用一个 Gemini 模型成功；
- 普通管理员普通 API Key 调用 AntiGravity 模型成功；
- 普通用户 Key 调用同一 AntiGravity 模型在 New API 层被拒绝，且 AntiGravity 日志中没有对应上游请求；
- 调用日志显示实际选中的分组分别为 `default` 或 `admin`，扣费价格符合配置。

烟雾请求使用最短提示词和最小输出上限，降低实际上游消耗。

## 完成标准

只有同时满足以下条件才视为完成：

- 8 个精选模型只对角色 `10`、`100` 可见和可用；
- 管理员现有普通 API Key 可以无感调用国内与 AntiGravity 模型；
- 新管理员无需再次运行安装工具；
- 普通用户无法通过直接指定模型名或分组绕过权限；
- 模型广场与实际扣费符合官方价格和 Gemini 200K 阶梯；
- 配置工具幂等，部署有备份并通过全部验收。
