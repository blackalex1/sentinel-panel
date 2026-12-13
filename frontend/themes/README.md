# Темы и скины интерфейса (Sentinel UI Themes)

Эта папка позволяет создавать и переключать **любые дизайны панели** без изменения JS-логики в `panel/frontend/js/` и контрактов в `panel/frontend/facade/`.

Встроенная тема **`default`** также перенесена в `panel/frontend/themes/default/` (полный `theme.json`, `index.html`, `css/` и `components/*.html`) и служит эталоном и резервным слоем по умолчанию: если в вашей теме переопределён только один экран или один CSS-файл, все остальные страницы и модалки автоматически подтягиваются из `themes/default/`.

## Быстрый старт (3 шага)

1. **Создайте папку темы**, например `panel/frontend/themes/my-design/`:
   - `theme.json` — паспорт темы (`id`, `name`, `description`, `stylesheets`, `replaceDefaultStyles`)
   - `css/theme.css` — ваши стили
   - *(опционально)* `index.html` — собственная корневая оболочка
   - *(опционально)* `components/*.html` — собственные HTML-макеты страниц/модалок и `<template data-ui="...">` для списков

2. **Проставьте фасадные ключи `data-ui="..."` в новом HTML** (список ключей для каждого экрана смотрите в `panel/frontend/facade/sections/.../`):
   ```html
   <section data-ui="inbounds.root">
       <button data-ui="inbounds.addBtn">Создать</button>
       <input data-ui="inbounds.searchInput" type="text" />
       <select data-ui="inbounds.sortSelect">...</select>
       <div data-ui="inbounds.list"></div>

       <template data-ui="inbounds.cardTemplate">
           <article class="my-card">
               <h4 data-slot="remark"></h4>
               <span data-slot="protocol"></span>
               <span data-slot="port"></span>
               <input type="checkbox" data-action="toggle-inbound" />
               <button data-action="open-clients" data-slot="clientsCount"></button>
               <button data-action="edit-inbound">Редактировать</button>
               <button data-action="delete-inbound">Удалить</button>
           </article>
       </template>
   </section>
   ```

3. **Протестируйте дизайн вживую**:
   - Откройте в панели раздел **Настройки → Оформление** (новый дизайн появится в списке автоматически, при необходимости нажмите «Обновить список»)
   - Или откройте панель с параметром `?theme=my-design` (сбросить превью обратно: `?theme=default`)
   - Или сохраните тему постоянно через API (`ui_theme: "my-design"` в `/api/settings/update`)
   - Для проверки полноты контракта в консоли браузера выполните:
     ```js
     window.uiFacade.auditDom({ section: "inbounds" });
     ```

## Доступные `<template>` для списков
- `inbounds.cardTemplate` — карточки инбаундов (`remark`, `protocol`, `core`, `port`, `clientsCount`, `up`, `down`; actions: `toggle-inbound`, `open-clients`, `edit-inbound`, `delete-inbound`)
- `dashboard.clients.rowTemplate` — таблица/список клиентов на дашборде (`email`, `inbound`, `up`, `down`, `expiry`, html-slots: `status`, `limits`; actions: `open-inbound`, `links`, `edit`, `delete`)
- `clientsModal.rowTemplate` — список клиентов в модалке инбаунда (`email`, `blockReason`, `up`, `down`, `expiry`, html-slots: `status`, `limits`; actions: `toggle`, `chart`, `reset`, `links`, `edit`, `delete`)
- `routingTab.ruleRowTemplate` — правила маршрутизации (`order`, `remark`, `outbound`, html-slot: `conditions`; actions: `move-rule-up`, `move-rule-down`, `edit-rule`, `delete-rule`, `toggle-rule`)
- `routingTab.outboundRowTemplate` — аутбаунды (`remark`, `protocol`, `tag`, `address`, `backupTags`, `up`, `down`, html-slot: `backupBadge`; actions: `toggle-outbound`, `test-outbound`, `edit-outbound`, `delete-outbound`)
