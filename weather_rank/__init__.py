from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

import httpx
from bs4 import BeautifulSoup, Tag
from nonebot import logger, require
from nonebot.adapters import Event

from ..config import DRIVER, plugin_config
from ..utils.addition_for_htmlrender import md_to_pic, template_element_to_pic
from ..utils.aqi import calculate_aqi_us, get_aqi_category_us

from ..utils.constant import (
    AIR_QUALITY_BASE_URL,
    ASSETS_DIR,
    CITY_SEARCH_BASE_URL,
    DAILY_WEATHER_SEARCH_BASE_URL,
    HOURLY_WEATHER_SEARCH_BASE_URL,
    NOW_WEATHER_SEARCH_BASE_URL,
    TEMPERATURE_MAP_BASE_URL,
)
from ..utils.model import (
    DailyWeather,
    FutureDailyWeatherItem,
    FutureHourlyWeatherItem,
    HourlyWeather,
    NowWeather,
    WeatherCardData,
    WeatherData,
)
from ..utils.services import DBService, LocationInfo

require('nonebot_plugin_alconna')
from nonebot_plugin_alconna import (
    Alconna,
    AlconnaMatcher,
    Args,
    Arparma,
    Field,
    Image,
    MsgTarget,
    Subcommand,
    Target,
    UniMessage,
    on_alconna,
)

require('nonebot_plugin_apscheduler')
from nonebot_plugin_apscheduler import scheduler


@scheduler.scheduled_job(
    'cron',
    hour=plugin_config.schedule_hour,
    minute=plugin_config.schedule_minute,
    id='send_weather_info',
)
async def send_weather_info() -> None:
    dbs: DBService = DBService.get_instance()
    await dbs.init()

    group_ids: list[int] = await dbs.get_subscribed_groups()

    font_dir: Path = ASSETS_DIR / 'fonts'
    custom_zh_font_path: Path = font_dir / plugin_config.weather_custom_font_zh
    custom_en_font_path: Path = font_dir / plugin_config.weather_custom_font_en

    # 复用一个 AsyncClient 实例，设置较长超时时间
    async with httpx.AsyncClient(timeout=10.0) as client:
        for group_id in group_ids:
            target: Target = Target(str(group_id))
            if (
                plugin_config.weather_custom_font_en != ''
                and not custom_en_font_path.exists()
            ) or (
                plugin_config.weather_custom_font_zh != ''
                and not custom_zh_font_path.exists()
            ):
                await UniMessage().text(
                    '自定义字体缺失: ' +
                    (str(custom_en_font_path.absolute()) if not custom_en_font_path.exists() else '') +
                    (str(custom_zh_font_path.absolute()) if not custom_zh_font_path.exists() else '')
                ).send(target)
                continue

            if plugin_config.schedule_switch:
                logger.info('开始推送天气')
                locations: list[LocationInfo] = await dbs.get_locations_in_group(group_id)
                weathers: list[WeatherData] = []
                modes: list[str] = ['气温', '空气质量']

                for mode in modes:
                    weathers.clear()
                    for location in locations:
                        if mode == '气温':
                            url = f'{NOW_WEATHER_SEARCH_BASE_URL}location={location.code}&key={plugin_config.qweather_api_key}'
                            response: httpx.Response = await client.get(url)
                            if response.status_code == 200:
                                now_weather: NowWeather = NowWeather(**response.json())
                                weathers.append(
                                    WeatherData(name=location.name, temp=now_weather.now.temp)
                                )
                            else:
                                await UniMessage.text(f'获取{location.name}天气信息失败').send(target)
                        else:
                            # For Air Quality, we need lat/lon first
                            city_url = f'{CITY_SEARCH_BASE_URL}location={location.code}&key={plugin_config.qweather_api_key}'
                            city_res = await client.get(city_url)
                            if city_res.status_code == 200 and city_res.json()['code'] == '200':
                                city_data = city_res.json()['location'][0]
                                lat = city_data['lat']
                                lon = city_data['lon']
                                
                                url = f'{AIR_QUALITY_BASE_URL}/{lat}/{lon}?key={plugin_config.qweather_api_key}'
                                response: httpx.Response = await client.get(url)
                                if response.status_code == 200:
                                    aqi_data = response.json()
                                    us_aqi = 'N/A'
                                    local_aqi_candidate = 'N/A'
                                    first_other_aqi_val = 'N/A' # General fallback for local_aqi
                                    
                                    if 'indexes' in aqi_data:
                                        for index in aqi_data['indexes']:
                                            code = index['code']
                                            val = str(index['aqi'])

                                            if code == 'us-epa':
                                                us_aqi = val
                                            
                                            if code != 'us-epa':
                                                if first_other_aqi_val == 'N/A':
                                                    first_other_aqi_val = val
                                                if code.endswith('-moe') or code.endswith('-mee'):
                                                    local_aqi_candidate = val
                                    
                                    # Determine final local_aqi
                                    final_local_aqi = 'N/A'
                                    if us_aqi != 'N/A':
                                        final_local_aqi = us_aqi # For US cities, us-epa is also local
                                    elif local_aqi_candidate != 'N/A':
                                        final_local_aqi = local_aqi_candidate # Prioritize moe/mee
                                    else:
                                        final_local_aqi = first_other_aqi_val # General fallback
                                    
                                    if us_aqi == 'N/A' and 'pollutants' in aqi_data:
                                        for pollutant in aqi_data['pollutants']:
                                            if pollutant['code'] == 'pm2p5':
                                                pm25_val = pollutant['concentration']['value']
                                                us_aqi = str(calculate_aqi_us(float(pm25_val)))
                                                break
                                    
                                    if us_aqi == 'N/A' and final_local_aqi != 'N/A':
                                        us_aqi = final_local_aqi # Fallback

                                    weathers.append(
                                        WeatherData(
                                            name=location.name,
                                            temp=us_aqi,
                                            aqi_us=us_aqi,
                                            aqi_local=final_local_aqi,
                                        )
                                    )
                                else:
                                    await UniMessage.text(f'获取{location.name}空气质量失败').send(target)
                            else:
                                await UniMessage.text(f'获取{location.name}坐标信息失败').send(target)

                    # 对各地气温/空气质量进行排序
                    if mode == '气温':
                        weathers.sort(key=lambda x: int(x.temp), reverse=True)
                    else:
                        weathers.sort(key=lambda x: int(x.temp), reverse=False)

                    # 绘制排行榜
                    template_path: str = str(Path(__file__).parent / 'templates')
                    template_name: str = 'rank_card.html.jinja2'

                    rank_img: bytes = await template_element_to_pic(
                        template_path,
                        template_name,
                        templates={
                            'datas': weathers,
                            'mode': mode,
                            'custom_font_dir': font_dir.as_posix(),
                            'custom_en': custom_en_font_path.as_posix(),
                            'custom_zh': custom_zh_font_path.as_posix(),
                        },
                        element='.container',
                        wait=2,
                        omit_background=True,
                    )

                    await UniMessage().image(raw=rank_img).send(target)


weather_rank_commands: Alconna[Any] = Alconna(
    '天气',
    Subcommand(
        '排行榜',
        Args['mode', str, Field(completion=lambda: '请输入要生成的排行榜(气温/空气质量)')],
    ),
    Subcommand(
        '添加城市',
        Args['city', str, Field(completion=lambda: '请输入要添加的城市名称')],
    ),
    Subcommand(
        '删除城市',
        Args['city', str, Field(completion=lambda: '请输入要删除城市的名称')],
    ),
    Subcommand('气温地图'),
    Subcommand(
        '当地天气',
        Args['city', str, Field(completion=lambda: '请输入要查询的城市名称')],
    ),
    Subcommand('订阅'),
    Subcommand('取消订阅'),
)

weather_rank: type[AlconnaMatcher] = on_alconna(
    command=weather_rank_commands,
    aliases={'weather'},
    use_cmd_start=True,
    comp_config={'lite': True},
    skip_for_unmatch=False,
)

helper: Alconna[Any] = Alconna('天气帮助')
weather_rank_helper: type[AlconnaMatcher] = on_alconna(
    command=helper, aliases={'weather_rank_helper'}, use_cmd_start=True
)


@weather_rank_helper.handle()
async def handle_helper() -> None:
    with open(Path(__file__).parent / 'help.md', encoding='utf-8') as f:
        md: str = f.read()
    help_img: bytes = await md_to_pic(md=md, width=720)
    msg: UniMessage[Image] = UniMessage().image(raw=help_img)
    await weather_rank_helper.finish(msg)


@weather_rank.handle()
async def handle_weather(event: Event, result: Arparma, target: MsgTarget) -> None:
    dbs: DBService = DBService.get_instance()
    await dbs.init()
    id: int = int(target.id)

    font_dir = ASSETS_DIR / 'fonts'
    custom_zh_font_path: Path = font_dir / plugin_config.weather_custom_font_zh
    custom_en_font_path: Path = font_dir / plugin_config.weather_custom_font_en

    if '添加城市' in result.subcommands:
        city_arg: str = result.subcommands['添加城市'].args['city']
        city = city_arg
        adm = ''
        if '&adm=' in city_arg:
            parts = city_arg.split('&adm=')
            city = parts[0]
            adm = parts[1]

        async with httpx.AsyncClient(timeout=10.0) as client:
            url = f'{CITY_SEARCH_BASE_URL}location={city}&key={plugin_config.qweather_api_key}'
            if adm:
                url += f'&adm={adm}'
            res = await client.get(url)
            if res.status_code == 200:
                data = res.json()['location']
                if data and len(data) > 0:
                    location_code: str = data[0]['id']
                    location_name: str = data[0]['name']
                    msg1: str = await dbs.add_location_for_group(id, location_code, location_name)
                    await weather_rank.finish(msg1)
            else:
                await weather_rank.finish('城市名称错误')

    if '删除城市' in result.subcommands:
        del_city: str = result.subcommands['删除城市'].args['city']
        async with httpx.AsyncClient(timeout=10.0) as client:
            res = await client.get(
                f'{CITY_SEARCH_BASE_URL}location={del_city}&key={plugin_config.qweather_api_key}'
            )
            if res.status_code == 200:
                data = res.json()['location']
                logger.error(data)
                if data and len(data) > 0:
                    location_code = data[0]['id']
                    location_name = data[0]['name']
                    d_msg: str = await dbs.remove_location_from_group(id, location_code)
                    await weather_rank.finish(d_msg)
            else:
                await weather_rank.finish('城市名称错误')

    if '排行榜' in result.subcommands:
        if (
            plugin_config.weather_custom_font_en != ''
            and not custom_en_font_path.exists()
        ) or (
            plugin_config.weather_custom_font_zh != ''
            and not custom_zh_font_path.exists()
        ):
            await weather_rank.finish(
                '自定义字体缺失: ' +
                (str(custom_en_font_path.absolute()) if not custom_en_font_path.exists() else '') +
                (str(custom_zh_font_path.absolute()) if not custom_zh_font_path.exists() else '')
            )
        mode: str = result.subcommands['排行榜'].args['mode']
        if mode not in ['气温', '空气质量']:
            await weather_rank.finish('不支持的排行榜')
        locations: list[LocationInfo] = await dbs.get_locations_in_group(id)
        weathers: list[WeatherData] = []
        async with httpx.AsyncClient(timeout=10.0) as client:
            for location in locations:
                if mode == '气温':
                    url = f'{NOW_WEATHER_SEARCH_BASE_URL}location={location.code}&key={plugin_config.qweather_api_key}'
                    response: httpx.Response = await client.get(url)
                    if response.status_code == 200:
                        now_weather: NowWeather = NowWeather(**response.json())
                        weathers.append(WeatherData(name=location.name, temp=now_weather.now.temp))
                    else:
                        await weather_rank.send(f'获取{location.name}天气信息失败')
                else:
                    # For Air Quality, we need lat/lon first
                    city_url = f'{CITY_SEARCH_BASE_URL}location={location.code}&key={plugin_config.qweather_api_key}'
                    city_res = await client.get(city_url)
                    if city_res.status_code == 200 and city_res.json()['code'] == '200':
                        city_data = city_res.json()['location'][0]
                        lat = city_data['lat']
                        lon = city_data['lon']
                        
                        url = f'{AIR_QUALITY_BASE_URL}/{lat}/{lon}?key={plugin_config.qweather_api_key}'
                        response: httpx.Response = await client.get(url)
                        if response.status_code == 200:
                            aqi_data = response.json()
                            us_aqi = 'N/A'
                            local_aqi_candidate = 'N/A'
                            first_other_aqi_val = 'N/A' # General fallback for local_aqi
                            
                            if 'indexes' in aqi_data:
                                for index in aqi_data['indexes']:
                                    code = index['code']
                                    val = str(index['aqi'])

                                    if code == 'us-epa':
                                        us_aqi = val
                                    
                                    if code != 'us-epa':
                                        if first_other_aqi_val == 'N/A':
                                            first_other_aqi_val = val
                                        if code.endswith('-moe') or code.endswith('-mee'):
                                            local_aqi_candidate = val
                            
                            # Determine final local_aqi
                            final_local_aqi = 'N/A'
                            if us_aqi != 'N/A':
                                final_local_aqi = us_aqi # For US cities, us-epa is also local
                            elif local_aqi_candidate != 'N/A':
                                final_local_aqi = local_aqi_candidate # Prioritize moe/mee
                            else:
                                final_local_aqi = first_other_aqi_val # General fallback

                            if us_aqi == 'N/A' and 'pollutants' in aqi_data:
                                for pollutant in aqi_data['pollutants']:
                                    if pollutant['code'] == 'pm2p5':
                                        pm25_val = pollutant['concentration']['value']
                                        us_aqi = str(calculate_aqi_us(float(pm25_val)))
                                        break
                            
                            if us_aqi == 'N/A' and final_local_aqi != 'N/A':
                                us_aqi = final_local_aqi

                            weathers.append(
                                WeatherData(
                                    name=location.name,
                                    temp=us_aqi,
                                    aqi_us=us_aqi,
                                    aqi_local=final_local_aqi,
                                )
                            )
                        else:
                            await weather_rank.send(f'获取{location.name}空气质量失败')
                    else:
                        await weather_rank.send(f'获取{location.name}坐标信息失败')
        if mode == '气温':
            weathers.sort(key=lambda x: int(x.temp), reverse=True)
        else:
            weathers.sort(key=lambda x: int(x.temp), reverse=False)
        template_path: str = str(Path(__file__).parent / 'templates')
        template_name: str = 'rank_card.html.jinja2'
        await weather_rank.send('正在生成排行榜……')
        rank_img: bytes = await template_element_to_pic(
            template_path,
            template_name,
            templates={
                'datas': weathers,
                'mode': mode,
                'custom_font_dir': font_dir.as_posix(),
                'custom_en': custom_en_font_path.as_posix(),
                'custom_zh': custom_zh_font_path.as_posix(),
            },
            element='.container',
            wait=2,
            omit_background=True,
        )
        msg2: UniMessage[Image] = UniMessage().image(raw=rank_img)
        await weather_rank.finish(msg2)

    if '气温地图' in result.subcommands:
        await weather_rank.send('正在获取气温地图……')
        url = ''
        async with httpx.AsyncClient(timeout=10.0) as client:
            res = await client.get(TEMPERATURE_MAP_BASE_URL)
            if res.status_code == 200:
                soup = BeautifulSoup(res.text, 'html.parser')
                img_element: Tag | None = soup.select_one('.imgblock > img')
                logger.info(f'img_ele: {img_element}')
                if img_element:
                    img_url: str | list[str] | None = img_element.get('src')
                    if isinstance(img_url, str):
                        url = img_url
        if len(url) > 0:
            msg = UniMessage().image(url=url)
            await weather_rank.finish(msg)
        else:
            msgg = UniMessage().text('获取图片失败')
            await weather_rank.finish(msgg)

    if '当地天气' in result.subcommands:
        if (
            plugin_config.weather_custom_font_en != ''
            and not custom_en_font_path.exists()
        ) or (
            plugin_config.weather_custom_font_zh != ''
            and not custom_zh_font_path.exists()
        ):
            await weather_rank.finish(
                '自定义字体缺失: ' +
                (str(custom_en_font_path.absolute()) if not custom_en_font_path.exists() else '') +
                (str(custom_zh_font_path.absolute()) if not custom_zh_font_path.exists() else '')
            )
        query_city: str = result.subcommands['当地天气'].args['city']
        async with httpx.AsyncClient(timeout=10.0) as client:
            location_c: str = ''
            location_n: str = ''
            lat: str = ''
            lon: str = ''
            res1: httpx.Response = await client.get(
                f'{CITY_SEARCH_BASE_URL}location={query_city}&key={plugin_config.qweather_api_key}'
            )
            if res1.status_code == 200:
                data = res1.json()['location']
                if data and len(data) > 0:
                    location_c = data[0]['id']
                    location_n = data[0]['name']
                    lat = data[0]['lat']
                    lon = data[0]['lon']

            if location_c != '' and location_n != '':
                res2: httpx.Response = await client.get(
                    f'{NOW_WEATHER_SEARCH_BASE_URL}location={location_c}&key={plugin_config.qweather_api_key}'
                )
                now_wea: NowWeather = NowWeather(**res2.json())
                res3: httpx.Response = await client.get(
                    f'{DAILY_WEATHER_SEARCH_BASE_URL}location={location_c}&key={plugin_config.qweather_api_key}'
                )
                daily_wea: DailyWeather = DailyWeather(**res3.json())
                res4: httpx.Response = await client.get(
                    f'{HOURLY_WEATHER_SEARCH_BASE_URL}location={location_c}&key={plugin_config.qweather_api_key}'
                )
                hourly_wea: HourlyWeather = HourlyWeather(**res4.json())
                
                # New AQI API call
                res5: httpx.Response = await client.get(
                    f'{AIR_QUALITY_BASE_URL}/{lat}/{lon}?key={plugin_config.qweather_api_key}'
                )
                aqi_data = res5.json()
                us_aqi = 'N/A'
                local_aqi_candidate = 'N/A'
                first_other_aqi_val = 'N/A'
                aqi_category = 'N/A'
                aqi_category_candidate = 'N/A'
                
                if 'indexes' in aqi_data:
                    for index in aqi_data['indexes']:
                        code = index['code']
                        val = str(index['aqi'])
                        
                        if code == 'us-epa':
                            us_aqi = val
                            aqi_category = index['category']
                        
                        if code != 'us-epa':
                            if first_other_aqi_val == 'N/A':
                                first_other_aqi_val = val
                            if aqi_category_candidate == 'N/A':
                                aqi_category_candidate = index['category']
                            if code.endswith('-moe') or code.endswith('-mee'):
                                local_aqi_candidate = val
                    
                # Determine final local_aqi
                final_local_aqi = 'N/A'
                if us_aqi != 'N/A':
                    final_local_aqi = us_aqi # For US cities, us-epa is also local
                elif local_aqi_candidate != 'N/A':
                    final_local_aqi = local_aqi_candidate # Prioritize moe/mee
                else:
                    final_local_aqi = first_other_aqi_val # General fallback

                if us_aqi == 'N/A' and 'pollutants' in aqi_data:
                    for pollutant in aqi_data['pollutants']:
                        if pollutant['code'] == 'pm2p5':
                            pm25_val = pollutant['concentration']['value']
                            val = calculate_aqi_us(float(pm25_val))
                            us_aqi = str(val)
                            aqi_category = get_aqi_category_us(val)
                            break
                
                # Fallback for us_aqi and category
                if us_aqi == 'N/A' and final_local_aqi != 'N/A':
                     us_aqi = final_local_aqi
                     if aqi_category == 'N/A': # Only use candidate category if US one wasn't set
                         aqi_category = aqi_category_candidate
                
                future_hourly_weathers: list[FutureHourlyWeatherItem] = []
                future_daily_weathers: list[FutureDailyWeatherItem] = []

                for index, hourly_data in enumerate(hourly_wea.hourly):
                    if index == 6:
                        break
                    time_val: int = datetime.fromisoformat(hourly_data.fx_time).hour
                    future_hourly_weathers.append(
                        FutureHourlyWeatherItem(
                            time=str(time_val),
                            icon=hourly_data.icon,
                            temp=hourly_data.temp
                        )
                    )

                for daily_data in daily_wea.daily:
                    date_obj = datetime.strptime(daily_data.fx_date, '%Y-%m-%d')
                    weekday_index: int = date_obj.weekday()
                    weekdays: list[str] = ['周一','周二','周三','周四','周五','周六','周日']
                    future_daily_weathers.append(
                        FutureDailyWeatherItem(
                            week_day=weekdays[weekday_index],
                            icon=daily_data.icon_day,
                            min_temp=daily_data.temp_min,
                            max_temp=daily_data.temp_max,
                            left_width=str(round((int(daily_data.temp_min) + 40) / 85 * 100)),
                            right_width=str(round((45 - int(daily_data.temp_max)) / 85 * 100)),
                        )
                    )

                weather_card_data: WeatherCardData = WeatherCardData(
                    location=location_n,
                    now_temp=now_wea.now.temp,
                    max_temp=daily_wea.daily[0].temp_max,
                    min_temp=daily_wea.daily[0].temp_min,
                    now_text=now_wea.now.text,
                    aqi=us_aqi,
                    aqi_us=us_aqi,
                    aqi_local=final_local_aqi,
                    air_category=aqi_category,
                    future_hourly_weather=future_hourly_weathers,
                    future_daily_weather=future_daily_weathers,
                )

                template_p: str = str(Path(__file__).parent / 'templates')
                template_n: str = 'weather_card.html.jinja2'

                await weather_rank.send('正在生成天气图……')
                weather_img: bytes = await template_element_to_pic(
                    template_p,
                    template_n,
                    templates={
                        'data': weather_card_data,
                        'custom_font_dir': font_dir.as_posix(),
                        'custom_en': custom_en_font_path.as_posix(),
                        'custom_zh': custom_zh_font_path.as_posix(),
                    },
                    element='.container',
                    wait=2,
                    omit_background=True,
                )

                msg3: UniMessage[Image] = UniMessage().image(raw=weather_img)
                await weather_rank.finish(msg3)

    if '订阅' in result.subcommands:
        m: str = await dbs.add_subscribed_group(id)
        await weather_rank.finish(m)

    if '取消订阅' in result.subcommands:
        _m: str = await dbs.remove_subscribed_group(id)
        await weather_rank.finish(_m)

