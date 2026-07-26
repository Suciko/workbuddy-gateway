/* End-to-end test of the patched local_proxy.js.
   Stubs https.request (the Tencent upstream) and drives the real proxy over a real socket. */
const https = require('https');
const http = require('http');
const { EventEmitter } = require('events');
const { Readable } = require('stream');

let pass = 0, fail = 0;
const check = (name, cond, detail = '') => {
  if (cond) { console.log(`  ✓ ${name}`); pass++; }
  else { console.log(`  ✗ ${name}\n      ${detail}`); fail++; }
};

// ---- stub the upstream before loading the proxy ----
let upstreamScript = null; // (res) => void
https.request = function (options, cb) {
  const req = new EventEmitter();
  req.write = () => true;
  req.setTimeout = () => {};
  req.destroy = () => {};
  req.end = () => {
    setImmediate(() => {
      const res = new Readable({ read() {} });
      res.statusCode = 200;
      res.headers = { 'content-type': 'text/event-stream' };
      res.setEncoding = function () { return this; };
      res.destroy = function () { this.emit('close'); };
      cb(res);
      upstreamScript(res);
    });
  };
  return req;
};

process.env.USERPROFILE = process.env.USERPROFILE || '/tmp';
process.env.LOCALAPPDATA = process.env.LOCALAPPDATA || '/tmp';
require('../local_proxy.js');

const post = (path, body, { timeoutMs = 6000 } = {}) => new Promise((resolve, reject) => {
  const data = JSON.stringify(body);
  const req = http.request({
    host: '127.0.0.1', port: 8000, path, method: 'POST',
    headers: { 'Content-Type': 'application/json', 'Authorization': 'Bearer ck_testtoken', 'Content-Length': Buffer.byteLength(data) },
  }, (res) => {
    let out = '';
    res.setEncoding('utf8');
    res.on('data', (c) => { out += c; });
    res.on('end', () => resolve({ status: res.statusCode, body: out }));
  });
  req.on('error', reject);
  const t = setTimeout(() => { req.destroy(); reject(new Error(`client hung >${timeoutMs}ms (response never ended)`)); }, timeoutMs);
  req.once('close', () => clearTimeout(t));
  req.write(data); req.end();
});

const chunk = (content, extra = {}) => JSON.stringify({
  id: 'chatcmpl-1', object: 'chat.completion.chunk', model: 'deepseek-v4-pro',
  choices: [{ index: 0, delta: { content }, finish_reason: null }], ...extra,
});

(async () => {
  await new Promise((r) => setTimeout(r, 400)); // let the server bind

  console.log('\n--- P2-13: trailing SSE buffer must not be dropped ---');

  // last line has NO trailing newline -> pre-fix it was silently lost
  upstreamScript = (res) => {
    res.push(`data: ${chunk('Hello')}\n\n`);
    res.push(`data: ${chunk(' world')}\n\n`);
    res.push(`data: ${JSON.stringify({
      id: 'chatcmpl-1', object: 'chat.completion.chunk', model: 'deepseek-v4-pro',
      choices: [{ index: 0, delta: {}, finish_reason: 'stop' }],
      usage: { prompt_tokens: 100, completion_tokens: 7 },
    })}`); // <-- no trailing \n
    res.push(null);
  };
  let r = await post('/v1/chat/completions', { model: 'deepseek-v4-pro', stream: true, messages: [{ role: 'user', content: 'hi' }] });
  check('stream completes and is terminated with [DONE]', r.body.includes('data: [DONE]'), r.body.slice(-200));
  check('final un-terminated event (finish_reason/usage) is delivered',
        r.body.includes('"finish_reason":"stop"'),
        `tail=${JSON.stringify(r.body.slice(-260))}`);

  console.log('\n--- P2-12: abnormal upstream close must not hang the client ---');
  upstreamScript = (res) => {
    res.push(`data: ${chunk('partial answer')}\n\n`);
    // upstream dies without 'end' and without a terminator
    setTimeout(() => res.destroy(), 60);
  };
  r = await post('/v1/chat/completions', { model: 'deepseek-v4-pro', stream: true, messages: [{ role: 'user', content: 'hi' }] }, { timeoutMs: 6000 });
  check('client response is closed instead of hanging', true, '');
  check('partial content was still delivered', r.body.includes('partial answer'), r.body.slice(0, 200));
  check('a stream terminator was emitted on abnormal close', r.body.includes('data: [DONE]'),
        `tail=${JSON.stringify(r.body.slice(-160))}`);

  console.log('\n--- P1-6 equivalent on the Node path: [DONE] inside content ---');
  upstreamScript = (res) => {
    res.push(`data: ${chunk('run it until [DONE] appears')}\n\n`);
    res.push(`data: ${chunk(' ...and then continue')}\n\n`);
    res.push('data: [DONE]\n\n');
    res.push(null);
  };
  r = await post('/v1/chat/completions', { model: 'deepseek-v4-pro', stream: true, messages: [{ role: 'user', content: 'hi' }] });
  check('content after a literal [DONE] is not truncated',
        r.body.includes('...and then continue'), r.body.slice(0, 300));

  console.log('\n--- non-stream path: trailing buffer + aggregation ---');
  upstreamScript = (res) => {
    res.push(`data: ${chunk('Answer part 1')}\n\n`);
    res.push(`data: ${JSON.stringify({
      id: 'chatcmpl-9', object: 'chat.completion.chunk', model: 'deepseek-v4-pro',
      choices: [{ index: 0, delta: { content: ' + part 2' }, finish_reason: 'stop' }],
      usage: { prompt_tokens: 50, completion_tokens: 5 },
    })}`); // no trailing newline
    res.push(null);
  };
  r = await post('/v1/chat/completions', { model: 'deepseek-v4-pro', stream: false, messages: [{ role: 'user', content: 'hi' }] });
  let parsed = null;
  try { parsed = JSON.parse(r.body); } catch (e) {}
  check('non-stream returns valid JSON', !!parsed, r.body.slice(0, 200));
  check('final un-terminated chunk is included in the aggregated answer',
        !!parsed && (parsed.choices?.[0]?.message?.content || '').includes('+ part 2'),
        JSON.stringify(parsed?.choices?.[0]?.message?.content));

  console.log(`\n${pass} passed, ${fail} failed\n`);
  process.exit(fail ? 1 : 0);
})().catch((e) => { console.error('FATAL:', e.message); process.exit(1); });
