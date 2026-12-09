from copy import deepcopy
from urllib.parse import quote


_BASE_COMMANDS = {
    "я дома": {
        "reply": "Периметр отмечен. Добро пожаловать домой, сэр.",
        "emotion": "approval",
        "action": None,
    },
    "открой вар тандер": {
        "reply": "Запускаю War Thunder напрямую, сэр.",
        "emotion": "focused",
        "action": {
            "type": "launch_app",
            "target": "war_thunder",
            "args": [],
        },
    },
    "доклад по системе": {
        "reply": "Собираю показатели системы, сэр.",
        "emotion": "focused",
        "action": {"type": "telemetry"},
    },
    "тихий режим": {
        "reply": "Тихий режим включён. Голосовой вывод отключён, сэр.",
        "emotion": "sleep",
        "action": {"type": "mute_voice", "enabled": True},
    },
}

_WEBSITES = [
    ("открой ютуб", "YouTube", "https://www.youtube.com"),
    ("открой гугл", "Google", "https://www.google.com"),
    ("открой яндекс", "Яндекс", "https://ya.ru"),
    ("открой википедию", "Википедию", "https://ru.wikipedia.org"),
    ("открой почту gmail", "Gmail", "https://mail.google.com"),
    ("открой почту яндекс", "Яндекс Почту", "https://mail.yandex.ru"),
    ("открой twitch", "Twitch", "https://www.twitch.tv"),
    ("открой сайт discord", "сайт Discord", "https://discord.com/app"),
    ("открой telegram web", "Telegram Web", "https://web.telegram.org"),
    ("открой reddit", "Reddit", "https://www.reddit.com"),
    ("открой github", "GitHub", "https://github.com"),
    ("открой chatgpt", "ChatGPT", "https://chatgpt.com"),
    ("открой spotify", "Spotify", "https://open.spotify.com"),
    ("открой вконтакте", "ВКонтакте", "https://vk.com"),
    ("открой rutube", "RUTUBE", "https://rutube.ru"),
    ("открой steam", "Steam", "https://store.steampowered.com"),
    ("открой сайт war thunder", "сайт War Thunder", "https://warthunder.com"),
    ("открой погоду", "погоду", "https://weather.com"),
    ("открой карты google", "Google Карты", "https://maps.google.com"),
    ("открой переводчик google", "Google Переводчик", "https://translate.google.com"),
    ("открой google drive", "Google Drive", "https://drive.google.com"),
    ("открой google docs", "Google Документы", "https://docs.google.com"),
    ("открой календарь google", "Google Календарь", "https://calendar.google.com"),
    ("открой новости рбк", "новости РБК", "https://www.rbc.ru"),
    ("открой habr", "Хабр", "https://habr.com"),
    ("открой stack overflow", "Stack Overflow", "https://stackoverflow.com"),
    ("открой кинопоиск", "Кинопоиск", "https://www.kinopoisk.ru"),
    ("открой youtube music", "YouTube Music", "https://music.youtube.com"),
    ("открой coursera", "Coursera", "https://www.coursera.org"),
    ("открой hugging face", "Hugging Face", "https://huggingface.co"),
]

_SEARCHES = [
    ("найди погоду в москве", "погода в Москве"),
    ("найди последние новости", "последние новости"),
    ("найди курс доллара", "курс доллара к рублю"),
    ("найди курс евро", "курс евро к рублю"),
    ("найди рецепт борща", "рецепт борща"),
    ("найди рецепт блинов", "рецепт блинов"),
    ("найди расписание поездов", "расписание поездов"),
    ("найди расписание автобусов", "расписание автобусов"),
    ("найди отели в москве", "отели в Москве"),
    ("найди авиабилеты", "авиабилеты"),
    ("найди цену биткоина", "цена биткоина"),
    ("найди справку windows 11", "справка Windows 11"),
    ("найди документацию python", "официальная документация Python"),
    ("найди уроки python", "уроки Python для начинающих"),
    ("найди новости технологий", "новости технологий"),
    ("найди расписание кино", "расписание кинотеатров"),
    ("найди музыку для работы", "музыка для работы"),
    ("найди новости спорта", "новости спорта"),
    ("найди аптеки рядом", "аптеки рядом"),
    ("найди рестораны рядом", "рестораны рядом"),
]

_WINDOWS_APPS = [
    ("открой war thunder", "War Thunder", "war_thunder", []),
    ("открой вар тандер", "War Thunder", "war_thunder", []),
    ("запусти war thunder", "War Thunder", "war_thunder", []),
    ("запусти вар тандер", "War Thunder", "war_thunder", []),
    ("открой discord", "Discord", "discord", []),
    ("открой дискорд", "Discord", "discord", []),
    ("открой приложение дискорд", "Discord", "discord", []),
    ("запусти discord", "Discord", "discord", []),
    ("запусти дискорд", "Discord", "discord", []),
    ("открой приложение discord", "Discord", "discord", []),
    ("открой telegram", "Telegram", "telegram", []),
    ("открой телеграм", "Telegram", "telegram", []),
    ("открой телеграмм", "Telegram", "telegram", []),
    ("запусти telegram", "Telegram", "telegram", []),
    ("запусти телеграм", "Telegram", "telegram", []),
    ("открой приложение telegram", "Telegram", "telegram", []),
    ("открой zoom", "Zoom", "zoom", []),
    ("открой зум", "Zoom", "zoom", []),
    ("запусти zoom", "Zoom", "zoom", []),
    ("запусти зум", "Zoom", "zoom", []),
    ("открой сайт zoom", "сайт Zoom", "https://zoom.us", []),
    ("открой приложение zoom", "Zoom", "zoom", []),
    ("открой microsoft teams", "Microsoft Teams", "teams", []),
    ("запусти microsoft teams", "Microsoft Teams", "teams", []),
    ("открой visual studio code приложение", "Visual Studio Code", "code", []),
    ("запусти steam", "Steam", "steam://open/main", []),
    ("запусти spotify", "Spotify", "spotify", []),
    ("запусти chrome", "Google Chrome", "chrome", []),
    ("запусти блокнот", "Блокнот", "notepad.exe", []),
    ("запусти калькулятор", "Калькулятор", "calc.exe", []),
    ("запусти проводник", "Проводник", "explorer.exe", []),
    ("запусти диспетчер задач", "Диспетчер задач", "taskmgr.exe", []),
    ("запусти paint", "Paint", "mspaint.exe", []),
    ("запусти экранную клавиатуру", "Экранную клавиатуру", "osk.exe", []),
    ("открой панель управления", "Панель управления", "control.exe", []),
    ("запусти ножницы", "Ножницы", "snippingtool.exe", []),
    ("открой монитор ресурсов", "Монитор ресурсов", "resmon.exe", []),
    ("открой монитор производительности", "Монитор производительности", "perfmon.exe", []),
    ("открой просмотр событий", "Просмотр событий", "eventvwr.exe", []),
    ("открой таблицу символов", "Таблицу символов", "charmap.exe", []),
    ("открой диспетчер устройств", "Диспетчер устройств", "mmc.exe", ["devmgmt.msc"]),
    ("открой службы windows", "Службы Windows", "mmc.exe", ["services.msc"]),
    ("открой управление компьютером", "Управление компьютером", "mmc.exe", ["compmgmt.msc"]),
    ("запусти лупу windows", "Экранную лупу", "magnify.exe", []),
]

_HOTKEYS = [
    ("переключи окно", "Переключаю окно", ["alt", "tab"]),
    ("покажи рабочий стол", "Показываю рабочий стол", ["win", "d"]),
    ("открой проводник клавишами", "Открываю Проводник", ["win", "e"]),
    ("скопируй выделенное", "Копирую выделенное", ["ctrl", "c"]),
    ("вставь из буфера", "Вставляю содержимое буфера", ["ctrl", "v"]),
    ("выдели все", "Выделяю всё", ["ctrl", "a"]),
    ("отмени последнее действие", "Отменяю последнее действие", ["ctrl", "z"]),
    ("сохрани документ", "Сохраняю документ", ["ctrl", "s"]),
    ("сделай снимок экрана", "Открываю инструмент снимка экрана", ["win", "shift", "s"]),
    ("открой диспетчер задач сочетанием", "Открываю Диспетчер задач", ["ctrl", "shift", "esc"]),
]

_MORE_SITES = [
    ("проверь скорость интернета", "Speedtest", "https://www.speedtest.net"),
    ("проверь скорость загрузки", "Fast.com", "https://fast.com"),
    ("открой карты 2гис", "2ГИС", "https://2gis.ru"),
    ("открой яндекс карты", "Яндекс Карты", "https://yandex.ru/maps"),
    ("открой outlook почту", "Outlook", "https://outlook.live.com"),
    ("открой proton mail", "Proton Mail", "https://mail.proton.me"),
    ("открой google keep", "Google Keep", "https://keep.google.com"),
    ("открой поддержку microsoft", "поддержку Microsoft", "https://support.microsoft.com"),
    ("открой документацию python", "документацию Python", "https://docs.python.org/3"),
    ("открой документацию mdn", "MDN Web Docs", "https://developer.mozilla.org"),
    ("открой документацию docker", "документацию Docker", "https://docs.docker.com"),
    ("открой gitlab", "GitLab", "https://gitlab.com"),
    ("открой visual studio code", "Visual Studio Code", "https://code.visualstudio.com"),
    ("открой khan academy", "Khan Academy", "https://www.khanacademy.org"),
    ("открой arxiv", "arXiv", "https://arxiv.org"),
    ("открой новости bbc", "BBC News", "https://www.bbc.com/news"),
    ("открой сайт nasa", "NASA", "https://www.nasa.gov"),
    ("открой imdb", "IMDb", "https://www.imdb.com"),
    ("открой booking", "Booking.com", "https://www.booking.com"),
    ("открой amazon", "Amazon", "https://www.amazon.com"),
]


def build_default_commands():
    commands = deepcopy(_BASE_COMMANDS)
    for trigger, title, url in _WEBSITES + _MORE_SITES:
        commands[trigger] = {
            "reply": "Открываю {}, сэр.".format(title),
            "emotion": "focused",
            "action": {"type": "open_url", "url": url},
        }
    for trigger, query in _SEARCHES:
        url = "https://www.google.com/search?q={}".format(quote(query))
        commands[trigger] = {
            "reply": "Ищу «{}» в браузере, сэр.".format(query),
            "emotion": "focused",
            "action": {"type": "open_url", "url": url},
        }
    for trigger, title, target, args in _WINDOWS_APPS:
        if target in {"discord", "telegram", "zoom", "teams"}:
            action = {"type": "open_app", "name": title}
        elif target.startswith("https://"):
            action = {"type": "open_url", "url": target}
        else:
            action = {"type": "launch_app", "target": target, "args": args}
        commands[trigger] = {
            "reply": "Открываю приложение {}, сэр.".format(title),
            "emotion": "focused",
            "action": action,
        }
    for trigger, reply, keys in _HOTKEYS:
        commands[trigger] = {
            "reply": "{}, сэр.".format(reply),
            "emotion": "focused",
            "action": {"type": "hotkey", "keys": keys},
        }
    if len(commands) < 100:
        raise RuntimeError("Каталог K-9 должен содержать не менее 100 команд.")
    return commands


DEFAULT_COMMANDS = build_default_commands()
