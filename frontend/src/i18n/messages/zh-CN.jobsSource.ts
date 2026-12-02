// SPDX-License-Identifier: Apache-2.0
/**
 * 岗位来源（JSON 接口采集）视图：`CandidateJobSourceView`。
 *
 * 一条来源 = 一个保存的「请求链接」（URL / 方法 / 头 / 体 + 筛选 + 自动采集开关）。
 * 本包只放采集视图与来源表单自己的文案；「备选岗位」主体沿用 `jobs.candidate.*`，
 * 「编辑 / 删除 / 取消 / 保存」等通用动作复用 `common.action.*`。
 */
const jobsSource = {
  /** 采集视图标题。 */
  "jobs.source.title": "从接口采集",
  /** 抽屉列表右上角：进采集视图。 */
  "jobs.source.action.open": "从接口采集",
  /** 采集视图的顶部说明。 */
  "jobs.source.intro":
    "保存一个招聘接口（请求链接、方法、请求头、请求体），点「立即采集」就把返回的岗位放进备选岗位。已经采集过的岗位——包括你删除过的——都不会重复导入。",
  /** 来源列表为空时的空态。 */
  "jobs.source.empty": "还没有保存任何接口。新建一个，或直接用内置的「国聘」。",
  /** 新建来源按钮。 */
  "jobs.source.new": "新建来源",
  /** 删除来源的确认标题（动作 + 对象）。 */
  "jobs.source.delete-confirm": "删除这个来源？",
  /** 删除来源的确认正文（只删连接配置，不删已采候选）。 */
  "jobs.source.delete-note":
    "只会删掉这条接口连接，不影响已经采到的备选岗位，也不会删除岗位广场里的岗位。",
  /** 删除来源成功。 */
  "jobs.source.deleted": "已删除这个来源",
  /** 保存来源成功。 */
  "jobs.source.saved": "已保存来源",
  /** 采集进行中按钮文字。 */
  "jobs.source.collecting": "采集中…",
  /** 立即采集按钮。 */
  "jobs.source.collect": "立即采集",
  /** 采集完成（含跳过重复数）。 */
  "jobs.source.collect-done":
    "采集完成：新增 {staged} 条，跳过重复 {duplicate} 条（共抓到 {total} 条）",
  /** 采集失败。 */
  "jobs.source.collect-failed": "采集失败：{message}",
  /** 采集部分失败但已存入一部分。 */
  "jobs.source.collect-partial": "采集未完成：已新增 {staged} 条，原因：{message}",
  /** 上次采集时间。 */
  "jobs.source.last-run": "上次采集：{time}",
  /** 从未采集过。 */
  "jobs.source.never-run": "还没有采集过",
  /** 上次采集失败的小标记（来源行上的红 Tag）。 */
  "jobs.source.last-failed": "上次失败",
  /** 自动采集开关标签。 */
  "jobs.source.auto-enabled": "每天自动采集",
  /** 自动采集开关说明。 */
  "jobs.source.auto-hint": "开启后，打开应用时若今天还没采集过（与上次不是同一天）会自动采集一次。",
  /** 表单：来源名称。 */
  "jobs.source.form.name": "来源名称",
  /** 表单：来源名称占位。 */
  "jobs.source.form.name-placeholder": "如：国聘—重庆后端",
  /** 表单：适配器类型。 */
  "jobs.source.form.kind": "接口类型",
  /** 表单：请求链接。 */
  "jobs.source.form.url": "请求链接",
  /** 表单：请求链接占位。 */
  "jobs.source.form.url-placeholder": "https://… 接口地址",
  /** 表单：请求方法。 */
  "jobs.source.form.method": "请求方法",
  /** 表单：请求头（JSON）。 */
  "jobs.source.form.headers": "请求头（JSON 对象，可留空用适配器默认）",
  /** 表单：请求体（JSON）。 */
  "jobs.source.form.body": "请求体（JSON 对象，可留空用适配器默认；筛选条件改这里的 search）",
  /** 表单：JSON 校验失败提示。 */
  "jobs.source.form.json-invalid": "请求头或请求体不是合法 JSON，请检查后重试",
  /** 表单：名称必填。 */
  "jobs.source.form.name-required": "请填写来源名称",
  /** 表单：保存。 */
  "jobs.source.form.save": "保存来源",
  /** 表单：新建时的标题。 */
  "jobs.source.form.title-create": "新建来源",
  /** 表单：编辑时的标题。 */
  "jobs.source.form.title-edit": "编辑来源",
  /** 采集视图内列表区的无障碍名。 */
  "jobs.source.list-region": "岗位来源列表",
  /** 应用启动时自动采集的结果（有新增）。 */
  "jobs.source.auto-collected": "自动采集完成：本次新增 {staged} 条备选岗位",
  /** 应用启动时自动采集到但没有新岗位。 */
  "jobs.source.auto-collected-none": "自动采集完成：没有新的岗位",
} as const;

export default jobsSource;
