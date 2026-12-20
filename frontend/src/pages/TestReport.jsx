import { useRef, useState } from "react";
import { Link } from "react-router-dom";

import BackLink from "../components/BackLink.jsx";
import { GITHUB_URL, runDate, useSecondsSince, useTestReport } from "../lib/testReport.js";

const TYPICAL_RUN_SECONDS = 240;

const OUTCOME = {
  passed: { label: "Пройден", cls: "pill-paid" },
  failed: { label: "Упал", cls: "pill-failed" },
  skipped: { label: "Пропущен", cls: "pill-expired" },
};

const APPROACH = [
  {
    title: "Настоящий браузер",
    text: "Selenium открывает сайт в Chrome и нажимает те же кнопки, что и покупатель или продавец.",
  },
  {
    title: "Фейковый кошелёк вместо MetaMask",
    text: "Selenium не может нажимать кнопки внутри расширения, поэтому в страницу подставляется кошелёк по тому же стандарту EIP-1193.",
  },
  {
    title: "Симулятор блокчейна",
    text: "Сервер в тестовом режиме работает с блокчейном в памяти: блок каждые 1.5 с. Бизнес-логика проверки платежа та же, что в продакшене.",
  },
];

const clock = (seconds) => `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;

function Stat({ value, label, ok }) {
  return (
    <div className="card stat">
      <span className={`stat-value ${ok === false ? "bad" : ok ? "good" : ""}`}>{value}</span>
      <span className="muted small">{label}</span>
    </div>
  );
}

function Shot({ shot, base, alt }) {
  return (
    <a href={base + shot.file} target="_blank" rel="noreferrer" className="shot-link">
      <img src={base + shot.file} alt={alt || shot.caption} loading="lazy" />
    </a>
  );
}

function ExternalLink({ href, children }) {
  return (
    <a href={href} target="_blank" rel="noreferrer">
      {children}
    </a>
  );
}

/** Кнопка «Запустить тесты» и ход прогона в GitHub Actions. */
function RunPanel({ report, runs, start, starting, startError }) {
  const run = runs?.run;
  const active = Boolean(run?.active);
  const elapsed = Math.max(0, useSecondsSince(active ? run.created_at : null) ?? 0);
  const untilNext = -(useSecondsSince(runs?.next_start_at) ?? 0);
  if (!runs?.enabled) return null;

  const cooldown = !active && untilNext > 0;
  const { e2e, backend } = report;
  return (
    <section className="card run-panel" aria-live="polite">
      <div className="run-info">
        {active ? (
          <>
            <h2 className="card-title tight">
              <span className="dot-pulse" aria-hidden="true" />
              Тесты идут в GitHub Actions
            </h2>
            <p className="muted small">
              Сервер GitHub собирает сайт и прогоняет {backend.total} модульных и {e2e.total} E2E-тестов в Chrome, Selenium
              записывает видео. Обычно это 3–4 минуты, отчёт на странице обновится сам.
            </p>
            <div className="progress">
              <div style={{ width: `${Math.min(95, (elapsed / TYPICAL_RUN_SECONDS) * 100)}%` }} />
            </div>
            <p className="muted small">
              {run.status === "queued" ? "В очереди" : "Идёт прогон"}
              {run.url ? ` #${run.number}` : ""} · прошло {clock(elapsed)}
              {run.url && (
                <>
                  {" · "}
                  <ExternalLink href={run.url}>смотреть лог ↗</ExternalLink>
                </>
              )}
            </p>
          </>
        ) : (
          <>
            <h2 className="card-title tight">Запустите тесты сами</h2>
            <p className="muted small">
              Кнопка запускает все тесты на сервере GitHub Actions. Через 3–4 минуты здесь появится новый отчёт со
              скриншотами и видео.
              {run && (
                <>
                  {" "}
                  Последний прогон #{run.number}
                  {run.conclusion === "success" ? " прошёл успешно" : run.conclusion ? " завершился с ошибками" : ""}
                  {run.url && (
                    <>
                      {" · "}
                      <ExternalLink href={run.url}>лог ↗</ExternalLink>
                    </>
                  )}
                </>
              )}
            </p>
            {!runs.can_start && <p className="muted small">На этом сервере запуск выключен: не задан GITHUB_TOKEN.</p>}
          </>
        )}
        {startError && <div className="alert">{startError}</div>}
      </div>
      {runs.can_start && !active && (
        <button type="button" className="btn btn-primary run-btn" onClick={start} disabled={starting || cooldown}>
          {starting ? "Запускаем…" : cooldown ? `Можно через ${clock(untilNext)}` : "▶ Запустить тесты"}
        </button>
      )}
    </section>
  );
}

/** Главный сценарий: видео прогона с шагами (шаг подсвечивается по ходу видео) или скриншоты по шагам. */
function ScenarioViewer({ test, base }) {
  const video = test.video?.file ? test.video : null;
  const [mode, setMode] = useState(video ? "video" : "shots");
  const [step, setStep] = useState(0);
  const player = useRef(null);
  const shots = test.screenshots;
  if (!shots.length) return null;
  const timed = video && shots.every((s) => typeof s.t === "number");
  const go = (i) => setStep(Math.max(0, Math.min(shots.length - 1, i)));

  function pick(i) {
    setStep(i);
    if (mode === "video" && timed && player.current) {
      player.current.currentTime = shots[i].t;
      player.current.play().catch(() => {});
    }
  }

  function syncStep() {
    if (!timed) return;
    const t = player.current.currentTime;
    let current = 0;
    shots.forEach((s, i) => {
      if (s.t <= t + 0.05) current = i;
    });
    setStep(current);
  }

  return (
    <section className="card viewer" aria-label="Главный сценарий по шагам">
      <div className="row-between viewer-head">
        <div>
          <h2 className="card-title tight">Главный сценарий: покупка в Кофейне</h2>
          <p className="muted small">
            {test.id} · корзина → счёт → оплата → подтверждения → вебхук → заказ оплачен · {test.duration} с
          </p>
        </div>
        <div className="viewer-tools">
          {video && (
            <div className="seg" role="tablist" aria-label="Видео или скриншоты">
              <button type="button" role="tab" aria-selected={mode === "video"} onClick={() => setMode("video")}>
                Видео
              </button>
              <button type="button" role="tab" aria-selected={mode === "shots"} onClick={() => setMode("shots")}>
                Скриншоты
              </button>
            </div>
          )}
          <span className={`pill ${OUTCOME[test.outcome].cls}`}>{OUTCOME[test.outcome].label}</span>
        </div>
      </div>
      <div className="viewer-body">
        <ol className="viewer-steps">
          {shots.map((s, i) => (
            <li key={s.file}>
              <button type="button" className={i === step ? "active" : ""} onClick={() => pick(i)}>
                <span className="viewer-n">{i + 1}</span>
                <span>{s.caption}</span>
              </button>
            </li>
          ))}
        </ol>
        {mode === "video" ? (
          <figure className="viewer-shot">
            <video
              ref={player}
              className="viewer-video"
              src={base + video.file}
              poster={base + shots[0].file}
              controls
              muted
              autoPlay
              playsInline
              preload="metadata"
              onTimeUpdate={syncStep}
            />
            <figcaption>
              <span className="muted small">
                Запись прогона: браузером управляет Selenium, на каждом шаге пауза около секунды. Нажмите на шаг, чтобы
                перемотать к нему.
              </span>
            </figcaption>
          </figure>
        ) : (
          <figure className="viewer-shot">
            <Shot shot={shots[step]} base={base} alt={`Шаг ${step + 1}: ${shots[step].caption}`} />
            <figcaption>
              <button type="button" className="btn btn-secondary btn-sm" onClick={() => go(step - 1)} disabled={step === 0}>
                ‹ Назад
              </button>
              <span className="muted small">
                Шаг {step + 1} из {shots.length}
              </span>
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                onClick={() => go(step + 1)}
                disabled={step === shots.length - 1}
              >
                Далее ›
              </button>
            </figcaption>
          </figure>
        )}
      </div>
    </section>
  );
}

function TestRow({ test, base }) {
  const outcome = OUTCOME[test.outcome];
  return (
    <li className="test-row">
      <details>
        <summary>
          <span className="mono test-id">{test.id}</span>
          <span className="test-title">
            {test.title}
            {test.param && <span className="muted small"> · {test.param}</span>}
          </span>
          <span className="muted small mono">{test.duration} с</span>
          <span className={`pill ${outcome.cls}`}>{outcome.label}</span>
        </summary>
        <div className="test-detail">
          <p className="muted small">
            <code>
              {test.file}::{test.name}
            </code>
          </p>
          {test.error && <div className="alert">{test.error}</div>}
          <div className="shots">
            {test.screenshots.map((s) => (
              <figure key={s.file}>
                <Shot shot={s} base={base} />
                <figcaption className="muted small">{s.caption}</figcaption>
              </figure>
            ))}
          </div>
        </div>
      </details>
    </li>
  );
}

function RunSource({ report }) {
  const { run, e2e } = report;
  const env = e2e.environment;
  return (
    <p className="muted small env-line">
      {run?.where === "GitHub Actions" ? (
        <>
          Прогон{run.number ? ` #${run.number}` : ""} в{" "}
          {run.url ? <ExternalLink href={run.url}>GitHub Actions ↗</ExternalLink> : "GitHub Actions"} ({run.trigger})
        </>
      ) : (
        "Локальный прогон"
      )}
      {" · "}
      {runDate(report, true)} · {env.browser} · {env.os} · Python {env.python} · E2E за {e2e.duration} с
    </p>
  );
}

export default function TestReport() {
  const { report, base, error, runs, start, starting, startError } = useTestReport({ watch: true });

  if (error && !report) {
    return (
      <div className="page narrow">
        <BackLink fallback="/" label="На главную" />
        <div className="alert">{error}</div>
      </div>
    );
  }
  if (!report) return <div className="page narrow muted">Загружаем отчёт…</div>;

  const { e2e, backend } = report;
  const main = e2e.tests.find((t) => t.id === "TC-08");
  const groups = [];
  for (const t of e2e.tests) {
    const last = groups[groups.length - 1];
    if (last && last.name === t.group) last.tests.push(t);
    else groups.push({ name: t.group, tests: [t] });
  }
  const caseCount = new Set(e2e.tests.map((t) => t.id)).size;

  return (
    <div className="page">
      <BackLink fallback="/" label="На главную" />
      <div className="page-head">
        <p className="eyebrow left">Качество · Selenium</p>
        <h1 className="title">Отчёт о тестировании</h1>
        <p className="subtitle">
          Автотесты проходят сценарии диаграмм последовательности в настоящем браузере: продавец создаёт счёт, покупатель
          платит, сервер ждёт подтверждений и сообщает магазину.
        </p>
      </div>

      <div className="stats">
        <Stat value={`${e2e.passed}/${e2e.total}`} label="E2E-тестов на Selenium прошли" ok={e2e.failed === 0} />
        <Stat value={`${backend.passed}/${backend.total}`} label="модульных и API-тестов прошли" ok={backend.failed === 0} />
        <Stat value={caseCount} label="тест-кейсов по диаграммам 3.1–3.3" />
        <Stat value={runDate(report)} label="дата последнего прогона" />
      </div>
      <RunSource report={report} />

      <RunPanel report={report} runs={runs} start={start} starting={starting} startError={startError} />

      {main && <ScenarioViewer key={base + report.generated_at} test={main} base={base} />}

      <section className="section-sm">
        <h2 className="card-title">Как тестируется оплата без MetaMask</h2>
        <div className="steps">
          {APPROACH.map((a, i) => (
            <div className="card step" key={a.title}>
              <span className="step-n">{i + 1}</span>
              <h3>{a.title}</h3>
              <p>{a.text}</p>
            </div>
          ))}
        </div>
      </section>

      <section className="section-sm">
        <h2 className="card-title">Все тест-кейсы</h2>
        <p className="muted small">Нажмите на строку, чтобы увидеть скриншоты, сделанные во время прогона.</p>
        {groups.map((g) => (
          <div key={g.name} className="test-group">
            <h3>{g.name}</h3>
            <ul className="card test-list">
              {g.tests.map((t) => (
                <TestRow key={t.name + (t.param || "")} test={t} base={base} />
              ))}
            </ul>
          </div>
        ))}
      </section>

      <section className="section-sm">
        <h2 className="card-title">Документы и код</h2>
        <div className="card doc-links">
          <ExternalLink href={`${GITHUB_URL}/blob/main/docs/07-test-strategy.md`}>Стратегия тестирования ↗</ExternalLink>
          <ExternalLink href={`${GITHUB_URL}/blob/main/docs/08-test-cases.md`}>Тест-кейсы и матрица покрытия ↗</ExternalLink>
          <ExternalLink href={`${GITHUB_URL}/blob/main/docs/03-sequence.md`}>Диаграммы последовательности ↗</ExternalLink>
          <ExternalLink href={`${GITHUB_URL}/tree/main/e2e`}>Код тестов (e2e/) ↗</ExternalLink>
          <ExternalLink href={`${GITHUB_URL}/actions/workflows/test-report.yml`}>Прогоны в GitHub Actions ↗</ExternalLink>
        </div>
        <p className="muted small">
          Запустить на своём компьютере: <code>cd e2e && ../backend/.venv/bin/python make_report.py</code>. Попробовать
          сценарий руками можно в <Link to="/shop">Кофейне</Link>.
        </p>
      </section>
    </div>
  );
}
