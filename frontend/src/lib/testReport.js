// Отчёт о последнем прогоне автотестов: создаётся скриптом e2e/make_report.py
// и лежит рядом с сайтом в /test-report/results.json.
import { useEffect, useState } from "react";

export const REPORT_BASE = "/test-report/";
export const GITHUB_URL = "https://github.com/AslanTabaldiev/Cryptopay";

export function useTestReport() {
  const [report, setReport] = useState(null);
  const [error, setError] = useState("");
  useEffect(() => {
    let alive = true;
    fetch(`${REPORT_BASE}results.json`, { cache: "no-store" })
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error(String(r.status)))))
      .then((data) => alive && setReport(data))
      .catch(() => alive && setError("Отчёт ещё не опубликован. Запустите e2e/make_report.py и задеплойте сайт."));
    return () => {
      alive = false;
    };
  }, []);
  return { report, error };
}
