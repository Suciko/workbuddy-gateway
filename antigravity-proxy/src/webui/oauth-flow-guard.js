export function clearExpiredOAuthFlows(flows, now = Date.now(), maxAgeMs = 10 * 60 * 1000) {
    for (const [state, flow] of flows.entries()) {
        if (now - flow.timestamp > maxAgeMs) {
            flow.abortServer?.();
            flows.delete(state);
        }
    }
}

export function hasActiveOAuthFlow(flows) {
    return flows.size > 0;
}
