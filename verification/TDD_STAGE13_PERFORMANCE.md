# TDD этапа 13: измеренное узкое место таблицы

Дата: 24.11.2026. Требование: НФТ-03, отзывчивость поиска/фильтров/сортировки с обновлением отображаемого результата на 10 000 книгах.

## Исходное состояние и фактическое воспроизведение

Дополнительный native GUI-стенд существующего приложения запущен без coverage командой:

```powershell
.venv\Scripts\python.exe -X utf8 verification/stage13_performance.py
```

Первый завершённый сценарий `search-title-common` (2222 найденные строки) занял **4.501967, 4.561887, 4.966183, 4.491351, 5.092304, 5.693300 секунды**. После этого собственный процесс остановлен для исправления уже подтверждённого дефекта; исходный прогон из 25 сценариев не объявляется завершённым. Сохранены [сырой stdout](S13-performance-initial.txt) и [частичный JSON](S13-performance-initial.json). Частичный JSON честно восстановлен из stdout и содержит только действительно завершённый первый сценарий.

Просмотр `BookTableModel.data` выявил конкретную лишнюю работу: кортеж всех семи значений вычислял `display_added_at` даже при запросе названия, автора, года, жанра, статуса и оценки. Стандартный `QHeaderView.ResizeToContents` запрашивает множество ячеек; повторные преобразования системного часового пояса увеличивали задержку.

## S13P-01 RED

До изменения приложения добавлен тест `tests/test_table.py::test_other_columns_do_not_convert_date_during_layout`. Он запрашивает все шесть недатовых колонок, проверяет их значения и отсутствие вызовов преобразования даты, затем запрашивает дату и ожидает ровно один вызов.

```powershell
.venv\Scripts\python.exe -X utf8 -m pytest tests/test_table.py::test_other_columns_do_not_convert_date_during_layout -q
```

Фактический результат: **1 failed in 0.77s**, код **1**. Проверка `calls == []` упала: при шести недатовых колонках получено шесть вызовов `display_added_at`. [Полный вывод RED](S13P-01-RED.txt).

## Минимальная реализация

В `mylibrary/table.py` кортеж содержит шесть обычных значений. `display_added_at(book.added_at)` вычисляется условным выражением только при `index.column() == 6`. Кеши, новые зависимости, изменение поведения сортировки, формат даты и пользовательские функции не добавлены.

## S13P-01 GREEN

```powershell
.venv\Scripts\python.exe -X utf8 -m pytest tests/test_table.py tests/test_main_window.py tests/test_performance_fixture.py --cov=mylibrary.table --cov-branch --cov-report=term-missing --cov-fail-under=100 -q
```

Фактический результат: **45 passed in 4.30s**, код **0**, `mylibrary/table.py` — **100% строк и ветвей** (50 statements, 10 branches, 0 missing/partial). Включены новый тест и связанные проверки отображения/главного окна/стенда. [Полный вывод GREEN](S13P-01-GREEN.txt).

## Второй фактический замер и профиль

Повтор первого сценария после S13P-01: **1.961986, 1.918467, 1.896634, 2.014920, 1.995635, 2.286940 секунды**. Улучшение подтвердилось, но предел ещё превышен. После трёх завершённых сценариев второй процесс также остановлен для следующего узкого исправления; [stdout](S13-performance-after-lazy.txt), [промежуточный JSON](S13-performance-after-lazy.json), `completed: false`.

Никакие два замера одновременно не работали: перед следующей правкой подтверждены только рабочий Python PID18104 и его venv-wrapper PID14804; исходный PID2240 уже отсутствовал. Для второго прерванного запуска сохранены результаты редкого поиска (11 строк, 0.446075–0.509061 с) и пустого поиска (0 строк, 0.350680–0.370217 с).

Для локализации затрат после остановки выполнен отдельный микрозамер:

```powershell
.venv\Scripts\python.exe -X utf8 -c "from PySide6.QtCore import QTimeZone; from mylibrary.metadata import display_added_at; from datetime import datetime,timezone; from time import perf_counter; moment=datetime(2026,1,1,tzinfo=timezone.utc); start=perf_counter(); [display_added_at(moment) for _ in range(1000)]; print('1000 display_added_at with systemTimeZone each call:',perf_counter()-start); zone=QTimeZone.systemTimeZone(); start=perf_counter(); [display_added_at(moment,zone) for _ in range(1000)]; print('1000 display_added_at with one explicit zone:',perf_counter()-start)"
```

Код **0**. 1000 преобразований с повторным получением системного пояса — **0.27541040000505745 с**, с одним переданным `QTimeZone` — **0.012428299989551306 с**. [Фактический вывод](S13P-date-profile.txt). Это локализация затрат, не замена полного GUI-замера.

## S13P-02 RED

До следующего изменения приложения добавлен тест `tests/test_table.py::test_model_reads_timezone_once_per_refresh_and_preserves_historical_dst`. Он проверяет два чтения трёх дат (лето 2010, зима 2026 и переход DST 29.03.2026) в `Europe/Berlin`, единственное получение системного пояса на обновление модели, а затем смену пояса на UTC+3 и повторное обновление. Сами даты не кешируются.

```powershell
.venv\Scripts\python.exe -X utf8 -m pytest tests/test_table.py::test_model_reads_timezone_once_per_refresh_and_preserves_historical_dst -q
```

Фактический результат: **1 failed in 0.85s**, код **1**: `len(calls) == 1` упало с фактическим значением **6**. Все проверенные исторические даты до этой проверки совпали; падение точно выявило повторное получение системного пояса. [Полный вывод RED](S13P-02-RED.txt).

## Минимальная реализация S13P-02

`BookTableModel.__init__` и `set_books` получают `QTimeZone.systemTimeZone()` один раз в `_display_zone`. Колонка даты передаёт этот объект в существующий `display_added_at`, который сохраняет правила часового пояса именно для даты записи. При следующем обновлении модели пояс читается заново. Нет кеша данных/строк дат, изменений `MainWindow`, формата даты или сортировки.

Для совместимости тест S13P-01 принимает в своём шпионе необязательный аргумент `zone`; его проверяемое правило об отсутствии вызова даты для других колонок осталось прежним.

## S13P-02 GREEN

```powershell
.venv\Scripts\python.exe -X utf8 -m pytest tests/test_table.py tests/test_main_window.py tests/test_metadata.py tests/test_performance_fixture.py --cov=mylibrary.table --cov=mylibrary.metadata --cov-branch --cov-report=term-missing --cov-fail-under=100 -q
```

Фактический результат: **96 passed in 4.65s**, код **0**. `table.py` — 52 statements / 10 branches, `metadata.py` — 33 statements / 8 branches; **100% строк и ветвей**, 0 missing/partial. Включены оба новых теста, все исторические DST-проверки metadata и связанные проверки главного окна. [Полный вывод GREEN](S13P-02-GREEN.txt).

## Третий частичный замер и профиль layout

После S13P-02 ведущий агент выполнил следующий native GUI-прогон. Первый `search-author-common` занял **2.104294 с**, следующие выполнения — около 1.51–1.75 с. Прогон снова остановлен после подтверждённого превышения: [stdout](S13-performance-after-zone.txt), [частичный JSON](S13-performance-after-zone.json). Третья версия также не объявлена полностью успешной.

До следующего изменения приложения выполнен профиль стандартной подгонки колонок:

```powershell
.venv\Scripts\python.exe -X utf8 verification/stage13_layout_profile.py
```

Код **0**; [вывод](S13P-layout-profile.txt), [числа и счётчики](S13P-layout-profile.json). На том же поиске по автору с 2500 строками стандартный `resizeContentsPrecision=1000` дал **10364** обращения `DisplayRole` и **1.861081 / 1.895255 с**. При штатной настройке `100` — **1364** обращения и **0.615211 / 0.637998 с**. Сумма времени внутри `model.data` снизилась с 0.556138–0.560510 до 0.074348–0.077291 с. Это инструментированный локальный профиль двух конфигураций с одинаковыми данными, не замена финальному приёмочному стенду.

## S13P-03 RED

До изменения `MainWindow` добавлен тест `tests/test_main_window.py::test_large_catalog_layout_limits_display_queries_without_losing_rows`. На временном каталоге из 10 000 книг он показывает настоящее Qt-окно, меняет поиск через сигнал, проверяет точный набор всех 2500 найденных ID и ограниченный объём запросов отображения при завершённом repaint. Порог числа запросов не зависит от скорости компьютера.

```powershell
.venv\Scripts\python.exe -X utf8 -m pytest tests/test_main_window.py::test_large_catalog_layout_limits_display_queries_without_losing_rows -q
```

Фактический результат: **1 failed in 5.65s**, код **1**: вместо `< 2000` получено **10315** запросов `DisplayRole`. Набор всех ID и количество строк уже совпали; падение точно воспроизводит избыточный layout, а не ошибку поиска. [Полный вывод RED](S13P-03-RED.txt).

## Минимальная реализация S13P-03

Одна строка `header.setResizeContentsPrecision(100)` рядом со штатным `QHeaderView.ResizeToContents` в `MainWindow`. Стандартный заголовок подбирает ширину по ограниченной выборке 100 строк вместо 1000. Оба режима используют выборку; каталог не сокращается, модель содержит все найденные книги. Название/автор по-прежнему растягиваются, данные и сортировка не меняются, полный текст остаётся в карточке книги. Новых слоёв/кешей/зависимостей нет.

## S13P-03 GREEN

```powershell
.venv\Scripts\python.exe -X utf8 -m pytest tests/test_main_window.py tests/test_window_changes.py tests/test_import_window.py tests/test_export_window.py tests/test_backup_window.py tests/test_form_integration.py tests/test_table.py tests/test_metadata.py tests/test_performance_fixture.py --cov=mylibrary.main_window --cov=mylibrary.table --cov=mylibrary.metadata --cov-branch --cov-report=term-missing --cov-fail-under=100 -q
```

Фактический результат: **148 passed in 15.40s**, код **0**. `main_window.py` — 316 statements / 58 branches, `table.py` — 52 / 10, `metadata.py` — 33 / 8; все **100% строк и ветвей**, 0 missing/partial. [Полный вывод GREEN](S13P-03-GREEN.txt).

Финальный GUI-замер использует исходные 25 сценариев и исходный набор с тем же seed; ведущий агент запускает его отдельно, без конкурирующих pytest/coverage. Итоговые [stdout](S13-performance.txt) и [JSON](S13-performance.json) отделены от трёх прерванных версий. После завершения измерений ведущий агент выполняет окончательный полный gate всего приложения.

## Финальный GUI-замер после трёх минимальных правок

Ведущий агент выполнил ту же команду стенда без покрытия и конкурирующих тестов. Фактический результат: код **0**, **25 сценариев × 6 выполнений = 150 измерений**, `completed: true`, `qt_platform: windows`, все независимые проверки данных/порядка/статистики/перерисовки прошли. Все 150 измерений **≤ 2 с**, общий максимум — **0.7644084 с** (точное значение JSON: 0.7644083999330178), сценарий `sort-title-desc`.

Подтверждения: [полный stdout с командой и кодом возврата](S13-performance.txt), [полный JSON со всеми временами и хешами](S13-performance.json). Это успешный полный предварительный замер на описанной доступной машине; требуемый двухъядерный компьютер с 4 ГБ RAM не подменяется этим результатом, **НФТ-03/ПР-17 и окончательная аппаратная приёмка остаются открытыми**. Полный автоматический gate после последнего изменения выполняется ведущим агентом и фиксируется в общем отчёте этапа 13.

Сам стенд и дополнительные тесты его данных создавались для уже существующего приложения и не названы TDD. Циклы S13P-01–S13P-03 относятся именно к обнаруженному и воспроизведённому дефекту, с реально выполненными RED до каждой правки приложения.
