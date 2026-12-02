// SPDX-License-Identifier: Apache-2.0
/**
 * 岗位来源（JSON 接口采集）视图：保存的「请求链接」列表 + 新建/编辑来源 + 立即采集。
 *
 * 抽屉里的第五屏。**一个容器原则**：这里没有第二个 Modal/Drawer 叠层；来源表单是这一
 * 视图内的一个内联卡片，采集结果走 `message`（Toast）。去重口径由后端保证（含已删除候选与
 * 已导入岗位），前端只负责展示账目。自动采集由 `AppShell` 挂载时统一触发。
 */
import { DeleteOutlined, EditOutlined, PlusOutlined, ReloadOutlined } from "@ant-design/icons";
import {
  App,
  Button,
  Card,
  Flex,
  Input,
  Listy,
  Popconfirm,
  Select,
  Space,
  Switch,
  Tag,
  Typography,
} from "antd";
import { useCallback, useEffect, useState } from "react";
import {
  collectJobSource,
  createJobSource,
  deleteJobSource,
  listJobSourceAdapters,
  listJobSources,
  updateJobSource,
} from "../../../api/jobSources";
import { t } from "../../../i18n";
import { formatServerTime } from "../../../utils/serverTime";
import { useLocale } from "../../../i18n/i18nContext";
import type { JobSourceAdapter, JobSourceInput, JobSourceRecord } from "../../../types";
import EmptyState from "../../../components/common/EmptyState";
import LoadingBlock from "../../../components/common/LoadingBlock";
import { ListyItem } from "../../../components/common/ListyItem";

/** HTTP 方法：界面里直接显示协议值，不做本地化（与后端对齐）。 */
const REQUEST_METHODS = ["POST", "GET"] as const;

interface Props {
  /** 采集到新条数后由抽屉刷新列表。 */
  onImported: (imported: number) => void;
}

/** 表单态：把来源行摊平成受控字段（头/体在编辑时序列化成文本，保存时再解析）。 */
interface FormState {
  id: number | null;
  name: string;
  kind: string;
  requestUrl: string;
  requestMethod: "POST" | "GET";
  headersText: string;
  bodyText: string;
  autoEnabled: boolean;
}

const EMPTY_FORM: FormState = {
  id: null,
  name: "",
  kind: "",
  requestUrl: "",
  requestMethod: "POST",
  headersText: "",
  bodyText: "",
  autoEnabled: false,
};

function toForm(source: JobSourceRecord): FormState {
  return {
    id: source.id,
    name: source.name,
    kind: source.kind,
    requestUrl: source.request_url,
    requestMethod: source.request_method,
    headersText: Object.keys(source.headers ?? {}).length
      ? JSON.stringify(source.headers, null, 2)
      : "",
    bodyText: Object.keys(source.body ?? {}).length ? JSON.stringify(source.body, null, 2) : "",
    autoEnabled: source.auto_enabled,
  };
}

/** 上次采集时间展示成一句话；没有则「还没有采集过」。 */
function lastRunText(source: JobSourceRecord): string {
  if (!source.last_run_at) return t("jobs.source.never-run");
  return t("jobs.source.last-run", { time: formatServerTime(source.last_run_at) });
}

/** 空串 → {}；非对象 → null（表示"格式不对"，由调用方报错）。 */
function parseJsonField(text: string): Record<string, unknown> | null {
  if (!text.trim()) return {};
  try {
    const value = JSON.parse(text);
    if (value === null || typeof value !== "object" || Array.isArray(value)) return null;
    return value as Record<string, unknown>;
  } catch {
    return null;
  }
}

export function CandidateJobSourceView({ onImported }: Props) {
  const { message } = App.useApp();
  useLocale();
  const [sources, setSources] = useState<JobSourceRecord[]>([]);
  const [adapters, setAdapters] = useState<JobSourceAdapter[]>([]);
  const [loading, setLoading] = useState(true);
  const [form, setForm] = useState<FormState | null>(null);
  const [saving, setSaving] = useState(false);
  const [collectingId, setCollectingId] = useState<number | null>(null);

  // 纯取数（不含 setState）：effect 内联调用后 .then 应用，Compiler 才能验证非同步更新。
  const fetchSources = useCallback(async (): Promise<{
    list: JobSourceRecord[];
    adapters: JobSourceAdapter[];
  } | null> => {
    try {
      const [list, adapterList] = await Promise.all([listJobSources(), listJobSourceAdapters()]);
      return { list, adapters: adapterList };
    } catch (error) {
      message.error(error instanceof Error ? error.message : t("jobs.candidate.load-failed"));
      return null;
    }
  }, [message]);

  const load = useCallback(async () => {
    setLoading(true);
    const result = await fetchSources();
    if (result !== null) {
      setSources(result.list);
      setAdapters(result.adapters);
    }
    setLoading(false);
  }, [fetchSources]);

  useEffect(() => {
    void fetchSources().then((result) => {
      if (result !== null) {
        setSources(result.list);
        setAdapters(result.adapters);
      }
      setLoading(false);
    });
  }, [fetchSources]);

  const startCreate = () => {
    setForm({ ...EMPTY_FORM, kind: adapters[0]?.kind ?? "iguopin" });
  };

  const save = async () => {
    if (!form) return;
    if (!form.name.trim()) {
      message.warning(t("jobs.source.form.name-required"));
      return;
    }
    const headers = parseJsonField(form.headersText);
    const body = parseJsonField(form.bodyText);
    if (headers === null || body === null) {
      message.error(t("jobs.source.form.json-invalid"));
      return;
    }
    const payload: JobSourceInput = {
      name: form.name.trim(),
      kind: form.kind,
      request_url: form.requestUrl.trim(),
      request_method: form.requestMethod,
      headers: headers as Record<string, string>,
      body,
      auto_enabled: form.autoEnabled,
    };
    setSaving(true);
    try {
      if (form.id === null) {
        await createJobSource(payload);
      } else {
        await updateJobSource(form.id, payload);
      }
      message.success(t("jobs.source.saved"));
      setForm(null);
      await load();
    } catch (error) {
      message.error(error instanceof Error ? error.message : t("jobs.candidate.save-failed"));
    } finally {
      setSaving(false);
    }
  };

  const remove = async (source: JobSourceRecord) => {
    try {
      await deleteJobSource(source.id);
      message.success(t("jobs.source.deleted"));
      await load();
    } catch (error) {
      message.error(error instanceof Error ? error.message : t("jobs.candidate.delete-failed"));
    }
  };

  const collect = async (source: JobSourceRecord) => {
    setCollectingId(source.id);
    try {
      const result = await collectJobSource(source.id, { pages: 1, pageSize: 20 });
      if (result.failed) {
        if (result.staged > 0) {
          message.warning(
            t("jobs.source.collect-partial", {
              staged: result.staged,
              message: result.error ?? "",
            }),
          );
        } else {
          message.error(t("jobs.source.collect-failed", { message: result.error ?? "" }));
        }
      } else {
        message.success(
          t("jobs.source.collect-done", {
            staged: result.staged,
            duplicate: result.duplicate,
            total: result.total,
          }),
        );
      }
      await load();
      if (result.staged > 0) onImported(result.staged);
    } catch (error) {
      message.error(
        t("jobs.source.collect-failed", {
          message: error instanceof Error ? error.message : "",
        }),
      );
    } finally {
      setCollectingId(null);
    }
  };

  if (loading) return <LoadingBlock />;

  return (
    <Space orientation="vertical" size={12} style={{ width: "100%" }}>
      <Typography.Text type="secondary">{t("jobs.source.intro")}</Typography.Text>

      {form ? (
        <Card
          size="small"
          title={
            form.id === null ? t("jobs.source.form.title-create") : t("jobs.source.form.title-edit")
          }
        >
          <Space orientation="vertical" size={10} style={{ width: "100%" }}>
            <Typography.Text>{t("jobs.source.form.name")}</Typography.Text>
            <Input
              value={form.name}
              placeholder={t("jobs.source.form.name-placeholder")}
              onChange={(event) => setForm({ ...form, name: event.target.value })}
            />
            <Flex gap={8} wrap>
              <Select
                style={{ minWidth: 180 }}
                value={form.kind}
                aria-label={t("jobs.source.form.kind")}
                placeholder={t("jobs.source.form.kind")}
                options={adapters.map((a) => ({ value: a.kind, label: a.label }))}
                onChange={(value) => setForm({ ...form, kind: value })}
              />
              <Select
                style={{ width: 120 }}
                value={form.requestMethod}
                aria-label={t("jobs.source.form.method")}
                // 与接口对齐：选项文案就是协议值本身（GET / POST 是 HTTP 方法，
                // 不是要翻译的界面文案，见 AGENTS.md「界面已双语化」第 2 条）。
                options={REQUEST_METHODS.map((method) => ({ value: method, label: method }))}
                onChange={(value: "POST" | "GET") => setForm({ ...form, requestMethod: value })}
              />
            </Flex>
            <Typography.Text>{t("jobs.source.form.url")}</Typography.Text>
            <Input
              value={form.requestUrl}
              placeholder={t("jobs.source.form.url-placeholder")}
              onChange={(event) => setForm({ ...form, requestUrl: event.target.value })}
            />
            <Input.TextArea
              rows={4}
              value={form.headersText}
              placeholder={t("jobs.source.form.headers")}
              onChange={(event) => setForm({ ...form, headersText: event.target.value })}
            />
            <Input.TextArea
              rows={6}
              value={form.bodyText}
              placeholder={t("jobs.source.form.body")}
              onChange={(event) => setForm({ ...form, bodyText: event.target.value })}
            />
            <Flex align="center" gap={8} wrap>
              <Switch
                checked={form.autoEnabled}
                onChange={(checked) => setForm({ ...form, autoEnabled: checked })}
              />
              <Typography.Text>{t("jobs.source.auto-enabled")}</Typography.Text>
              <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                {t("jobs.source.auto-hint")}
              </Typography.Text>
            </Flex>
            <Flex justify="end" gap={8}>
              <Button onClick={() => setForm(null)} disabled={saving || undefined}>
                {t("common.action.cancel")}
              </Button>
              <Button type="primary" loading={saving} onClick={() => void save()}>
                {t("jobs.source.form.save")}
              </Button>
            </Flex>
          </Space>
        </Card>
      ) : (
        <Flex justify="end">
          <Button type="primary" icon={<PlusOutlined />} onClick={startCreate}>
            {t("jobs.source.new")}
          </Button>
        </Flex>
      )}

      {sources.length === 0 ? (
        <EmptyState description={t("jobs.source.empty")} />
      ) : (
        <Listy
          items={sources}
          rowKey={(item) => item.id}
          itemRender={(source) => {
            const result = source.last_result as Record<string, unknown> | null;
            const lastFailed = Boolean(result && result.failed);
            const busyElsewhere = collectingId !== null && collectingId !== source.id;
            return (
              <ListyItem>
                <Flex justify="space-between" gap={12} wrap align="center">
                  <Space orientation="vertical" size={2}>
                    <Space size={6} wrap>
                      <Typography.Text strong>{source.name}</Typography.Text>
                      <Tag>{source.kind}</Tag>
                      {source.auto_enabled ? (
                        <Tag color="processing">{t("jobs.source.auto-enabled")}</Tag>
                      ) : null}
                      {lastFailed ? <Tag color="error">{t("jobs.source.last-failed")}</Tag> : null}
                    </Space>
                    <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                      {lastRunText(source)}
                    </Typography.Text>
                  </Space>
                  <Space size={8} wrap>
                    <Button
                      icon={<ReloadOutlined />}
                      loading={collectingId === source.id}
                      disabled={busyElsewhere || undefined}
                      onClick={() => void collect(source)}
                    >
                      {collectingId === source.id
                        ? t("jobs.source.collecting")
                        : t("jobs.source.collect")}
                    </Button>
                    <Button
                      icon={<EditOutlined />}
                      aria-label={t("jobs.candidate.action.edit")}
                      onClick={() => setForm(toForm(source))}
                    />
                    <Popconfirm
                      title={t("jobs.source.delete-confirm")}
                      description={t("jobs.source.delete-note")}
                      okText={t("common.action.delete")}
                      cancelText={t("common.action.cancel")}
                      okButtonProps={{ danger: true }}
                      onConfirm={() => void remove(source)}
                    >
                      <Button
                        danger
                        icon={<DeleteOutlined />}
                        aria-label={t("common.action.delete")}
                      />
                    </Popconfirm>
                  </Space>
                </Flex>
              </ListyItem>
            );
          }}
        />
      )}
    </Space>
  );
}
