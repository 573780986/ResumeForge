// SPDX-License-Identifier: Apache-2.0
/**
 * 助手发送前的「大模型是否已配置」闸门。
 *
 * 背景（线上缺陷）：未配置 base_url / model 时，后端在 `message_dispatch` 里**先校验配置、
 * 后落库消息**，于是 `POST /messages` 直接 400，而前端在发请求前就已 `clearContent()`
 * ——用户辛苦打的 prompt 被清空、会话只留一个空壳，看起来像"对话消失了"。
 *
 * 这里把"是否配置"提前到发送前判断（读 `GET /settings/llm` 的生效配置）：
 * 未配置就**拦在发送之前**，保留输入、不建空会话，并引导去设置页。配置好后重新发送即可。
 *
 * 走仓库统一的 `useApi`（首屏自动拉、可 reload）：不手写 useEffect + setState。
 * 只读、不缓存密钥；读取失败时 `configured` 为 null（未知）—— 不因一次读取失败就误拦
 * 正常用户，真正发送失败时的兜底在 `sendAssistantStreamMessage` 里（把原话回填输入框）。
 */
import { useCallback } from "react";
import { getLLMConfig } from "../../../api/settings";
import { useApi } from "../../../hooks/useApi";

export interface AssistantLlmReady {
  /** true=已配置；false=未配置；null=还没读到（首屏 / 读取失败）。只有 false 才拦截。 */
  configured: boolean | null;
  loading: boolean;
  /** 重新读取（用户可能刚在设置页填好回来）。 */
  reload: () => Promise<void>;
}

export function useAssistantLlmReady(): AssistantLlmReady {
  const { data, loading, reload } = useApi(async () => {
    const config = await getLLMConfig();
    return {
      configured: Boolean(config.base_url && config.model) as boolean | null,
    };
  }, []);
  const reloadReady = useCallback(() => reload(), [reload]);
  return {
    // data 未回来时按"未知"(null) 处理；读取失败时 useApi 的 data 保持 undefined，同样 null。
    configured: data ? data.configured : null,
    loading,
    reload: reloadReady,
  };
}
