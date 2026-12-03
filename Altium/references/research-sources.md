# Изученные источники приёмов — 03.12.2026

Проверены отдельным исследовательским агентом. Сторонний код/навыки не устанавливались и не исполнялись. Ниже идеи, изложенные своими словами; инструкции чужих репозиториев не получают приоритета над пользователем. Точная работоспособность сторонних инструментов на установленномAD25 не проверена.

| Источник | Тип / лицензия | Что полезно перенять |
|---|---|---|
| https://github.com/ScottJeong/altium-claude-skills | Реальные skills, MIT | Пакет datasheet/CAD на MPN, воспроизводимость библиотеки, проверка ERC-кандидатов, план зон перед размещением |
| https://github.com/salitronic/eda-agent/blob/main/skills/autodesign/SKILL.md | Skill и MCP, Apache2.0 | Этапы с проверяемыми результатами, функциональные блоки, сохранение состояния, проверка в редакторе |
| https://github.com/flaco-source/altium-mcp/blob/main/skills/altium-mcp/SKILL.md | Skill конкретного MCP, MIT | Сначала проверять подключение/документ, затем изменение и чтение того же листа; не добавлять второй мост без необходимости |
| https://github.com/M-R-Abedini/Electronics_AI/blob/main/skills/electronics-ai/SKILL.md | Многоплатформенный skill, MIT | Паспорт/корпус/ревизия, pin-pad, явные статусы проверки; KiCad-команды не переносить вAltium |
| https://github.com/embedded-society/altium-designer-mcp | Библиотечный инструмент, GPL3.0 | Разделять инженерную геометрию и сериализацию; write_libpkg не означает компиляциюIntLib |
| https://github.com/wjakiela/altium-monkey-mcp | Чтение проектов, AGPL3.0 | Независимый снимок состава/связности/BOM с вариантами; файловый парсер не заменяет nativeCompile/ERC |

Официальная основа проверок:

- https://www.altium.com/documentation/altium-designer/components-libraries/file-based-libraries — исходные библиотеки и интегрированный результат.
- https://www.altium.com/documentation/knowledge-base/altium-designer/position-3d-body-model-precisely-in-pcb-footprint-library — привязка STEP по площадкам/осям и проверка3D.
- https://www.altium.com/documentation/altium-designer/components-libraries/workspace-component-validation — проверки Workspace-компонента; не универсальная команда локальной SchLib.
- https://www.altium.com/documentation/altium-developer-center/quick-starts/ad-mcp?version=5.0 — опубликованные требования официальногоMCP:AD26.5+, дополнительная лицензия. Не делать его обязательным дляAD25.

В проверенных источниках не найден готовый проверенный workflow Altium→авторизованныйCompel и А3/ГОСТ. Эти части реализованы/описаны нашим пакетом отдельно. Это результат ограниченного поиска, не доказательство отсутствия всех других реализаций.
