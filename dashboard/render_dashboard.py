#!/usr/bin/env python3
"""Render the Kindle Rebirth dashboard as a device-sized grayscale PNG."""

from __future__ import annotations

import json
import os
import sys
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from lunar_python import Solar
from PIL import Image, ImageDraw, ImageFont


ROOT = Path(__file__).resolve().parent
WIDTH, HEIGHT = 1072, 1448
BLACK, DARK, MID, LIGHT, WHITE = 0, 55, 120, 215, 255

FONT_REGULAR_CANDIDATES = (
    os.environ.get("DASHBOARD_FONT", ""),
    str(Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts" / "msyh.ttc"),
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJKsc-Regular.otf",
    "/System/Library/Fonts/PingFang.ttc",
    "/System/Library/Fonts/Hiragino Sans GB.ttc",
)
FONT_BOLD_CANDIDATES = (
    os.environ.get("DASHBOARD_FONT_BOLD", ""),
    str(Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts" / "msyhbd.ttc"),
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJKsc-Bold.otf",
    "/System/Library/Fonts/PingFang.ttc",
    "/System/Library/Fonts/Hiragino Sans GB.ttc",
)

WEATHER_TEXT = {
    0: "晴",
    1: "大致晴朗",
    2: "多云",
    3: "阴",
    45: "有雾",
    48: "雾凇",
    51: "小毛毛雨",
    53: "毛毛雨",
    55: "密集毛毛雨",
    56: "冻毛毛雨",
    57: "强冻毛毛雨",
    61: "小雨",
    63: "中雨",
    65: "大雨",
    66: "冻雨",
    67: "强冻雨",
    71: "小雪",
    73: "中雪",
    75: "大雪",
    77: "米雪",
    80: "阵雨",
    81: "中阵雨",
    82: "强阵雨",
    85: "阵雪",
    86: "强阵雪",
    95: "雷雨",
    96: "雷雨冰雹",
    99: "强雷雨冰雹",
}
WEEKDAYS = "一二三四五六日"


@dataclass
class HolidayPeriod:
    name: str
    start: date
    end: date
    days: int
    makeup_days: list[date]


def _font_path(candidates: tuple[str, ...]) -> str:
    for candidate in candidates:
        if candidate and Path(candidate).exists():
            return candidate
    raise FileNotFoundError("No CJK font found. Install fonts-noto-cjk or set DASHBOARD_FONT.")


FONT_REGULAR = _font_path(FONT_REGULAR_CANDIDATES)
FONT_BOLD = _font_path(FONT_BOLD_CANDIDATES)


def font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(FONT_BOLD if bold else FONT_REGULAR, size)


def get_json(url: str, params: dict[str, Any], timeout: int = 20) -> dict[str, Any]:
    query = urllib.parse.urlencode(params, doseq=True)
    request_url = f"{url}?{query}" if query else url
    request = urllib.request.Request(request_url, headers={"User-Agent": "kindle-rebirth-dashboard/1.0"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.load(response)


def fetch_weather(place: dict[str, Any]) -> dict[str, Any]:
    return get_json(
        "https://api.open-meteo.com/v1/forecast",
        {
            "latitude": place["latitude"],
            "longitude": place["longitude"],
            "timezone": place["timezone"],
            "forecast_days": 6,
            "current": [
                "temperature_2m",
                "apparent_temperature",
                "relative_humidity_2m",
                "weather_code",
                "wind_speed_10m",
            ],
            "daily": [
                "weather_code",
                "temperature_2m_max",
                "temperature_2m_min",
                "precipitation_probability_max",
            ],
        },
    )


def holiday_periods(days: list[dict[str, Any]], today: date) -> list[HolidayPeriod]:
    grouped: dict[tuple[int, str], dict[date, bool]] = {}
    for day in days:
        day_date = date.fromisoformat(day["date"])
        grouped.setdefault((day_date.year, day["name"]), {})[day_date] = day["isOffDay"]

    periods: list[HolidayPeriod] = []
    for (_, name), dates in grouped.items():
        off_days = sorted(day_date for day_date, is_off in dates.items() if is_off)
        if not off_days or off_days[-1] < today:
            continue
        makeup_days = sorted(day_date for day_date, is_off in dates.items() if not is_off)
        periods.append(HolidayPeriod(name, off_days[0], off_days[-1], len(off_days), makeup_days))
    return sorted(periods, key=lambda period: period.start)


def load_holidays(today: date) -> tuple[list[HolidayPeriod], str]:
    days: list[dict[str, Any]] = []
    unavailable_years: list[str] = []
    for year in (today.year, today.year + 1):
        try:
            data = get_json(f"https://cdn.jsdelivr.net/gh/NateScarlet/holiday-cn@master/{year}.json", {})
            if data.get("year") != year or not isinstance(data.get("days"), list):
                raise ValueError(f"Invalid holiday data for {year}")
            days.extend(data["days"])
        except (OSError, ValueError) as exc:
            print(f"Holiday data unavailable for {year}: {exc}", file=sys.stderr)
            unavailable_years.append(str(year))
    status = f"{'、'.join(unavailable_years)} 年安排尚未收录或暂不可用" if unavailable_years else ""
    return holiday_periods(days, today), status


def text_width(draw: ImageDraw.ImageDraw, text: str, text_font: ImageFont.FreeTypeFont) -> int:
    box = draw.textbbox((0, 0), text, font=text_font)
    return box[2] - box[0]


def fit_text(draw: ImageDraw.ImageDraw, text: str, max_width: int, text_font: ImageFont.FreeTypeFont) -> str:
    if text_width(draw, text, text_font) <= max_width:
        return text
    result = text
    while result and text_width(draw, result + "…", text_font) > max_width:
        result = result[:-1]
    return result.rstrip() + "…"


def section_title(draw: ImageDraw.ImageDraw, y: int, title: str, detail: str = "") -> None:
    draw.text((48, y), title, fill=BLACK, font=font(38, True))
    if detail:
        detail_font = font(23)
        draw.text((WIDTH - 48 - text_width(draw, detail, detail_font), y + 11), detail, fill=MID, font=detail_font)
    draw.line((48, y + 56, WIDTH - 48, y + 56), fill=BLACK, width=3)


def header_date_label(now: datetime) -> str:
    lunar = Solar.fromYmd(now.year, now.month, now.day).getLunar()
    lunar_date = f"{lunar.getYearInGanZhi()}年{lunar.getMonthInChinese()}月{lunar.getDayInChinese()}"
    return f"{now.month}月{now.day}日星期{WEEKDAYS[now.weekday()]} · {lunar_date}"


def draw_header(draw: ImageDraw.ImageDraw, now: datetime) -> None:
    draw.rectangle((0, 0, WIDTH, 174), fill=BLACK)
    draw.text((WIDTH // 2, 64), header_date_label(now), fill=WHITE, font=font(58, True), anchor="mm")
    progress = f"第 {now.timetuple().tm_yday} 天 · 第 {now.isocalendar().week} 周"
    draw.text((WIDTH // 2, 132), progress, fill=LIGHT, font=font(32), anchor="mm")


def solar_term_label(now: datetime) -> str:
    china_now = now.astimezone(ZoneInfo("Asia/Shanghai"))
    solar = Solar.fromYmdHms(
        china_now.year, china_now.month, china_now.day, china_now.hour, china_now.minute, china_now.second
    )
    return solar.getLunar().getPrevJieQi().getName()


def draw_weather(
    draw: ImageDraw.ImageDraw,
    y: int,
    weather_data: list[tuple[dict[str, Any], dict[str, Any]]],
    now: datetime,
) -> int:
    section_title(draw, y, "天气", "未来 5 日")
    top = y + 70
    card_gap, card_w, card_h = 22, WIDTH - 96, 340
    for index, (place, data) in enumerate(weather_data):
        x = 48 + index * (card_w + card_gap)
        draw.rounded_rectangle((x, top, x + card_w, top + card_h), radius=18, outline=LIGHT, width=3)
        current = data["current"]
        daily = data["daily"]
        condition = WEATHER_TEXT.get(int(current["weather_code"]), "未知")
        draw.text((x + 24, top + 14), place["name"], fill=BLACK, font=font(33, True))
        draw.text((x + 22, top + 56), f"{round(current['temperature_2m'])}°", fill=BLACK, font=font(72, True))
        draw.text((x + 230, top + 64), condition, fill=DARK, font=font(31, True))
        draw.text(
            (x + 230, top + 111),
            f"体感 {round(current['apparent_temperature'])}°  湿度 {round(current['relative_humidity_2m'])}%",
            fill=MID,
            font=font(24, True),
        )
        draw.text(
            (x + card_w - 24, top + 157 / 2),
            solar_term_label(now),
            fill=BLACK,
            font=font(72, True),
            anchor="rm",
        )
        draw.line((x + 22, top + 157, x + card_w - 22, top + 157), fill=LIGHT, width=2)
        day_w = (card_w - 44) / 5
        for day_index in range(1, 6):
            day_date = date.fromisoformat(daily["time"][day_index])
            dx = x + 22 + (day_index - 1) * day_w
            center_x = dx + day_w / 2
            if day_index > 1:
                draw.line((dx, top + 177, dx, top + 316), fill=LIGHT, width=2)
            draw.text(
                (center_x, top + 174),
                f"{day_date.month}/{day_date.day} 周{WEEKDAYS[day_date.weekday()]}",
                fill=DARK,
                font=font(23, True),
                anchor="mt",
            )
            daily_condition = WEATHER_TEXT.get(int(daily["weather_code"][day_index]), "未知")
            draw.text(
                (center_x, top + 211),
                fit_text(draw, daily_condition, int(day_w - 20), font(25, True)),
                fill=DARK,
                font=font(25, True),
                anchor="mt",
            )
            draw.text(
                (center_x, top + 250),
                f"{round(daily['temperature_2m_max'][day_index])}°/{round(daily['temperature_2m_min'][day_index])}°",
                fill=BLACK,
                font=font(30, True),
                anchor="mt",
            )
            rain = daily["precipitation_probability_max"][day_index]
            rain_label = f"降水 {round(rain)}%" if rain is not None else "降水 —"
            draw.text((center_x, top + 295), rain_label, fill=MID, font=font(20, True), anchor="mt")
    return top + card_h


def draw_holidays(
    draw: ImageDraw.ImageDraw,
    y: int,
    holidays: list[HolidayPeriod],
    today: date,
    status: str,
) -> int:
    section_title(draw, y, "中国节假日", "已公布放假及调休安排")
    row_y = y + 70
    if not holidays:
        draw.text((55, row_y + 20), "暂无已收录的后续假期", fill=MID, font=font(27))
        row_y += 65

    visible_holidays = holidays[:7]
    for index, holiday in enumerate(visible_holidays):
        draw.text((54, row_y + 4), holiday.name, fill=BLACK, font=font(31, True))
        date_label = f"{holiday.start.year}年{holiday.start.month}月{holiday.start.day}日"
        if holiday.end != holiday.start:
            date_label += f"—{holiday.end.month}月{holiday.end.day}日"
        date_label += f" · {holiday.days}天"
        draw.text((230, row_y + 8), date_label, fill=DARK, font=font(25, True))
        countdown = f"还有 {(holiday.start - today).days} 天" if holiday.start > today else "假期中"
        draw.text((WIDTH - 48, row_y + 8), countdown, fill=DARK, font=font(25, True), anchor="rt")
        makeup_label = "无需补班"
        if holiday.makeup_days:
            makeup_label = "补班：" + "、".join(
                f"{day.month}月{day.day}日（周{WEEKDAYS[day.weekday()]}）" for day in holiday.makeup_days
            )
        draw.text((230, row_y + 47), makeup_label, fill=MID, font=font(22))
        if index < len(visible_holidays) - 1:
            draw.line((48, row_y + 83, WIDTH - 48, row_y + 83), fill=LIGHT, width=2)
        row_y += 89

    if status:
        draw.text((54, row_y + 8), status, fill=MID, font=font(23))
    return row_y


def main() -> int:
    config = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
    display_tz = ZoneInfo(config["display_timezone"])
    now = datetime.now(timezone.utc).astimezone(display_tz)

    weather_data: list[tuple[dict[str, Any], dict[str, Any]]] = []
    for place in config["weather"]:
        weather_data.append((place, fetch_weather(place)))
    holidays, holiday_status = load_holidays(now.date())

    image = Image.new("L", (WIDTH, HEIGHT), WHITE)
    draw = ImageDraw.Draw(image)
    draw_header(draw, now)
    weather_bottom = draw_weather(draw, 201, weather_data, now)
    draw_holidays(draw, weather_bottom + 29, holidays, now.date(), holiday_status)

    shanghai_generated = now.astimezone(ZoneInfo("Asia/Shanghai"))
    generated = shanghai_generated.strftime("数据生成于 %m-%d %H:%M（上海时间）")
    footer_font = font(23)
    draw.text((48, HEIGHT - 34), "数据：Open-Meteo · holiday-cn", fill=MID, font=footer_font)
    draw.text((WIDTH - 48 - text_width(draw, generated, footer_font), HEIGHT - 34), generated, fill=MID, font=footer_font)

    output_dir = Path(os.environ.get("OUTPUT_DIR", ROOT.parent / "public"))
    slug = os.environ.get("DASHBOARD_SLUG", "preview").strip("/") or "preview"
    output = output_dir / slug / "dashboard.png"
    output.parent.mkdir(parents=True, exist_ok=True)
    output_size = tuple(config.get("output_size", (WIDTH, HEIGHT)))
    image = image.resize(output_size, Image.Resampling.LANCZOS)
    image.save(output, format="PNG", optimize=True)
    print(output)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"Dashboard generation failed: {exc}", file=sys.stderr)
        raise
