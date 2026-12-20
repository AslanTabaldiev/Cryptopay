import { useState } from "react";
import { Link } from "react-router-dom";

import BackLink from "../components/BackLink.jsx";
import { GITHUB_URL, REPORT_BASE, useTestReport } from "../lib/testReport.js";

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

function Stat({ value, label, ok }) {
  return (
    <div className="card stat">
      <span className={`stat-value ${ok === false ? "bad" : ok ? "good" : ""}`}>{value}</span>
      <span className="muted small">{label}</span>
    </div>
  );
}

function Shot({ shot, alt }) {
  return (
    <a href={REPORT_BASE + shot.file} target="_blank" rel="noreferrer" className="shot-link">
      <img src={REPORT_BASE + shot.file} alt={alt || shot.caption} loading="lazy" />
    </a>
  );
}

function ScenarioViewer({ test }) {
  const [step, setStep] = useState(0);
  const shots = test.screenshots;
  if (!shots.length) return null;
  const go = (i) => setStep(Math.max(0, Math.min(shots.length - 1, i)));
  return (
    <section className="card viewer" aria-label="Главный сценарий по шагам">
      <div className="row-between viewer-head">
        <div>
          <h2 className="card-title tight">Главный сценарий: покупка в Кофейне</h2>
          <p className="muted small">
            {test.id} · корзина → счёт → оплата → подтверждения → вебхук → заказ оплачен · {test.duration} с
          </p>
        </div>
        <span className={`pill ${OUTCOME[test.outcome].cls}`}>{OUTCOME[test.outcome].label}</span>
      </div>
      <div className="viewer-body">
        <ol className="viewer-steps">
          {shots.map((s, i) => (
            <li key={s.file}>
              <button type="button" className={i === step ? "active" : ""} onClick={() => setStep(i)}>
                <span className="viewer-n">{i + 1}</span>
                <span>{s.caption}</span>
              </button>
            </li>
          ))}
        </ol>
        <figure className="viewer-shot">
          <Shot shot={shots[step]} alt={`Шаг ${step + 1}: ${shots[step].caption}`} />
          <figcaption>
            <button type="button" className="btn btn-secondary btn-sm" onClick={() => go(step - 1)} disabled={step === 0}>
              ‹ Назад
            </button>
            <span className="muted small">Шаг {step + 1} из {shots.length}</span>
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
      </div>
    </section>
  );
}

function TestRow({ test }) {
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
            <code>{test.file}::{test.name}</code>
          </p>
          {test.error && <div className="alert">{test.error}</div>}
          <div className="shots">
            {test.screenshots.map((s) => (
              <figure key={s.file}>
                <Shot shot={s} />
                <figcaption className="muted small">{s.caption}</figcaption>
              </figure>
            ))}
          </div>
        </div>
      </details>
    </li>
  );
}

export default function TestReport() {
  const { report, error } = useTestReport();

  if (error) {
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
        <Stat value={report.generated_at.split(" ")[0]} label="дата последнего прогона" />
      </div>
      <p className="muted small env-line">
        {e2e.environment.browser} · {e2e.environment.os} · Python {e2e.environment.python} · E2E за {e2e.duration} с ·
        {" "}{e2e.environment.base_url}
      </p>

      {main && <ScenarioViewer test={main} />}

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
              {g.tests.map((t) => <TestRow key={t.name + (t.param || "")} test={t} />)}
            </ul>
          </div>
        ))}
      </section>

      <section className="section-sm">
        <h2 className="card-title">Документы и код</h2>
        <div className="card doc-links">
          <a href={`${GITHUB_URL}/blob/main/docs/07-test-strategy.md`} target="_blank" rel="noreferrer">Стратегия тестирования ↗</a>
          <a href={`${GITHUB_URL}/blob/main/docs/08-test-cases.md`} target="_blank" rel="noreferrer">Тест-кейсы и матрица покрытия ↗</a>
          <a href={`${GITHUB_URL}/blob/main/docs/03-sequence.md`} target="_blank" rel="noreferrer">Диаграммы последовательности ↗</a>
          <a href={`${GITHUB_URL}/tree/main/e2e`} target="_blank" rel="noreferrer">Код тестов (e2e/) ↗</a>
          <a href={`${GITHUB_URL}/actions`} target="_blank" rel="noreferrer">Прогоны в GitHub Actions ↗</a>
        </div>
        <p className="muted small">
          Запустить самостоятельно: <code>cd e2e && ../backend/.venv/bin/python make_report.py</code>. Попробовать сценарий
          руками можно в <Link to="/shop">Кофейне</Link>.
        </p>
      </section>
    </div>
  );
}
