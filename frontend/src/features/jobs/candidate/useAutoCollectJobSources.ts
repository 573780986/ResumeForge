// SPDX-License-Identifier: Apache-2.0
/**
 * 应用启动时做一次「岗位来源自动采集检查」（岗位来源 = 保存的招聘接口）。
 *
 * 桌面应用没有常驻调度器（见方案 §触发方式）：前端在应用挂载时调一次后端
 * `POST /api/job-sources/auto-collect`，后端按「距上次采集超过 24h 且开启自动采集」
 * 挑出来源逐个采一次。**判定在服务端**，前端不记时间、不存本地状态。
 *
 * 几个刻意的取舍：
 * - **每个页面加载只跑一次**：模块级 `started` 标志，StrictMode 双挂载与热更新都不重复打接口；
 * - **失败完全静默**：这是后台检查，不是用户主动发起的动作。后端不可用/网络断时不该在启动时
 *   弹一条错误（还有别的启动请求要跑），下一次打开应用会再试；
 * - **有新增才提示**：全空/全重复不打扰，采到新岗位才用 Toast 说一声。
 */
import { App } from "antd";
import { useEffect } from "react";
import { autoCollectJobSources } from "../../../api/jobSources";
import { t } from "../../../i18n";

let started = false;

export function useAutoCollectJobSources(): void {
  const { message } = App.useApp();
  useEffect(() => {
    if (started) return;
    started = true;
    autoCollectJobSources()
      .then((result) => {
        const staged = result.collected.reduce((sum, item) => sum + item.staged, 0);
        // 一次都没采（没有到点的来源）或全都重复：不打扰。
        if (result.collected.length === 0) return;
        if (staged > 0) {
          message.success(t("jobs.source.auto-collected", { staged }));
        } else {
          message.info(t("jobs.source.auto-collected-none"));
        }
      })
      .catch(() => {
        // 后台检查失败静默（见文件头）：下次打开应用会再试。
      });
  }, [message]);
}
