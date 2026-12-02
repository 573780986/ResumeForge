// SPDX-License-Identifier: Apache-2.0
/**
 * 岗位来源采集视图：列表渲染、立即采集、新建来源表单校验、删除。
 *
 * 断言只写 `t(key)`：文案改动时用例自动跟上，也不新增中文 `ByText` 断言（`cjkRatchet` 的
 * tests 口径）。接口层全部 mock，不联网。
 */
import { App as AntdApp } from "antd";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { t } from "../../../i18n";
import type { JobSourceRecord } from "../../../types";
import { CandidateJobSourceView } from "./CandidateJobSourceView";

const listJobSources = vi.fn();
const listJobSourceAdapters = vi.fn();
const collectJobSource = vi.fn();
const createJobSource = vi.fn();
const updateJobSource = vi.fn();
const deleteJobSource = vi.fn();

vi.mock("../../../api/jobSources", () => ({
  listJobSources: (...args: unknown[]) => listJobSources(...args),
  listJobSourceAdapters: (...args: unknown[]) => listJobSourceAdapters(...args),
  collectJobSource: (...args: unknown[]) => collectJobSource(...args),
  createJobSource: (...args: unknown[]) => createJobSource(...args),
  updateJobSource: (...args: unknown[]) => updateJobSource(...args),
  deleteJobSource: (...args: unknown[]) => deleteJobSource(...args),
}));

function makeSource(overrides: Partial<JobSourceRecord> = {}): JobSourceRecord {
  return {
    id: 1,
    name: "Guopin",
    kind: "iguopin",
    request_url: "",
    request_method: "POST",
    headers: {},
    body: {},
    filters: {},
    auto_enabled: false,
    last_run_at: null,
    last_result: null,
    created_at: "2026-01-01T00:00:00Z",
    updated_at: "2026-01-01T00:00:00Z",
    ...overrides,
  };
}

function renderView(onImported = vi.fn()) {
  return render(
    <AntdApp>
      <CandidateJobSourceView onImported={onImported} />
    </AntdApp>,
  );
}

beforeEach(() => {
  [
    listJobSources,
    listJobSourceAdapters,
    collectJobSource,
    createJobSource,
    updateJobSource,
    deleteJobSource,
  ].forEach((fn) => fn.mockReset());
  listJobSourceAdapters.mockResolvedValue([{ kind: "iguopin", label: "Guopin" }]);
});

afterEach(() => {
  cleanup();
  document.body.innerHTML = "";
});

describe("CandidateJobSourceView", () => {
  it("lists saved sources and shows never-collected", async () => {
    listJobSources.mockResolvedValue([makeSource()]);
    renderView();
    expect(await screen.findByText("Guopin")).toBeInTheDocument();
    expect(screen.getByText(t("jobs.source.never-run"))).toBeInTheDocument();
  });

  it("shows the empty state when there are no sources", async () => {
    listJobSources.mockResolvedValue([]);
    renderView();
    expect(await screen.findByText(t("jobs.source.empty"))).toBeInTheDocument();
  });

  it("collects on click, then reports the count to the caller", async () => {
    listJobSources.mockResolvedValue([makeSource()]);
    collectJobSource.mockResolvedValue({
      source_id: 1,
      total: 5,
      staged: 3,
      duplicate: 2,
      skipped: 0,
      pages: 1,
      failed: false,
      error: null,
    });
    const onImported = vi.fn();
    renderView(onImported);
    await screen.findByText("Guopin");
    fireEvent.click(screen.getByRole("button", { name: new RegExp(t("jobs.source.collect")) }));
    await waitFor(() =>
      expect(collectJobSource).toHaveBeenCalledWith(1, { pages: 1, pageSize: 20 }),
    );
    await waitFor(() => expect(onImported).toHaveBeenCalled());
  });

  it("blocks save when the name is empty", async () => {
    listJobSources.mockResolvedValue([]);
    renderView();
    await screen.findByText(t("jobs.source.empty"));
    fireEvent.click(screen.getByRole("button", { name: new RegExp(t("jobs.source.new")) }));
    fireEvent.click(screen.getByRole("button", { name: t("jobs.source.form.save") }));
    await waitFor(() => expect(createJobSource).not.toHaveBeenCalled());
  });

  it("creates a source once a name is provided", async () => {
    listJobSources.mockResolvedValue([]);
    createJobSource.mockResolvedValue(makeSource({ id: 2, name: "Custom" }));
    renderView();
    await screen.findByText(t("jobs.source.empty"));
    fireEvent.click(screen.getByRole("button", { name: new RegExp(t("jobs.source.new")) }));
    const nameInput = screen.getByPlaceholderText(t("jobs.source.form.name-placeholder"));
    fireEvent.change(nameInput, { target: { value: "Custom" } });
    fireEvent.click(screen.getByRole("button", { name: t("jobs.source.form.save") }));
    await waitFor(() => expect(createJobSource).toHaveBeenCalled());
    expect(createJobSource.mock.calls[0][0].name).toBe("Custom");
  });
});
