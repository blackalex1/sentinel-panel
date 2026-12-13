# Папка `facade/` — модульный UI-контракт фронтенда Sentinel Panel

В этой папке хранится полное описание всех элементов интерфейса панели, разделённое строго по экранам и модалкам — без единых монолитов.

## Структура

- [index.js](index.js) — единая точка входа (`ui`, `UI_REGISTRY`, `UI_SECTIONS`, `UI_FIELDS`, `UI_PRIMITIVES`, `UI_PATTERNS`).
- [primitives.js](primitives.js) — стандарты форматов кнопок (`BUTTON_VARIANTS`, `BUTTON_SIZES`), полей (`FIELD_CONTROLS`), состояний (`STATE_TONES`) и общая фабрика `createCoreFacadeSchema`.
- [runtime.js](runtime.js) — движок фасада (`el`, `all`, `getValue`, `setValue`, `setState`, `openModal`, `closeModal`, `on`, `bindActions`, `readGroup`, `fillGroup`, `renderList`, `applyContract`, `getPrimitivesSummary`, `auditDom`).
- `sections/` — модульные каталоги по доменам и окнам:
  - `shell/`: `loading.js`, `login.js`, `navigation.js`
  - `dashboard/`: `dashboard.js`, `traffic_modal.js`
  - `inbounds/`: `inbounds.js`, `inbound_modal.js`, `clients_modal.js`, `client_modal.js`, `links_modal.js`
  - `cores/`: `xray.js`, `hysteria.js`, `singbox.js`, `json_modal.js`
  - `routing/`: `routing.js`, `rule_modal.js`, `preset_modal.js`, `outbound_modal.js`
  - `settings/`: `nav.js`, `security.js`, `network.js`, `telegram.js`, `system.js`, `backups.js`, `logs.js`, `update.js`

## Проверка в консоли

```js
console.log(window.uiFacade.getPrimitivesSummary());
console.table(window.uiFacade.auditDom().missing);
```
