// SPDX-License-Identifier: Apache-2.0
"use strict";

// 固定后端端口与冲突裁决（desktop 壳）。
//
// 为什么固定：窗口加载 http://127.0.0.1:<port>，而浏览器 localStorage 按 origin
// （含端口）隔离。每次随机分端口 = 每次都是"新站点"，localStorage 全空，于是
// 「首次使用引导」每次启动都弹、侧栏折叠等本机偏好每次都被重置。固定端口让 origin
// 稳定，这些前台状态就守得住。默认值 8005 与 start.cmd / Start-ResumeForge.ps1 一致。
//
// 冲突处理沿用 start.cmd 的哲学：别人的程序不动、自己的残留清掉、自己的健康就沿用。
// 这里的函数都接收 manager 作为第一个参数（不绑定类），方便注入测试、也把这块逻辑
// 从已顶到 500 行预算的 backend-manager.js 里分出去。

const net = require("net");
const processIdentity = require("./process-identity");
const { BACKEND_COMMAND_PATTERNS } = require("./backend-stop");
const { readPidRecord } = require("./backend-logs");

const FIXED_BACKEND_PORT = 8005;

/** 端口冲突：固定端口上有一个不是简历通自己的后端在监听。 */
class PortConflictError extends Error {
  constructor(port, cause) {
    super(`端口 ${port} 已被别的程序占用（不是简历通自己的后端，所以不会去动它）。`);
    this.name = "PortConflictError";
    this.code = "PORT_CONFLICT";
    this.port = port;
    if (cause) this.cause = cause;
  }
}

// 随机挑一个空闲端口（固定端口被别人占用、用户选择"换端口继续"时用）。
function findFreePort() {
  return new Promise((resolve, reject) => {
    const server = net.createServer();
    server.unref();
    server.on("error", reject);
    server.listen(0, "127.0.0.1", () => {
      const { port } = server.address();
      server.close(() => resolve(port));
    });
  });
}

// 端口是否空闲（能 bind 上就是空闲）。
function isPortFree(port) {
  return new Promise((resolve) => {
    const server = net.createServer();
    server.unref();
    server.once("error", () => resolve(false));
    server.listen(port, "127.0.0.1", () => {
      server.close(() => resolve(true));
    });
  });
}

// 端口裁决：固定端口 8005，冲突时按 start.cmd 同一套哲学处理——别人的不动、
// 自己的残留清掉、自己的健康就沿用。返回端口号；别人占用则抛 PortConflictError。
function portFree(manager, port) {
  return typeof manager.isPortFree === "function" ? manager.isPortFree(port) : isPortFree(port);
}

async function resolveBackendPort(manager, onStage) {
  const port = FIXED_BACKEND_PORT;
  if (await portFree(manager, port)) return port;

  // 端口被占：先看它是不是"自己的健康后端"（用户已开着一份，这次沿用）。
  if (await manager.isHealthy(`http://127.0.0.1:${port}`)) {
    manager.url = `http://127.0.0.1:${port}`;
    if (onStage) onStage("health-check");
    return port;
  }

  // 端口被占但不健康：若是"上一次留下的自己人"，停掉再起（与 start.cmd 一致）。
  const stoppedOwn = await stopStaleBackendOnPort(manager, port);
  if (stoppedOwn && (await portFree(manager, port))) return port;

  // 都不是：别人的程序占着，交给调用方弹窗。
  throw new PortConflictError(port);
}

// 固定端口上的进程是否本应用遗留的后端；是则停掉它，返回 true。
// 判据与 stop() 一致：pid 记录里有身份、且命令行匹配 uvicorn app.main:app。
async function stopStaleBackendOnPort(manager, port) {
  let record = null;
  try {
    record = readPidRecord(manager);
  } catch {
    record = null;
  }
  if (!record) return false;
  try {
    const verdict = await manager.verifyProcessFn(record, {
      commandPatterns: BACKEND_COMMAND_PATTERNS,
      execFileFn: manager.execFileFn,
    });
    if (!verdict || verdict.status !== processIdentity.STATUS_VERIFIED) {
      return false;
    }
  } catch {
    return false;
  }
  try {
    manager.url = `http://127.0.0.1:${port}`;
    await manager.stop();
  } catch {
    return false;
  }
  return true;
}


// 启动后端并处理固定端口冲突：把"start 抛 PortConflictError -> 弹窗 -> 换端口重试 / 退出"
// 这段固定流程收在一处，main.js 只注入回调。返回最终 url；用户选"退出"时通过 quit()
// 关闭应用并返回一个永不 settle 的 promise（调用方不应在退出途中继续切界面）。
async function startWithPortConflictFallback(backend, onStage, {
  confirmPortConflict,
  findFreePortFn,
  quit,
  log,
}) {
  const attempt = (port) =>
    port == null
      ? backend.start(onStage)
      : backend.start(onStage, { port });
  try {
    return await attempt(null);
  } catch (err) {
    if (!(err instanceof PortConflictError)) throw err;
    if (log) log(`backend port ${err.port} occupied by another program; asking user`);
    const cont = await confirmPortConflict(err.port);
    if (!cont) {
      if (log) log("user chose to quit on port conflict");
      quit();
      return new Promise(() => {});
    }
    const fallbackPort = await (findFreePortFn || findFreePort)();
    if (log) log(`retrying backend on fallback port ${fallbackPort}`);
    return attempt(fallbackPort);
  }
}

module.exports = {
  FIXED_BACKEND_PORT,
  PortConflictError,
  isPortFree,
  findFreePort,
  resolveBackendPort,
  stopStaleBackendOnPort,
  startWithPortConflictFallback,
};
