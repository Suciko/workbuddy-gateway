# CodeBuddy API 接入与使用说明

本文档说明我这里是怎么把 Tencent CodeBuddy 的 API 接入 Hermes Agent 使用的，以及接入时需要注意哪些坑。

文档里不会写真实 API Key。真实 Key 统一放在 Hermes 配置文件或环境变量里，不要写进普通文档、代码仓库、聊天记录。

---

## 1. 这次接入的核心结论

CodeBuddy 提供的 `ck_...` 形式 Key 可以当作一个 OpenAI-Compatible API 来接入 Hermes。

已验证可用的基础地址是：

```text
https://copilot.tencent.com/v2
```

实际聊天接口路径是：

```text
/chat/completions
```

组合起来就是：

```text
https://copilot.tencent.com/v2/chat/completions
```

不要用下面这些地址：

```text
https://api.codebuddy.cn/v1
https://copilot.tencent.com/v1
```

之前测试这些地址会出现 404 或接口不匹配。

---

## 2. Hermes 里怎么配置 CodeBuddy API

Hermes 支持自定义 OpenAI-Compatible Provider，所以做法是在 `~/.hermes/config.yaml` 里增加一个 `custom_providers` 配置。

示例：

```yaml
custom_providers:
  - name: codebuddy
    base_url: https://copilot.tencent.com/v2
    api_key: ck_your_key_here
    model: deepseek-v4-pro
```

其中：

- `name: codebuddy` 是这个自定义供应商的名字，后面使用时写 `custom:codebuddy`
- `base_url` 必须写 `https://copilot.tencent.com/v2`
- `api_key` 填你的 CodeBuddy Key，通常是 `ck_...` 开头
- `model` 是默认模型，推荐先用 `deepseek-v4-pro`

如果不想手动编辑，也可以用 Hermes 命令设置，不过 `custom_providers` 这类列表结构手动编辑通常更直观：

```bash
hermes config edit
```

---

## 3. 启动时怎么指定 CodeBuddy

配置好之后，可以这样启动一次性测试：

```bash
cd /home/daoyv/hermes-agent
venv/bin/hermes chat --provider custom:codebuddy -m deepseek-v4-pro -q '只回复 OK' -Q
```

正常情况下，最终应该返回：

```text
OK
```

也可以进入交互模式：

```bash
cd /home/daoyv/hermes-agent
venv/bin/hermes chat --provider custom:codebuddy -m deepseek-v4-pro
```

注意这里我显式写了：

```bash
--provider custom:codebuddy -m deepseek-v4-pro
```

原因是：如果只写 `--provider custom:codebuddy`，Hermes 可能还会沿用全局默认模型，比如 `gpt-5.5`。这样请求会发到 CodeBuddy，但模型名却是 CodeBuddy 不支持的模型，结果就会报错。

---

## 4. 可用模型

之前测试过，下面这些模型名可以通过这个 Key 家族正常返回流式响应：

```text
deepseek-v4-pro
deepseek-v4-flash
deepseek-v3
deepseek-r1
glm-4.6
```

推荐使用：

```text
deepseek-v4-pro
```

适合质量优先，复杂推理、写代码、分析项目都可以用。

如果想更快一点，可以试：

```text
deepseek-v4-flash
```

适合日常对话、简单代码、轻量总结。

---

## 5. 不建议或未通过的模型名

这些模型名之前测试时出现过 `model service info not found`、无权限、模型不存在等问题：

```text
deepseek-v4
deepseek-reasoner
deepseek-chat
hunyuan-t1-latest
hunyuan-turbos-latest
hunyuan-lite
hunyuan-standard
hunyuan-pro
hunyuan-turbo
hunyuan-large
qwen3-coder
qwen3-max
qwen-max
qwen-plus
qwen-turbo
glm-4.5
doubao-seed-1.6
kimi-k2
kimi-k2-0711-preview
gpt-4o
gpt-4o-mini
claude-sonnet-4
claude-3-5-sonnet
gemini-2.5-pro
```

其中 `gemini-2.5-pro` 可能接口识别到了，但测试 Key 没有授权，所以返回类似“only available for authorized users”。

所以接入时不要想当然套用 OpenAI、Claude、Gemini 或其他中转站的模型名，要以 CodeBuddy 实际支持的名字为准。

---

## 6. 直接 HTTP 测试方法

如果想绕开 Hermes，直接验证 CodeBuddy API 是否可用，可以用下面这个 Python 脚本。

注意：CodeBuddy 这个接口更适合用流式请求，`stream` 要写 `true`。

```bash
python3 - <<'PY'
import urllib.request
import json

key = 'ck_your_key_here'
url = 'https://copilot.tencent.com/v2/chat/completions'

data = json.dumps({
    'model': 'deepseek-v4-pro',
    'messages': [
        {'role': 'user', 'content': '只回复 OK'}
    ],
    'stream': True,
    'max_tokens': 16,
}).encode('utf-8')

headers = {
    'Content-Type': 'application/json',
    'Accept': 'text/event-stream',
    'X-Api-Key': key,
}

req = urllib.request.Request(url, data=data, headers=headers, method='POST')
with urllib.request.urlopen(req, timeout=30) as r:
    print('HTTP status:', r.status)
    print(r.read(1200).decode('utf-8', 'replace'))
PY
```

如果成功，会看到 HTTP 200，以及类似 SSE 流式输出的数据片段。

---

## 7. 鉴权 Header 怎么写

测试过 `ck_...` Key 的鉴权方式：

```text
X-Api-Key: ck_...
```

可以用。

下面这种也可以：

```text
Authorization: Bearer ck_...
```

两个 Header 同时带上也能工作。

Hermes 的自定义 Provider 默认走 OpenAI SDK 风格，一般会使用 `Authorization: Bearer ...`，所以不需要额外写一个 Header 转换代理。

也就是说，直接这样配就行：

```yaml
base_url: https://copilot.tencent.com/v2
api_key: ck_your_key_here
```

---

## 8. 最容易踩的坑

### 8.1 base_url 不要写错

正确：

```text
https://copilot.tencent.com/v2
```

错误：

```text
https://api.codebuddy.cn/v1
https://copilot.tencent.com/v1
```

错误地址会导致 404 或请求格式不兼容。

### 8.2 直接 HTTP 测试时要用 stream:true

CodeBuddy 对非流式请求支持不好。之前直接请求如果写：

```json
"stream": false
```

可能返回：

```text
Non-stream chat request is currently not supported
```

所以直接 HTTP 测试时建议写：

```json
"stream": true
```

Hermes 正常 agent 调用本身通常就是流式，所以可以正常工作。

### 8.3 provider 和 model 要一起切

不要只切 Provider，不切模型。

错误示例：

```bash
hermes chat --provider custom:codebuddy
```

这可能导致 Hermes 使用当前默认模型，比如 `gpt-5.5`，然后 CodeBuddy 不认识这个模型。

推荐：

```bash
hermes chat --provider custom:codebuddy -m deepseek-v4-pro
```

### 8.4 不要把真实 Key 写进文档或项目代码

真实 Key 应该放在：

```text
~/.hermes/config.yaml
~/.hermes/.env
Hermes credential pools
```

不要放在：

```text
Git 仓库
普通 Markdown 文档
截图
聊天记录
前端代码
```

### 8.5 CodeBuddy CLI 不能代表 API 不可用

有时候 CodeBuddy 自己的 CLI 在某些模式下可能提示：

```text
Authentication required
```

这不一定代表 `ck_...` API Key 不能用于 Hermes。

判断 API 能不能用，应该看：

```text
https://copilot.tencent.com/v2/chat/completions
```

这个接口的实际返回。

### 8.6 Hermes 配置改完后最好开新会话

模型、provider、辅助模型这类配置在运行中的 Hermes 会话里可能有缓存。

改完配置后建议：

```text
退出当前 Hermes，重新打开
```

或者在交互会话里使用：

```text
/reset
```

这样能避免旧 Provider、旧模型名、旧缓存继续生效。

---

## 9. 我这里实际接入的大致流程

实际接入时主要做了这些事：

1. 确认 CodeBuddy Key 是 `ck_...` 类型。
2. 测试多个可能的接口地址。
3. 排除错误地址，例如 `/v1` 或 `api.codebuddy.cn`。
4. 确认可用地址是 `https://copilot.tencent.com/v2`。
5. 直接请求 `/chat/completions` 做流式测试。
6. 发现非流式请求不支持，所以测试脚本使用 `stream:true`。
7. 测试鉴权 Header，确认 `X-Api-Key` 和 `Authorization: Bearer` 都能用。
8. 在 Hermes 的 `custom_providers` 里新增 `codebuddy`。
9. 用 `custom:codebuddy` 作为 provider。
10. 显式指定模型 `deepseek-v4-pro`。
11. 用 `只回复 OK` 做 smoke test。
12. 再测试多个模型名，整理出可用和不可用列表。

---

## 10. 推荐的最终配置

如果只想稳定可用，推荐这样配：

```yaml
custom_providers:
  - name: codebuddy
    base_url: https://copilot.tencent.com/v2
    api_key: ck_your_key_here
    model: deepseek-v4-pro
```

启动命令：

```bash
cd /home/daoyv/hermes-agent
venv/bin/hermes chat --provider custom:codebuddy -m deepseek-v4-pro
```

一次性测试命令：

```bash
cd /home/daoyv/hermes-agent
venv/bin/hermes chat --provider custom:codebuddy -m deepseek-v4-pro -q '只回复 OK' -Q
```

如果返回 `OK`，说明 API、Key、模型名、Hermes Provider 配置基本都通了。

---

## 11. 排错清单

如果不能用，按这个顺序检查：

1. Key 是否是完整的 `ck_...`，不要复制到一半。
2. `base_url` 是否严格等于 `https://copilot.tencent.com/v2`。
3. 模型名是否是已验证可用的，例如 `deepseek-v4-pro`。
4. Hermes 启动时是否同时指定了 `--provider custom:codebuddy` 和 `-m deepseek-v4-pro`。
5. 直接 HTTP 测试时是否写了 `stream:true`。
6. 是否把真实 Key 写成了带省略号的脱敏形式，例如 `ck_xxx...yyy`。脱敏 Key 不能用于请求。
7. 修改配置后是否重启了 Hermes 会话。
8. 如果返回模型不存在，先换成 `deepseek-v4-pro` 测试，不要用自己猜的模型名。

---

## 12. 一句话总结

CodeBuddy 的 `ck_...` Key 可以在 Hermes 里作为自定义 OpenAI-Compatible Provider 使用。关键是 base_url 写 `https://copilot.tencent.com/v2`，模型用已验证的 `deepseek-v4-pro`，测试时用流式请求，并且不要只切 provider 忘了切 model。
