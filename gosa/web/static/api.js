import { t } from "./i18n.js";

export const sessionChanges = typeof BroadcastChannel === "function" ? new BroadcastChannel("gosa-session") : null;

export async function api(path, method = "GET", data, signal) {
  const options = {
    method,
    credentials: "same-origin",
    signal,
  };
  if (method !== "GET") {
    options.headers = {
      "Content-Type": "application/json",
      "X-Exam-Editor": "1",
    };
    options.body = JSON.stringify(data ?? {});
  }
  const response = await fetch("/api/" + path, options);
  if (!response.ok) {
    let info = {};
    try {
      info = await response.json();
    } catch {}
    const error = Error(
      info.error ||
        t("Request failed ({status}).", { status: response.status }),
    );
    error.status = response.status;
    error.retryAfter = Number(response.headers.get("Retry-After"));
    throw error;
  }
  return response;
}
