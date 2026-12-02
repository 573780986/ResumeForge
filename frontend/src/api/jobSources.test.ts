// SPDX-License-Identifier: Apache-2.0
import { afterEach, describe, expect, it, vi } from "vitest";
import {
  autoCollectJobSources,
  collectJobSource,
  listJobSourceAdapters,
  listJobSources,
} from "./jobSources";

afterEach(() => {
  vi.unstubAllGlobals();
});

function jsonResponse(payload: unknown): Response {
  return new Response(JSON.stringify(payload), {
    status: 200,
    headers: { "Content-Type": "application/json" },
  });
}

describe("jobSources api", () => {
  it("listJobSources 打到 /api/job-sources", async () => {
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse([]));
    vi.stubGlobal("fetch", fetchMock);
    await listJobSources();
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("/api/job-sources");
    expect(init.method ?? "GET").toBe("GET");
  });

  it("listJobSourceAdapters 打到 /adapters", async () => {
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse([{ kind: "iguopin", label: "国聘" }]));
    vi.stubGlobal("fetch", fetchMock);
    const adapters = await listJobSourceAdapters();
    expect(adapters[0].kind).toBe("iguopin");
    expect(fetchMock.mock.calls[0][0]).toBe("/api/job-sources/adapters");
  });

  it("collectJobSource 以 POST + {pages,page_size} 发送", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      jsonResponse({
        source_id: 1,
        total: 0,
        staged: 0,
        duplicate: 0,
        skipped: 0,
        pages: 1,
        failed: false,
        error: null,
      }),
    );
    vi.stubGlobal("fetch", fetchMock);
    await collectJobSource(7, { pages: 2, pageSize: 50 });
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("/api/job-sources/7/collect");
    expect(init.method).toBe("POST");
    expect(init.body).toBe(JSON.stringify({ pages: 2, page_size: 50 }));
  });

  it("autoCollectJobSources 打到 /auto-collect", async () => {
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse({ collected: [] }));
    vi.stubGlobal("fetch", fetchMock);
    await autoCollectJobSources();
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("/api/job-sources/auto-collect");
    expect(init.method).toBe("POST");
  });
});
