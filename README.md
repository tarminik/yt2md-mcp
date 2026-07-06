# yt2md-mcp

MCP-сервер: даёте агенту URL YouTube-видео — получаете транскрипт в markdown
с таймкод-ссылками. Транскрипт пишется в кэш-файл, агент читает/grep'ает его
напрямую, не забивая контекст.

Идея и пайплайн — по мотивам [yt-kb-app](https://github.com/ftg-agency/yt-kb-app)
(macOS menu bar app), но без UI, каналов и фонового поллинга: только ad-hoc
транскрипты по требованию агента. Формат markdown-файлов совместим с yt-kb.

## Инструменты

| Инструмент | Что делает |
|---|---|
| `get_video_info(url)` | Метаданные без скачивания: название, канал, длительность, дата, просмотры, доступные языки субтитров (ручные/авто) |
| `get_transcript(url, language?)` | Скачивает субтитры, рендерит markdown в `~/.cache/yt2md-mcp/VIDEOID.md`, возвращает метаданные + путь + оглавление по таймкодам + превью. Повторный вызов — мгновенно из кэша |
| `list_channel_videos(channel_url, limit?)` | Последние ~15 видео канала через RSS-фид (~200 мс, без yt-dlp) |

Каждый `.md`-файл: YAML frontmatter (title, channel, video_id, url, published,
duration, view_count, language, source), описание видео под `<details>`,
транскрипт чанками по 150 секунд с кликабельными ссылками
`[HH:MM:SS](https://youtube.com/watch?v=...&t=Ns)`.

## Установка

Требуется [uv](https://docs.astral.sh/uv/).

Claude Code:

```bash
claude mcp add yt2md -- uvx --from git+https://github.com/tarminik/yt2md-mcp yt2md-mcp
```

Claude Desktop / любой MCP-клиент (`mcpServers` в конфиге):

```json
{
  "mcpServers": {
    "yt2md": {
      "command": "uvx",
      "args": ["--from", "git+https://github.com/tarminik/yt2md-mcp", "yt2md-mcp"],
      "env": { "YT2MD_COOKIES_BROWSER": "chrome" }
    }
  }
}
```

Из локального клона:

```bash
claude mcp add yt2md -- uv run --directory /path/to/yt2md-mcp yt2md-mcp
```

## Конфигурация (env)

| Переменная | Значение | Дефолт |
|---|---|---|
| `YT2MD_COOKIES_BROWSER` | Браузер-источник cookies: `chrome`, `firefox`, `safari`, `brave`, `edge`. Нужен, когда YouTube включает bot-check | не задан |
| `YT2MD_CACHE_DIR` | Папка кэша транскриптов | `~/.cache/yt2md-mcp` |
| `YT2MD_LANG_PRIORITY` | Приоритет языков через запятую: коды (`ru`) и токены `@original`, `@english`, `@any` | `@original,@english,@any` |

## Как это работает

- **Каскадный fetch (3 уровня)**, унаследованный от yt-kb-app: обычный вызов →
  сброс cookies при «Requested format is not available» → агрессивный режим
  (`player_client=web_safari,web,android`).
- **Планировщик языков**: оригинальный язык видео → английский → любой; для
  каждого языка пробуются авто- и ручные субтитры.
- Субтитры скачиваются в формате **json3** по прямым URL из метаданных,
  rolling auto-captions дедуплицируются.

## Ограничения

- **Bot-check.** YouTube может потребовать «Sign in to confirm you're not a
  bot» — задайте `YT2MD_COOKIES_BROWSER` и залогиньтесь в YouTube в этом
  браузере.
- **Свежие видео.** Авто-субтитры появляются не сразу после публикации —
  иногда через несколько часов или суток. Если сабов нет, попробуйте позже.
- **JS runtime.** Свежему yt-dlp для YouTube нужен JavaScript-runtime.
  Сервер автоматически использует любой установленный из: deno, node, bun.

## Разработка

```bash
uv sync
uv run pytest
```

## License

MIT
