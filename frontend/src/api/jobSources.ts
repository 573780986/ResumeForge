// SPDX-License-Identifier: Apache-2.0
/**
 * 岗位来源接口：保存的「请求链接」（URL/方法/头/体/筛选 + 自动采集开关）与采集动作。
 *
 * 后端前缀 `/api/job-sources`（`request()` 会自己补 `/api`）。采集要真的打外部站点，
 * 单页几十条时几秒到十几秒，用 `task` 档预算（30s）比 `default` 宽裕，避免误超时。
 */
import type {
  AutoCollectOut,
  JobSourceAdapter,
  JobSourceCollectResult,
  JobSourceInput,
  JobSourceRecord,
} from "../types";
import { request } from "./client";

/** 可选适配器（来源类型下拉）。 */
export function listJobSourceAdapters(): Promise<JobSourceAdapter[]> {
  return request("/job-sources/adapters");
}

/** 已保存的全部岗位来源。 */
export function listJobSources(): Promise<JobSourceRecord[]> {
  return request("/job-sources");
}

export function createJobSource(payload: JobSourceInput): Promise<JobSourceRecord> {
  return request("/job-sources", { method: "POST", body: JSON.stringify(payload) });
}

export function updateJobSource(
  sourceId: number,
  payload: JobSourceInput,
): Promise<JobSourceRecord> {
  return request(`/job-sources/${sourceId}`, {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}

export function deleteJobSource(sourceId: number): Promise<{ deleted: boolean; id: number }> {
  return request(`/job-sources/${sourceId}`, { method: "DELETE" });
}

/** 手动采集一个来源一次（page 起始、pageSize 每页条数、pages 翻几页）。 */
export function collectJobSource(
  sourceId: number,
  params: { pages?: number; pageSize?: number } = {},
): Promise<JobSourceCollectResult> {
  return request(`/job-sources/${sourceId}/collect`, {
    method: "POST",
    budget: "task",
    body: JSON.stringify({ pages: params.pages ?? 1, page_size: params.pageSize ?? 20 }),
  });
}

/**,
 * 自动采集检查：后端挑出「距上次采集超过 24h 且开启自动采集」的来源逐个采一次。
 * 前端只在应用挂载时调一次即可（桌面应用无常驻调度器）。
 */
export function autoCollectJobSources(): Promise<AutoCollectOut> {
  return request("/job-sources/auto-collect", { method: "POST", budget: "task" });
}

export type {
  AutoCollectOut,
  JobSourceAdapter,
  JobSourceCollectResult,
  JobSourceInput,
  JobSourceRecord,
};
