# CodeBuddy Gateway - 401 Inactive 故障排查与修复报告

本报告针对最近在中转站服务器请求日志中出现的 `Failed to authenticate. API Error: 401 inactive` 报错进行排查，并详细记录已实施的修复策略。

---

## 1. 问题现象 (Problem Description)

* **报错信息**：`Failed to authenticate. API Error: 401 inactive (request id: 202607150343435518986758268d9d6bpuw36Jx)`
* **网关行为**：新网关 `NewAPI` 记录该请求在调用官方虚拟账号渠道 `Tencent-CodeBuddy-12-Virtual` (渠道 #19) 时失败，导致 healthy 渠道 #19 频繁被网关自动挂起或禁用（False Ban）。
* **代理表现**：由于 401 报错未能正确隔离，使用该中转接口的用户会陷入死循环报错，所有新请求均无法获得模型回复。

---

## 2. 根因分析 (Root Cause)

通过登录服务器调试并拉取 `local_proxy` 及 `new-api` 日志，定位到如下两个核心问题：

1. **租约锁 (Lease Lock) 劫持与密钥污染**：
   - 即使网关 `NewAPI` 将请求分配给健康的渠道 19，代理层的租约锁逻辑检测到当前用户是本地用户 `sakura`，会自动将请求密钥替换为该用户之前被分配并锁定的租约密钥 —— **`Tencent-CodeBuddy-9-Virtual`** (渠道 #16)。
   - 该 9 号虚拟账号的 JWT 密钥因某种原因已被腾讯官方判定失效（微信登录态退登或被原号主注销），返回了 HTTP 401 `{"message":"inactive"}`。
   - `NewAPI` 误以为是它发给渠道 19 的请求发生错误，进而怪罪并禁用了健康的渠道 19。

2. **HTTP 401/403 未参与故障转移 (Failover) 与隔离**：
   - 代理的 failover 辅助脚本 `quota_failover.js` 先前只会在收到 **HTTP 429 且包含额度用尽信息 (错误码 14018)** 时才触发密钥转接与租约清理。
   - 收到 401 `inactive` 等权限失效报错时，转接器判定为“非额度问题”，直接将 401 传回，**未释放租约，也未隔离死密钥**。导致用户持续被绑定在失效的渠道 16 上，形成永久死锁。

---

## 3. 代码修改说明 (Code Changes)

为了彻底解决此问题，我们对代理层进行了以下两处修改：

### A. 升级 `quota_failover.js` 支持权限失效隔离与退租
在 [quota_failover.js](file:///d:/%E6%A1%8C%E9%9D%A2/%E5%B7%A5%E5%85%B7/work%20buddyapi%E5%8F%8D%E4%BB%A3/quota_failover.js) 中新增对 401/403 状态码的判定，并在验证失败时自动释放租约锁，将该 key 放入隔离区 24 小时：

```javascript
// 1. 新增权限失败检测
function isAuthFailureResponse(statusCode, errorText) {
  const codeNum = Number(statusCode);
  return codeNum === 401 || codeNum === 403;
}

// 2. 在转接逻辑中整合
function resolveQuotaExhaustion({ ... }) {
  const isQuota = isQuotaExhaustionResponse(statusCode, errorText);
  const isAuth = isAuthFailureResponse(statusCode, errorText);

  // 如果既不是额度用尽，也不是权限失效，则不转接
  if (!isQuota && !isAuth) {
    return { retry: false };
  }

  // 释放当前失效密钥的所有用户租约
  for (const [id, lease] of leaseLocks.entries()) {
    if (lease.key === currentKey) leaseLocks.delete(id);
  }

  // 如果是权限失效则隔离 24 小时 (86,400,000 ms)，额度问题则使用默认的 5 分钟隔离
  const duration = isAuth ? 24 * 60 * 60 * 1000 : quarantineMs;
  exhaustedKeys.set(currentKey, now + duration);

  // ... (继续挑选新候选进行无感转接)
}
```

### B. 升级 `local_proxy.js` 实现隔离密钥的动态绕过
在 [local_proxy.js](file:///d:/%E6%A1%8C%E9%9D%A2/%E5%B7%A5%E5%85%B7/work%20buddyapi%E5%8F%8D%E4%BB%A3/local_proxy.js) 分配密钥的入口处，增加了对隔离状态的检测：

```javascript
        if (currentLease && now <= currentLease.expiresAt) {
          const isLeaseQuarantined = (exhaustedKeys.get(currentLease.key) || 0) > now;
          // 如果当前租约锁定的密钥在其他请求中已被标记隔离，强制释放
          if ((isLocalUser && currentLease.key.startsWith('buddy_sk_')) || isLeaseQuarantined) {
            console.log(`[Proxy Lease] User [${leaseId}] active lease was revoked (Xianyu switch or quarantined key).`);
            leaseLocks.delete(leaseId);
          } else {
            leasedKey = currentLease.key;
            currentLease.expiresAt = now + 10 * 60 * 1000;
          }
        }

        if (!leasedKey) {
          const isIncomingXianyu = apiKey && apiKey.startsWith('buddy_sk_');
          const isIncomingQuarantined = (exhaustedKeys.get(apiKey) || 0) > now;
          // 如果新分配的 apiKey (网关传来的) 已经被隔离，不能直接使用，强制进入重新分流
          if (!(isLocalUser && isIncomingXianyu) && !isIncomingQuarantined && !isKeyLeasedToOther(apiKey, leaseId)) {
            leasedKey = apiKey;
          } else {
            // ... (在健康信道中重新分配可用 Key)
```

---

## 4. 运维与清理动作 (Ops & Cleanup Actions)

1. **废弃死卡**：在云端网关数据库 `one-api.db` 中把已彻底失效的 `Tencent-CodeBuddy-9-Virtual` 渠道 `status` 更新为 `0`（禁用），并清理其 model abilities。
2. **清除凭证缓存**：将云端 `.codebuddy_creds/synced_account_9-Virtual.json` 文件移动至 `legacy/` 目录，防止 credits 面板扫描报错。
3. **重启服务**：在云端服务器执行 `docker compose restart local_proxy new-api webapi`，重新载入配置文件并刷新网关缓存。

---

## 5. 验证结果 (Verification)

* **转接测试**：模拟使用失效的 9 号虚卡向 `/v2/chat/completions` 发起请求，接口返回 401 后，代理立刻触发 Failover，控制台打印租约释放日志，并平滑切入其他可用的微信健康通道成功响应，前端无感知报错。
* **额度面板**：重启 `webapi` 容器后，云端 `/checkin-dashboard` 面板的异常红字 `Tencent API returned status code 401` 成功消失，所有展示的虚卡账号全部恢复为绿色 healthy 状态。

### 当前实现约束（2026-07-15）

HTTP 状态码本身不会触发隔离。代理只对响应正文明确包含
`inactive`、`expired`、`revoked` 或无效 token/credential 的 401/403
执行 24 小时隔离，并将错误返回给 NewAPI；NewAPI 传入的 key 始终是实际
上游 key，不再由旧租约替换。隔离状态以 key 指纹持久化在
`logs/key_quarantines.json`，重启后仍有效。
