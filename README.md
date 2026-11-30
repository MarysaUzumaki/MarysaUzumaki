<div align="center">

<img src="assets/hero-609c926acc.svg" alt="Marysa Uzumaki" width="100%">

</div>

<<<<<<< HEAD
<img src="assets/stats-e0d8a5950e.svg" alt="Live GitHub telemetry" width="100%">
=======
<img src="assets/stats-e0d8a5950e.svg" alt="Live GitHub telemetry" width="100%">
>>>>>>> 748f924196558e9242ad8c96ca3bfc6fb8dd5c38

<table>
<tr>
<td width="50%" valign="top">

### Чем занимаюсь

Пишу код, который **работает без меня**: боты, парсеры, фоновые сервисы и CI, который сам себя проверяет. Интерес там, где мало написать логику, надо ещё доказать, что она не разваливается.

- **Python и asyncio.** Боты на `aiogram` и `python-telegram-bot`: middleware, роли, очереди.
- **Скрапинг и обход.** `curl_cffi` с TLS-фингерпринтом Chrome, `httpx`, Playwright там, где без браузера никак.
- **Инженерная гигиена.** Тесты, линтеры, типы, CI, осмысленные сообщения коммитов.
- **Роботы.** ROS и PX4, автономные дроны, Raspberry Pi как вычислитель.

</td>
<td width="50%" valign="top">

### Как думаю

- **Сначала проверка, потом код.** Если требование можно превратить в тест, оно превращается в тест.
- **Зелёный CI ничего не значит, пока он ничего не проверяет.** Отсюда и появился TestPilot: прогон, который не падает, но и не ловит регрессии, хуже отсутствия прогона.
- **Честные ограничения лучше красивых обещаний.** В README каждого проекта написано, чего он не умеет.

</td>
</tr>
</table>

<img src="assets/stack-e1678a4e96.svg" alt="Stack" width="100%">

## Избранное

<table>
<tr>
<td width="34%" valign="top">

### [testpilot](https://github.com/MarysaUzumaki/testpilot)
Анализ влияния изменений на тесты. Читает diff, строит граф импортов и говорит, какие тесты реально надо запускать, а какие модули вообще никем не покрыты. Python, mypy strict, 104 теста, два CI.

`Python` · `CI/CD` · `static analysis`

</td>
<td width="33%" valign="top">

### [clover](https://github.com/MarysaUzumaki/clover)
ROS-фреймворк и образ для Raspberry Pi, чтобы гонять автономные миссии на PX4. Связка C++, Python и настройки полётного контроллера.

`ROS` · `C++` · `PX4`

</td>
<td width="33%" valign="top">

### [comit_project](https://github.com/MarysaUzumaki/comit_project)
Telegram-бот, который коммитит и пушит за вас. Считает коммиты, ограничивает доступ по пользователям, держит ритм.

`Python` · `Telegram`

</td>
</tr>
</table>

<img src="assets/constellation-85cd508233.svg" alt="Repository map" width="100%">

---

<div align="center">

<sub>
Всё оформление собрано своим генератором: SVG рисуется из GitHub API и обновляется ночным workflow.
Сторонние сервисы бейджей не используются, поэтому ничего не отваливается по лимитам.
</sub>

</div>
