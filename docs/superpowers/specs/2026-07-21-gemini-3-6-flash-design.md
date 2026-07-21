# Gemini 3.6 Flash 中转站模型注册设计

## 背景

本地 `antigravity-proxy` 版本为 2.8.5。上游 GitHub 仓库当前最新发布版也是 v2.8.5，插件本身通过 AntiGravity 的可用模型接口动态获取模型，不包含 Gemini 3.6 的静态映射。

中转站已有独立的 AntiGravity 渠道配置层：`setup_antigravity_channel.py` 负责维护公开模型别名、上游内部模型映射、渠道能力、模型元数据和计费倍率。

## 目标

在中转站的 `Antigravity-Proxy` 渠道中新增公开模型 `gemini-3.6-flash`，并映射到 AntiGravity 上游标识 `gemini-3.6-flash-tiered`。

## 方案

- 不替换或修改 `antigravity-proxy` GitHub 插件核心代码。
- 在 `setup_antigravity_channel.py` 的既有 `PUBLIC_MODELS`、`MODEL_MAPPING`、倍率和描述配置中新增一项。
- 复用现有 Flash 档的中转站倍率：`ModelRatio=0.75`、`CompletionRatio=6.0`、`CacheRatio=0.1`。这只是中转站内部计费倍率，不宣称 Google 已公布 Gemini 3.6 官方价格。
- 继续使用已有的 `validate_upstream_models()` 保护：只有 `/v1/models` 返回 `gemini-3.6-flash-tiered` 时，`--apply` 才会写入数据库；否则保持现状并报错。
- 保持操作幂等：重复执行只更新同一渠道、能力和模型元数据，不创建重复记录。

## 测试与验证

- 扩展现有配置单元测试，验证公开模型列表、映射、渠道能力、模型元数据和倍率包含 Gemini 3.6。
- 先让新增断言在旧代码上失败，再实现最小配置变更并验证通过。
- 使用测试 HTTP 服务模拟 `/v1/models`，不在测试中暴露真实令牌。
- 最终检查工作区差异，确保没有修改 `antigravity-proxy` 核心代码或用户已有未提交文件。

## 非目标

- 不升级依赖、不替换 GitHub 插件、不改请求转换和重试逻辑。
- 不在上游 ID 未确认时强行写入生产数据库。
