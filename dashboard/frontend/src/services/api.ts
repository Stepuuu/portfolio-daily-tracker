import axios from "axios";
import type { AxiosError } from "axios";
import { languageHeaders, t } from '../lib/i18n.ts';

const API_BASE = "/api";
const REQUEST_TIMEOUT_MS = 10000;

const api = axios.create({
  baseURL: API_BASE,
  timeout: REQUEST_TIMEOUT_MS,
  headers: {
    "Content-Type": "application/json",
  },
});

// 请求拦截器
api.interceptors.request.use(
  (config) => {
    for (const [name, value] of Object.entries(languageHeaders())) config.headers.set(name, value);
    return config;
  },
  (error) => {
    return Promise.reject(error);
  },
);

/** A 200 answer that is text instead of data: a proxy's or a gateway's own page, or an empty body. */
const NOT_DATA = t('后端返回的不是数据（可能是代理或网关自己的页面），请刷新后重试');

// 响应拦截器
api.interceptors.response.use(
  (response) => {
    // Every answer of the API is JSON, which axios has read by now; what still is text cannot be shown as data. The
    // error carries no response: whether a write behind it happened is unknown, as with a lost answer.
    if (typeof response.data === "string" && response.status !== 204 && !response.config.responseType) {
      console.error("API Error:", NOT_DATA, response.config.url);
      return Promise.reject(new Error(NOT_DATA));
    }
    return response;
  },
  (error) => {
    // A request cancelled on purpose (a newer search, a page left) is not an error.
    if (axios.isCancel(error)) return Promise.reject(error);
    const detail =
      error.response?.data?.detail ||
      error.response?.data?.message ||
      error.message;
    // What the reports extension answers may name its own files: the page shows its own text, and nothing is logged.
    if (!error.config?.url?.startsWith("/research")) console.error("API Error:", detail);
    return Promise.reject(error);
  },
);

/** The HTTP status of a failed request; undefined when there was no response (timeout, network). */
export function httpStatus(error: unknown): number | undefined {
  return (error as AxiosError | undefined)?.response?.status;
}

/** What the web framework answers by itself, in English and without a reason: read as no detail at all. */
const BARE = new Set(["Not Found", "Method Not Allowed", "Internal Server Error"]);

/**
 * The backend's Chinese text of a refusal, for rules that read it (features/alerts/rules.ts `fieldForError`): an English
 * answer carries it beside the English one. The shown message when there is none.
 */
export function apiErrorOriginal(error: unknown): string {
  const original = (error as AxiosError<{ detail_original?: unknown }> | undefined)?.response?.data?.detail_original;
  return typeof original === "string" ? original : getApiErrorMessage(error);
}

export function getApiErrorMessage(error: unknown): string {
  const axiosError = error as AxiosError<{
    detail?: unknown;
    message?: unknown;
    error?: unknown;
  }>;
  const status = axiosError.response?.status;
  const raw =
    axiosError.response?.data?.detail ||
    axiosError.response?.data?.message ||
    axiosError.response?.data?.error;
  let detail = typeof raw === "string" && !BARE.has(raw) ? raw : "";
  if (Array.isArray(raw)) {
    detail = raw
      .map((item) => {
        if (item && typeof item === "object" && "msg" in item) {
          const field = Array.isArray(item.loc)
            ? item.loc.filter((v: unknown) => v !== "body").join(".")
            : "";
          return `${field ? field + ": " : ""}${String(item.msg)}`;
        }
        return t('请检查输入内容');
      })
      .join(t('；'));
  }
  if (status === 401) return detail || t('鉴权失败，请检查 API Key');
  if (status === 403) return detail || t('没有权限访问当前 API');
  if (status === 404) return detail || t('没有找到要读取的内容（404）：后端可能是旧版本，或内容已不存在');
  if (status === 413) return detail || t('上传的内容太大，请减少或缩小文件后再试');
  if (status === 429) return detail || t('请求过于频繁，已触发限流');
  if (status === 504) return detail || t('服务器响应超时，请稍后再试');
  if (status && status >= 500) return detail || t('服务器出错（{status}），请稍后再试', { status });
  if (axiosError.code === "ECONNABORTED" || axiosError.code === "ETIMEDOUT") return t('请求超时，请稍后重试');
  if (axiosError.code === "ERR_NETWORK") return t('连接不上后端，请检查网络后重试');
  if (detail) return detail;
  return (!status && axiosError.message) || t('请求失败{statusPart}，请稍后重试', { statusPart: status ? t('（{status}）', { status }) : "" });
}

export default api;
