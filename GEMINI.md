# NoneBot Plugin Weather Rank

## Project Overview
`nonebot-plugin-weather-rank` is a Python-based plugin for the [NoneBot2](https://nonebot.dev/) framework. It provides functionalities to track and display weather rankings for subscribed regions, fetch local weather details, and display a national temperature map. It utilizes the QWeather (HeFeng Weather) API for real-time weather data.

## Key Features
- **Weather Ranking:** specific regions' weather comparison (Temperature/Air Quality).
- **Subscription System:** Groups can subscribe to daily weather pushes.
- **Local Weather:** detailed weather card generation for specific cities.
- **Temperature Map:** Fetches and displays the national temperature map.
- **Image Generation:** Uses HTML/Jinja2 templates to render rich media responses.

## Architecture & Key Files
- **`weather_rank/__init__.py`**: The core plugin entry point. It defines `Alconna` commands, handles events, and manages the scheduled task for daily weather pushes.
- **`config.py`**: Defines the configuration schema using `Pydantic`. Key settings include the QWeather API key and scheduling preferences.
- **`utils/services.py`**: Manages database interactions using `Tortoise-ORM`. Handles adding/removing locations and group subscriptions.
- **`utils/model.py`**: Contains `Pydantic` models for typing QWeather API responses and internal data structures.
- **`utils/schema.py`**: Defines the database schema for `Weather` (locations) and `WeatherSubscribed` (group subscriptions).
- **`utils/addition_for_htmlrender.py`**: Helper functions for rendering HTML templates to images.

## Configuration
The plugin requires the following configuration in your NoneBot `.env` file:
```dotenv
qweather_api_key="your_key_here"  # Required
qweather_rank_mode=0
schedule_hour=8
schedule_minute=0
schedule_switch=true
weather_custom_font_zh="font.ttf"
weather_custom_font_en="font.otf"
```

## Usage (Commands)
The main command prefix is `天气` (Weather).

| Command | Usage | Description |
| :--- | :--- | :--- |
| **Add City** | `/天气 添加城市 <city>` | Adds a city to the subscription list for the current group. |
| **Remove City** | `/天气 删除城市 <city>` | Removes a city from the subscription list. |
| **Ranking** | `/天气 排行榜 <气温/空气质量>` | Shows the ranking of subscribed cities by temperature or air quality. |
| **Local Weather** | `/天气 当地天气 <city>` | Generates a detailed weather card for the specified city. |
| **Map** | `/天气 气温地图` | Displays the current national temperature map. |
| **Subscribe** | `/天气 订阅` | Subscribes the current group to daily weather pushes. |
| **Unsubscribe** | `/天气 取消订阅` | Unsubscribes the current group. |
| **Help** | `/天气帮助` | Displays the help image. |

## Development Conventions
- **Frameworks:** Built on `NoneBot2` and `Alconna`.
- **Database:** Uses `Tortoise-ORM` with SQLite (via `nonebot-plugin-localstore`).
- **Async:** Fully asynchronous using `asyncio` and `httpx`.
- **Typing:** Extensive use of Python type hints and `Pydantic` models.
- **Linting:** Code style suggests usage of linters (e.g., `ruff`) with `noqa` comments present.
- **Templating:** Uses `Jinja2` for generating HTML, which is then converted to images.

## Building and Running
As a NoneBot plugin, it is intended to be loaded by a NoneBot instance.
1.  Ensure dependencies are installed (`requirements.txt` or `pyproject.toml` would define these).
2.  Configure `.env` with the `qweather_api_key`.
3.  Run the NoneBot instance (e.g., `nb run` or `python bot.py`).
