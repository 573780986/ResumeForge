// SPDX-License-Identifier: Apache-2.0
/** 截止时间分档：纯函数，固定 now 避免随真实日期漂移。 */
import { describe, expect, it } from "vitest";
import { daysUntilDeadline, deadlineTier } from "./jobStatusText";

const NOW = new Date(2026, 11, 3); // 本地 2026-12-03

describe("daysUntilDeadline", () => {
  it("只比到日：今天为 0", () => {
    expect(daysUntilDeadline("2026-12-03", NOW)).toBe(0);
  });
  it("未来为正、过去为负", () => {
    expect(daysUntilDeadline("2026-12-10", NOW)).toBe(7);
    expect(daysUntilDeadline("2026-12-01", NOW)).toBe(-2);
  });
  it("解析不出返回 null（空串/相对描述）", () => {
    expect(daysUntilDeadline("", NOW)).toBeNull();
    expect(daysUntilDeadline("3 天前", NOW)).toBeNull();
  });
});

describe("deadlineTier", () => {
  it("无 deadline / 解析不出 → null", () => {
    expect(deadlineTier("", NOW)).toBeNull();
    expect(deadlineTier("长期有效", NOW)).toBeNull();
  });
  it("已过 → expired", () => {
    expect(deadlineTier("2026-12-02", NOW)).toBe("expired");
  });
  it("今天 → today", () => {
    expect(deadlineTier("2026-12-03", NOW)).toBe("today");
  });
  it("7 天内 → soon（含第 7 天）", () => {
    expect(deadlineTier("2026-12-04", NOW)).toBe("soon");
    expect(deadlineTier("2026-12-10", NOW)).toBe("soon");
  });
  it("超过 7 天 → normal", () => {
    expect(deadlineTier("2026-12-11", NOW)).toBe("normal");
  });
});
