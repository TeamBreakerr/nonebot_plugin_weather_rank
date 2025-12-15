from nonebot import require

require('nonebot_plugin_localstore')
from nonebot_plugin_localstore import get_plugin_data_dir

from ..config import plugin_config

# Use API Host for all QWeather APIs
# The user needs to configure plugin_config.qweather_api_host
_QWEATHER_API_HOST = plugin_config.qweather_api_host.rstrip('/')

NOW_WEATHER_SEARCH_BASE_URL = f'{_QWEATHER_API_HOST}/v7/weather/now?'
DAILY_WEATHER_SEARCH_BASE_URL = f'{_QWEATHER_API_HOST}/v7/weather/7d?'
HOURLY_WEATHER_SEARCH_BASE_URL = f'{_QWEATHER_API_HOST}/v7/weather/24h?'
AIR_QUALITY_BASE_URL = f'{_QWEATHER_API_HOST}/airquality/v1/current'
CITY_SEARCH_BASE_URL = f'{_QWEATHER_API_HOST}/geo/v2/city/lookup?' # GeoAPI path changed from v2 to geo/v2

TEMPERATURE_MAP_BASE_URL = (
    'http://www.nmc.cn/publish/observations/hourly-temperature.html'
)
ASSETS_DIR = get_plugin_data_dir() / 'assets'
