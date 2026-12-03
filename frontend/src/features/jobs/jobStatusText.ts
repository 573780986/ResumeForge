// SPDX-License-Identifier: Apache-2.0
/**
 * 岗位状态 → 界面显示名（列表 Tag 与「复制整行」共用这一份）。
 *
 * 两个调用点必须同口径：列表里显示「开放中」，复制整行却给出 `active`，粘进表格后
 * 同一批数据就有两种写法。归一表因此从 `JobTable.tsx` 搬到这里，谁都不许再抄一份。
 *
 * 值仍然只是**落库协议值**的别名（历史数据里出现过 `active` / `open`），不是产品文案：
 * 归一目标是 `types/job.ts` 的 `JOB_STATUS_OPEN`（`JOB_STATUS_META` 的键），
 * 因此本文件不需要任何中文字面量。
 */
import { t } from "../../i18n";
import { jobStatusLabelKey } from "../../i18n/enum/jobs";
import { JOB_STATUS_OPEN } from "../../types";

/** 历史落库值 → 现行落库值。 */
const LEGACY_STATUS_ALIASES: Record<string, string> = {
  active: JOB_STATUS_OPEN,
  open: JOB_STATUS_OPEN,
};

/** 历史落库值 → 现行落库值（颜色查表也要用它，所以单独导出）。 */
export function normalizeJobStatus(value: string): string {
  return LEGACY_STATUS_ALIASES[value] ?? value;
}

/**
 * 显示名：先归一再查语言包，两者都落空时原样返回（不丢信息）。
 *
 * 模块作用域不求值 `t()`：调用方负责订阅语言变化（列表本来就调了 `useLocale`）。
 */
export function jobStatusText(value: string): string {
  const normalized = normalizeJobStatus(value);
  const labelKey = jobStatusLabelKey(normalized);
  return labelKey ? t(labelKey) : normalized;
}

/** 截止时间分档：给列表状态列做「自动切换 + 临近提醒」用（纯展示派生，不改库）。 */
export const DEADLINE_TIERS = ["expired", "today", "soon", "normal"] as const;
export type DeadlineTier = (typeof DEADLINE_TIERS)[number];

/** 解析 `YYYY-MM-DD...` 为本地当天 0 点；解析不出（空串/“3 天前”）返回 null。 */
function parseISODate(value: string): Date | null {
  const match = /^(\d{4})-(\d{2})-(\d{2})/.exec(value ?? "");
  if (!match) return null;
  const date = new Date(Number(match[1]), Number(match[2]) - 1, Number(match[3]));
  return Number.isNaN(date.getTime()) ? null : date;
}

/** 只比到「日」的整数天差：deadline - today（正数=还有几天，0=今天，负数=已过）。 */
export function daysUntilDeadline(deadline: string, now: Date = new Date()): number | null {
  const due = parseISODate(deadline);
  if (!due) return null;
  const today = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  return Math.round((due.getTime() - today.getTime()) / 86400000);
}

/**
 * 档位：无 deadline 或解析不出 → null（不参与派生，显示原状态）；
 * <0 已截止；=0 今天截止；<=7 临近截止；其余 normal。
 */
export function deadlineTier(deadline: string, now: Date = new Date()): DeadlineTier | null {
  const days = daysUntilDeadline(deadline, now);
  if (days === null) return null;
  if (days < 0) return "expired";
  if (days === 0) return "today";
  if (days <= 7) return "soon";
  return "normal";
}
