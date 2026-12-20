// Отчёт о прогоне автотестов для страницы /tests и главной.
//
// Откуда берётся отчёт:
//   1. последний прогон в GitHub Actions — workflow test-report.yml кладёт его в ветку test-report,
//      сервер сообщает адрес через /api/test-runs (report_url);
//   2. если такого нет — отчёт, собранный локально скриптом e2e/make_report.py и лежащий рядом
//      с сайтом в /test-report/.
import { useCallback, useEffect, useState } from "react";

import { BASE_URL } from "./api.js";

export const BUNDLED_BASE = "/test-report/";
export const GITHUB_URL = "https://github.com/AslanTabaldiev/Cryptopay";
const POLL_MS = 5000;

async function getJson(url) {
  const response = await fetch(url, { cache: "no-store" });
  if (!response.ok) throw new Error(String(response.status));
  return response.json();
}

async function loadReport(liveBase) {
  if (liveBase) {
    try {
      return { report: await getJson(`${liveBase}results.json`), base: liveBase };
    } catch {
      // ветка с отчётом недоступна — показываем встроенный
    }
  }
  return { report: await getJson(`${BUNDLED_BASE}results.json`), base: BUNDLED_BASE };
}

/** watch — опрашивать сервер, пока прогон идёт, и подгрузить новый отчёт, когда он закончится. */
export function useTestReport({ watch = false } = {}) {
  const [runs, setRuns] = useState(undefined); // undefined — ещё не знаем, null — API недоступен
  const [state, setState] = useState({ report: null, base: BUNDLED_BASE, error: "" });
  const [starting, setStarting] = useState(false);
  const [startError, setStartError] = useState("");

  const refresh = useCallback(
    () =>
      getJson(`${BASE_URL}/api/test-runs`)
        .catch(() => null)
        .then(setRuns),
    [],
  );
  useEffect(() => {
    refresh();
  }, [refresh]);

  const active = Boolean(runs?.run?.active);
  useEffect(() => {
    if (!watch || !active) return undefined;
    const timer = setInterval(refresh, POLL_MS);
    return () => clearInterval(timer);
  }, [watch, active, refresh]);

  const liveBase = runs === undefined ? undefined : runs?.report_url || "";
  useEffect(() => {
    if (liveBase === undefined) return undefined;
    let alive = true;
    loadReport(liveBase)
      .then((loaded) => alive && setState({ ...loaded, error: "" }))
      .catch(
        () =>
          alive &&
          setState((s) => ({ ...s, error: "Отчёт ещё не опубликован. Запустите e2e/make_report.py и задеплойте сайт." })),
      );
    return () => {
      alive = false;
    };
  }, [liveBase]);

  async function start() {
    setStarting(true);
    setStartError("");
    try {
      const response = await fetch(`${BASE_URL}/api/test-runs`, { method: "POST" });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(data.detail || `Ошибка запуска (${response.status})`);
      setRuns(data);
    } catch (e) {
      setStartError(e instanceof TypeError ? "Сервер недоступен. Попробуйте через несколько секунд." : e.message);
    } finally {
      setStarting(false);
    }
  }

  return { ...state, runs, start, starting, startError };
}

/** Дата прогона: из ISO-времени в часовом поясе посетителя, для старых отчётов — как записано. */
export function runDate(report, withTime = false) {
  if (!report.generated_at_iso) return withTime ? report.generated_at : report.generated_at.split(" ")[0];
  const date = new Date(report.generated_at_iso);
  const day = date.toLocaleDateString("ru-RU");
  return withTime ? `${day} ${date.toLocaleTimeString("ru-RU", { hour: "2-digit", minute: "2-digit" })}` : day;
}

/** Секунды с момента since (ISO), обновляется раз в секунду; null — не считать. */
export function useSecondsSince(since) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (!since) return undefined;
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, [since]);
  return since ? Math.round((now - new Date(since).getTime()) / 1000) : null;
}
