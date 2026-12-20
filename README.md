# CryptoPay Gateway

Облачная платёжная система для криптовалюты. Учебный проект по курсу
**Advanced Software Engineering**.

Продавец создаёт счёт через REST API. Покупатель оплачивает его через
кошелёк **MetaMask** в тестовой сети **Ethereum Sepolia**. Сервер проверяет
платёж в блокчейне, отслеживает подтверждения и уведомляет продавца
вебхуком с подписью HMAC. Система **non-custodial**: она не касается
приватных ключей, а деньги идут напрямую от покупателя продавцу.

- **Демо:** https://cryptopay-lw6t.onrender.com
- **Документация API (Swagger):** https://cryptopay-lw6t.onrender.com/docs
- **Отчёт о тестировании (Selenium):** https://cryptopay-lw6t.onrender.com/tests — результаты прогона и главный сценарий по шагам со скриншотами
- **Пример реальной оплаты в Sepolia:** [0x6f9a…1006](https://sepolia.etherscan.io/tx/0x6f9adf40fafc6bff3a657912c85837bd55225cdc15b61cfa09a52b15c09b1006)

> Сервис на бесплатном тарифе Render: после 15 минут простоя первый запрос может идти 30–50 секунд.

## Что умеет

- **Счета и оплата через MetaMask:** проверка транзакции в блокчейне, ожидание подтверждений, защита от повторного использования транзакции.
- **Демо-магазин «Кофейня»** (`/shop`) — пример интеграции: корзина → счёт → оплата → заказ становится «Оплачен» только после вебхука с верной подписью HMAC.
- **Хронология платежа** на странице оплаты: каждое событие с точным временем, от «счёт создан» до «вебхук доставлен».
- **Уведомления в Telegram** продавцу об оплате, ошибке или истечении счёта (если настроен бот).
- **Переключатель API-ключа** в кабинете (учебный режим).

## Документация

| № | Документ | Содержание |
|---|---|---|
| 1 | [Требования](docs/01-requirements.md) | Акторы, диаграмма вариантов использования, функциональные и нефункциональные требования |
| 2 | [Контекст и контейнеры](docs/02-context.md) | Диаграммы C4 (контекст и контейнеры), выбор технологий |
| 3 | [Диаграммы последовательности](docs/03-sequence.md) | Создание счёта, оплата через MetaMask, подтверждение и уведомление магазина |
| 4 | [Диаграмма классов](docs/04-class.md) | Гексагональная архитектура: домен, порты, сервисы, адаптеры |
| 5 | [Диаграмма состояний](docs/05-state.md) | Жизненный цикл счёта |
| 6 | [SOLID](docs/06-solid.md) | Где применяется каждый принцип и какие паттерны использованы |
| 7 | [Стратегия тестирования](docs/07-test-strategy.md) | Уровни тестирования, подход к E2E с Selenium, окружение, критерии, риски |
| 8 | [Тест-кейсы](docs/08-test-cases.md) | 19 E2E тест-кейсов и матрица покрытия диаграмм последовательности |
| 9 | [Отчёт о тестировании](docs/09-test-report.md) | Результаты последнего прогона и скриншоты главного сценария по шагам |

Все диаграммы написаны на Mermaid, и GitHub отрисовывает их автоматически.
В VS Code для этого нужно расширение *Markdown Preview Mermaid Support*.

## Структура проекта

```
backend/app/            сервер на FastAPI, 12 файлов
  models.py             счёт Invoice, статусы, бизнес-ошибки
  blockchain.py         чтение сети Ethereum (интерфейс + JSON-RPC)
  database.py           хранение счетов (интерфейс + SQLAlchemy)
  notifications.py      уведомления: лог и вебхук
  payments.py           бизнес-логика: проверка платежей, счета
  watcher.py            фоновая проверка подтверждений
  api.py                REST API и переключатель API-ключа
  main.py               сборка всех частей и запуск
  config.py             настройки из переменных окружения
  shop.py               демо-магазин «Кофейня»: заказы и приём вебхука
  simulator.py          тестовый режим для E2E: симулятор блокчейна и «машина времени»
  test_runs.py          кнопка «Запустить тесты» на сайте (запуск workflow в GitHub Actions)
backend/tests/          модульные и API-тесты (58 штук) и заменители fakes.py
e2e/                    E2E-тесты на Selenium: Page Object, фейковый кошелёк, 21 тест
frontend/               сайт на React: главная, кабинет, страница оплаты
docs/                   требования и UML-диаграммы
Dockerfile              сборка сайта и API в один контейнер
render.yaml             Blueprint для Render (веб-сервис + PostgreSQL)
.github/workflows/      CI: тесты и сборка при каждом push
```

**С чего начать чтение кода:** `models.py` → `payments.py` → `api.py` → `main.py`.

## REST API

| Метод | Путь | Доступ | Описание |
|---|---|---|---|
| `GET` | `/health` | – | Проверка работоспособности |
| `GET` | `/api/config` | – | Сеть, chain id и адрес продавца |
| `POST` | `/api/invoices` | `X-API-Key`* | Создать счёт `{amount_eth, description, order_id?, ttl_minutes?}` |
| `GET` | `/api/invoices` | `X-API-Key`* | Список последних счетов |
| `GET` | `/api/invoices/{id}` | – | Публичные данные счёта (для страницы оплаты) |
| `GET` | `/api/invoices/{id}/events` | – | Хронология счёта |
| `GET` | `/api/shop/products` | – | Товары кофейни |
| `POST` | `/api/shop/orders` | – | Оформить заказ `{items: {latte: 2}}` — создаёт счёт |
| `GET` | `/api/shop/orders/{id}` | – | Заказ и его статус |
| `POST` | `/api/shop/webhook` | `X-Signature` | Приём вебхука магазином |
| `GET` | `/api/access` | – | Включена ли проверка ключа и сам ключ (учебный режим) |
| `POST` | `/api/access` | – | Переключатель `{required: true/false}` (учебный режим) |
| `POST` | `/api/invoices/{id}/transaction` | – | Передать хэш транзакции `{tx_hash}` |

\* Ключ нужен, только если включён переключатель «Проверка API-ключа» в кабинете (по умолчанию выключен). Проект учебный, поэтому ключ показан прямо в кабинете. По умолчанию это `cryptopay-demo-key`, его можно заменить переменной `MERCHANT_API_KEY`.

События вебхука: `invoice.paid`, `invoice.failed` и `invoice.expired`.
Заголовок `X-Signature` содержит `hex(HMAC_SHA256(WEBHOOK_SECRET, тело))`.

## Локальный запуск

Нужны Python 3.12+ и Node 20+.

```bash
# бэкенд
cd backend
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env          # укажите MERCHANT_ADDRESS
.venv/bin/uvicorn app.main:create_app --factory --reload
# → http://localhost:8000/docs
```

```bash
# фронтенд (во втором терминале)
cd frontend
npm install
npm run dev
# → http://localhost:5173
```

```bash
# модульные и API-тесты
cd backend && .venv/bin/python -m pytest -q
```

### E2E-тесты (Selenium)

Тесты открывают сайт в Chrome и проходят сценарии диаграмм последовательности
целиком: корзина → оплата → подтверждения → вебхук → заказ оплачен. Сервер они
поднимают сами в тестовом режиме: вместо MetaMask в браузере фейковый кошелёк
(стандарт EIP-1193), вместо Sepolia — симулятор блокчейна. Подробности — в
[стратегии тестирования](docs/07-test-strategy.md).

Нужен Google Chrome. Драйвер Selenium скачает сам.

```bash
cd frontend && npm run build                                   # тесты используют собранный сайт
cd ../backend && .venv/bin/pip install -r ../e2e/requirements.txt
cd ../e2e && ../backend/.venv/bin/python -m pytest             # 21 тест, ≈ 40 секунд
E2E_HEADLESS=0 ../backend/.venv/bin/python -m pytest -k tc08   # смотреть главный сценарий в окне
E2E_BASE_URL=https://cryptopay-lw6t.onrender.com ../backend/.venv/bin/python -m pytest   # smoke против Render
```

При падении скриншот и лог сервера сохраняются в `e2e/artifacts/`.

**Отчёт для сайта.** Скрипт прогоняет все тесты, делает скриншоты шагов и обновляет
страницу [/tests](https://cryptopay-lw6t.onrender.com/tests) и файл
[docs/09-test-report.md](docs/09-test-report.md). После него остаётся закоммитить и запушить.

```bash
cd e2e && ../backend/.venv/bin/python make_report.py
```

Скрипт пишет результаты, скриншоты шагов и видео главного сценария (TC-08) в
`frontend/public/test-report/`. Видео записывается через протокол DevTools
(`e2e/recorder.py`), ffmpeg ставится вместе с пакетом `imageio-ffmpeg`.

### Запуск тестов с сайта

На странице `/tests` есть кнопка **«Запустить тесты»**. Она запускает workflow
[`test-report.yml`](.github/workflows/test-report.yml) в GitHub Actions: тот прогоняет все
тесты, публикует отчёт в ветку `test-report`, и страница сама показывает новый результат
через 3–4 минуты. Ветка `main` при этом не меняется, Render ничего не передеплоивает.

Чтобы кнопка работала, серверу нужен токен GitHub (без него страница показывает последний
прогон, но не запускает новый):

1. GitHub → Settings → Developer settings → **Fine-grained tokens** → Generate new token.
2. Repository access: только этот репозиторий. Permissions → Repository → **Actions: Read and write**.
3. Render → сервис `cryptopay` → Environment → добавить `GITHUB_TOKEN` со значением токена.

Запускать можно не чаще раза в 5 минут (`TEST_RUN_COOLDOWN_MINUTES`) и только когда
предыдущий прогон закончился. Без кнопки workflow можно запустить вручную: вкладка Actions →
Test report → Run workflow.

Если выполнить `npm run build` во `frontend`, бэкенд сам отдаёт собранный сайт
на http://localhost:8000. Так же он работает и на Render.

## Настройка кошелька (MetaMask + Sepolia)

1. Установите расширение [MetaMask](https://metamask.io/download/) (только с официального сайта) и создайте кошелёк **только для тестов**.
2. Нажмите на выбор сети → включите **Show test networks** → выберите **Sepolia** (не Linea/Unichain Sepolia).
3. Создайте два аккаунта (**Add account**): **Магазин** (его адрес нужно указать в `MERCHANT_ADDRESS`) и **Покупатель**.
4. Получите бесплатные Sepolia ETH на адрес покупателя через faucet, например Google Cloud Web3 Faucet.
5. Никому не передавайте seed-фразу и приватный ключ. Шлюзу нужен только публичный адрес продавца.

## Уведомления в Telegram (необязательно)

1. Напишите в Telegram боту **@BotFather** команду `/newbot`, придумайте имя. Он пришлёт **токен** вида `123456:ABC…`.
2. Откройте своего нового бота и нажмите **Start** (напишите ему что угодно).
3. Откройте в браузере `https://api.telegram.org/bot<ТОКЕН>/getUpdates` — найдите `"chat":{"id":…}`. Это ваш **chat_id**.
4. Укажите `TELEGRAM_BOT_TOKEN` и `TELEGRAM_CHAT_ID` в `backend/.env` (локально) или во вкладке **Environment** на Render.

Токен — секрет: не публикуйте его и не коммитьте в репозиторий.

## Деплой на Render

1. **GitHub.** Загрузите репозиторий. Он может быть приватным: Render умеет деплоить приватные репозитории.
2. **Render → New → Blueprint.** Выберите репозиторий, и Render прочитает `render.yaml`. Он создаст:
   - веб-сервис `cryptopay` (Docker: сайт + API);
   - бесплатную базу PostgreSQL `cryptopay-db`. Строка подключения подставится в `DATABASE_URL` автоматически.
3. Во время создания укажите `MERCHANT_ADDRESS` (публичный адрес из MetaMask) и, если нужно, `WEBHOOK_URL`.
4. API-ключ настраивать не нужно: проверка по умолчанию выключена, а включается переключателем в кабинете.
5. Сайт будет доступен по адресу вида `https://cryptopay-xxxx.onrender.com`, Swagger — по адресу `/docs`.
6. Необязательно: чтобы бесплатный сервис не засыпал, настройте UptimeRobot на запрос `https://…onrender.com/health` каждые 10 минут.

> Бесплатная база PostgreSQL на Render работает 30 дней. Для защиты проекта этого хватает, а потом базу можно пересоздать в один клик.

## CI/CD

```mermaid
flowchart LR
    Dev([git push в main]) --> GH[GitHub Actions<br/>тесты бэкенда + сборка фронтенда<br/>+ E2E на Selenium]
    GH -- проверки прошли --> Render[Render<br/>сборка Docker-образа и деплой]
    GH -- ошибка --> Stop[деплоя нет,<br/>работает прежняя версия]
```

- **CI** (`.github/workflows/ci.yml`): при каждом push и pull request запускаются тесты (`pytest`), сборка React и E2E-тесты Selenium в headless Chrome.
- **CD** (`render.yaml`, `autoDeployTrigger: checksPass`): Render автоматически деплоит ветку `main`, но только после успешного CI.

## Сценарий демонстрации

1. Откройте **Кофейню**, положите в корзину латте и круассан, нажмите **Оплатить криптовалютой**. (Или на главной — **Попробовать оплату**.)
2. Нажмите **Подключить MetaMask**, затем **Оплатить** и подтвердите транзакцию в MetaMask.
3. Следите за статусом: *Ожидает оплаты → Подтверждается (1 из 2, 2 из 2) → Оплачен*.
4. Покажите **хронологию платежа** под карточкой оплаты, нажмите **Вернуться в магазин** — заказ «Оплачен», вебхук получен, подпись проверена. Если настроен бот — сообщение в Telegram.
5. Покажите транзакцию в Sepolia Etherscan (кнопка на странице после оплаты) и, если он настроен, вебхук на webhook.site.
6. Граничные случаи: дайте счёту истечь или попробуйте использовать тот же хэш транзакции для второго счёта (ответ 409).
