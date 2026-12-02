# office-admin.by – сайт (Hugo)

Статический сайт на Hugo: главная (услуги, процесс, FAQ, форма заявки), 12 страниц услуг и блог под SEO-контент. Деплой – GitHub Pages со своим доменом.

> **Контекст проекта, семантическое ядро, правила тональности и бэклог – в `AGENTS.md`** в корне репозитория. Перед правкой контента читать его.

---

## 1. Конфигурация

Контакты и гео правятся в **одном месте – `hugo.toml`**, блок `[params]`. Это единый источник правды, шаблоны берут значения оттуда.

| Параметр | Текущее значение |
|---|---|
| `businessName` | `Office-Admin` |
| `city` / `region` | `Минск` / `Беларусь` |
| `phoneDisplay` / `phoneHref` | `+375 (29) 640-57-19` / `375296405719` |
| `email` | `info@office-admin.by` |
| `showAddress` | `false` (офиса с приёмом нет) |
| `metrikaId` | `105088641` |

Telegram-ссылки собираются из номера телефона: `https://t.me/+{{ .Site.Params.phoneHref }}`. Отдельного параметра с ником нет – так задумано.

**Исключение из единого источника правды:** плавающий виджет связи в `layouts/partials/footer.html` – там номер прописан жёстко в ссылках `tel:`, Viber, WhatsApp и Telegram. При смене номера править и его.

### Настройки, важные для индексации

```toml
disableKinds = ["taxonomy", "term"]
enableGitInfo = true

[frontmatter]
  lastmod = [":git", "lastmod", "date", "publishDate"]
```

- `disableKinds` не даёт Hugo создавать страницы `/tags/*` и `/categories/`. Без этого в `sitemap.xml` попадали десятки пустых страниц с тонким контентом.
- `enableGitInfo` вместе с блоком `[frontmatter]` берёт `lastmod` из даты коммита, а не из поля `date`. Иначе переписанные страницы остаются в карте сайта с исходной датой, и поисковик не видит изменений. Требует `fetch-depth: 0` в workflow – в `deploy.yml` он уже стоит.

**В TOML порядок строк важен:** простые параметры должны идти до первой секции `[...]`, иначе попадут внутрь неё.

---

## 2. Локальный запуск

```bash
hugo server -D
# открой http://localhost:1313
```

## 3. Деплой

В `.github/workflows/` два workflow: `deploy.yml` (сборка и публикация на GitHub Pages, Hugo 0.150.0) и `build-check.yml` (проверка сборки, Hugo latest, при падении шлёт вебхук в n8n). Оба срабатывают на push в `main` – два запуска на коммит это штатно.

**Важно: `deploy.yml` закреплён на Hugo 0.150.0** – шаблоны, конфиг и скрипты должны оставаться совместимыми с этой версией. Проверять локально сборкой 0.150.0 (порядок – в `AGENTS.md`).

```bash
git add -A
git commit -m "описание правки"
git push
```

Файл `static/CNAME` содержит `office-admin.by` – домен подхватывается автоматически. Перед GitHub Pages стоит Cloudflare (Full Setup).

**Если правки не видны на живом сайте** – скорее всего кэш Cloudflare. Обход через query-параметры и заголовки `Cache-Control` не работает, помогает только **Purge Everything** (Caching → Configuration).

---

## 4. Форма обратной связи

Сейчас работает через **Web3Forms**: ключ зашит в `layouts/index.html` в поле `access_key`, заявки приходят на почту, указанную при получении ключа.

```html
<input type="hidden" name="access_key" value="...">
```

**Вариант на будущее – свой n8n → Telegram.** В `static/js/main.js` меняется одна строка:

```js
var ENDPOINT = "https://n8n.office-admin.by/webhook/zayavka";
```

n8n принимает JSON (`name`, `organization`, `phone`, `message`) и передаёт в ноду Telegram. Нужен публичный HTTPS-вебхук (через Cloudflare Tunnel) и заголовок `Access-Control-Allow-Origin: https://office-admin.by` в ответе.

---

## 5. SEO вне сайта

Вёрстка и разметка сделаны: semantic HTML, мета, Open Graph, JSON-LD `ProfessionalService`, `sitemap.xml`, `robots.txt`. Семантическое ядро собрано и разложено по страницам – см. `AGENTS.md`.

Что даёт отдачу за пределами сайта, по убыванию:

1. **Google Business Profile** и **Яндекс.Бизнес** – карточки компании с категорией «IT-услуги/системное администрирование», городом, телефоном и сайтом. Для локальной выдачи весомее, чем правки на самом сайте.
2. **Подтверждение сайта и sitemap:** Google Search Console (`sc-domain:office-admin.by`) и Яндекс.Вебмастер – оба подключены.
3. **Единый NAP** – название, телефон и город одинаково на сайте, в Google и Яндексе.
4. **Контент.** Блог наполняется автоматически: воркфлоу n8n «Content: office-admin» берёт тему из data table `content_topics`, генерирует статью и коммитит в `content/blog/` по вторникам.
5. **Отзывы** в карточках Google/Яндекс – просить у довольных клиентов. На сайте отзывы живут в `content/reviews/_index.md`, **выдумывать их нельзя**.

### Если новые страницы долго не появляются в поиске

1. Открыть `https://office-admin.by/sitemap.xml` и убедиться, что страница там есть, а `lastmod` у неё свежий.
2. В Search Console → Sitemaps отправить `https://office-admin.by/sitemap.xml` повторно – это заставляет Google перечитать карту.
3. Для самых важных страниц – URL Inspection → Request indexing (лимит порядка десятка URL в сутки).

---

## 6. Дизайн-система (редизайн 2026)

Брендовые токены – единственный источник правды: `static/css/style.css`, блок `:root`.

| Токен | Значение | Роль |
|---|---|---|
| `--ink` | `#1A1A1A` | основной текст |
| `--paper` | `#F4F1EA` | фон страницы |
| `--gray` | `#6B6B6B` | вторичный текст |
| `--accent` | `#FF6B00` | заливки, маркеры, декор |
| `--accent-text` | `#C2410C` | оранжевый текст и ссылки на бумаге |

Правила:

- Шрифты: **Onest** (заголовки) и **Inter** (текст), self-hosted woff2 в `static/fonts/` (кириллица + латиница, `font-display: swap`).
- `--accent` – только заливки, маркеры и декор. Оранжевый текст на бумаге – всегда `--accent-text`.
- Кнопки: оранжевая заливка `--accent` с текстом `--ink`. Белый текст на оранжевом запрещён.
- Никаких внешних запросов шрифтов и CDN (fonts.googleapis.com, gstatic и т.п.) – всё самохостинг.
- Никаких тёмных блоков, терминальной эстетики и моноширинных шрифтов в UI (mono остался только для `<code>/<pre>` в статьях).
- Файлы логотипа: `static/img/logo-mark.svg` (тёмный знак для светлого фона) и `static/img/logo-mark-light.svg` (светлый для тёмного), favicon-набор в `static/`.

### Проверки перед вливанием в main

Перед каждым merge в `main` запускать оба скрипта:

1. `scripts/check_seo.py` – сравнение SEO-полей, контактов, форм, метрики и head-тегов между сборками main и рабочей ветки.
2. `scripts/visual_check.py` – скриншоты и автоматические проверки (контраст, overflow, шрифты, внешние запросы) в трёх вьюпортах.

Деплой-сборка закреплена на Hugo 0.150.0 – перед вливанием проверить сборку этой версией (детали – в `AGENTS.md`).

---

## Структура

```
AGENTS.md                  обязательные правила + дизайн-система – читать первым
hugo.toml                  конфиг + контакты/гео (единый источник правды)
content/
  _index.md                главная
  <услуга>/_index.md       12 страниц услуг
  blog/                    статьи (часть генерируется автоматически)
  documents/, reviews/, privacy-policy/
data/services.yaml         карточки услуг на главной
layouts/                   шаблоны
static/                    css, js, fonts/ (self-hosted), img/ (логотип), robots.txt, favicon, CNAME, docs/, certificates/
scripts/                   check_seo.py и visual_check.py – проверки перед вливанием в main
.github/workflows/         автодеплой и проверка сборки
```

Чтобы добавить услугу – блок в `data/services.yaml` плюс папка в `content/`. Чтобы добавить статью – `.md` в `content/blog/`. Вёрстку трогать не нужно.
