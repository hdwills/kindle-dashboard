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
WIDTH, HEIGHT = 758, 1024
MARGIN = 36
BLACK, WHITE = 0, 255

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
            "forecast_days": 3,
            "current": ["temperature_2m", "apparent_temperature", "weather_code"],
            "daily": [
                "weather_code", "temperature_2m_max", "temperature_2m_min",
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
        if not off_days or max(dates) < today:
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


def fitted_font(
    draw: ImageDraw.ImageDraw, text: str, size: int, max_width: int, bold: bool = False
) -> ImageFont.FreeTypeFont:
    text_font = font(size, bold)
    while size > 1 and text_width(draw, text, text_font) > max_width:
        size -= 1
        text_font = font(size, bold)
    return text_font


def solar_term_label(now: datetime) -> str:
    china_now = now.astimezone(ZoneInfo("Asia/Shanghai"))
    solar = Solar.fromYmdHms(
        china_now.year, china_now.month, china_now.day, china_now.hour, china_now.minute, china_now.second
    )
    return solar.getLunar().getPrevJieQi().getName()


def draw_header(draw: ImageDraw.ImageDraw, now: datetime) -> None:
    draw.text((MARGIN, 34), f"{now.year} 年", fill=BLACK, font=font(32), anchor="lt")
    draw.text(
        (WIDTH - MARGIN, 29), f"星期{WEEKDAYS[now.weekday()]}",
        fill=BLACK, font=font(44, True), anchor="rt",
    )
    date_label = f"{now.month:02d} / {now.day:02d}"
    draw.text(
        (WIDTH // 2, 105), date_label, fill=BLACK,
        font=fitted_font(draw, date_label, 154, WIDTH - MARGIN * 2, True), anchor="mt",
    )
    lunar = Solar.fromYmd(now.year, now.month, now.day).getLunar()
    lunar_label = f"农历{lunar.getMonthInChinese()}月{lunar.getDayInChinese()} · {solar_term_label(now)}"
    draw.text((WIDTH // 2, 251), lunar_label, fill=BLACK, font=font(32), anchor="mt")
    draw.line((MARGIN, 304, WIDTH - MARGIN, 304), fill=BLACK, width=4)


def temperature_range(daily: dict[str, Any], index: int) -> str:
    return f"{round(daily['temperature_2m_min'][index])}°—{round(daily['temperature_2m_max'][index])}°"


def draw_weather(
    draw: ImageDraw.ImageDraw,
    weather_data: list[tuple[dict[str, Any], dict[str, Any]]],
) -> None:
    place, data = weather_data[0]
    current, daily = data["current"], data["daily"]
    draw.text(
        (MARGIN, 333), place["name"], fill=BLACK,
        font=fitted_font(draw, place["name"], 32, WIDTH - MARGIN * 2), anchor="lt",
    )
    temperature = f"{round(current['temperature_2m'])}°"
    draw.text(
        (MARGIN - 5, 390), temperature, fill=BLACK,
        font=fitted_font(draw, temperature, 158, 350, True), anchor="lt",
    )
    condition = WEATHER_TEXT.get(int(current["weather_code"]), "未知")
    draw.text(
        (WIDTH - MARGIN, 392), condition, fill=BLACK,
        font=fitted_font(draw, condition, 56, 306, True), anchor="rt",
    )
    today_range = f"今日 {temperature_range(daily, 0)}"
    draw.text(
        (WIDTH - MARGIN, 478), today_range, fill=BLACK,
        font=fitted_font(draw, today_range, 34, 306, True), anchor="rt",
    )
    apparent = f"体感 {round(current['apparent_temperature'])}°"
    rain = daily["precipitation_probability_max"][0]
    rain_label = f"今日降水 {round(rain)}%" if rain is not None else "今日降水 —"
    draw.text((MARGIN, 550), apparent, fill=BLACK, font=font(30), anchor="lt")
    draw.text((WIDTH - MARGIN, 550), rain_label, fill=BLACK, font=font(30), anchor="rt")
    for day_index, label in enumerate(("明天", "后天"), start=1):
        row_top = 619 + (day_index - 1) * 75
        condition = WEATHER_TEXT.get(int(daily["weather_code"][day_index]), "未知")
        draw.text((MARGIN, row_top), label, fill=BLACK, font=font(38, True), anchor="lt")
        draw.text(
            (190, row_top + 3), condition, fill=BLACK,
            font=fitted_font(draw, condition, 36, 218, True), anchor="lt",
        )
        forecast_range = temperature_range(daily, day_index)
        draw.text(
            (WIDTH - MARGIN, row_top), forecast_range, fill=BLACK,
            font=fitted_font(draw, forecast_range, 42, 290, True), anchor="rt",
        )
    draw.line((MARGIN, 757, WIDTH - MARGIN, 757), fill=BLACK, width=4)


def draw_holidays(
    draw: ImageDraw.ImageDraw,
    holidays: list[HolidayPeriod],
    today: date,
    status: str,
) -> None:
    holiday = next((period for period in holidays if period.end >= today), None)
    if holiday is None:
        draw.text((MARGIN, 798), "暂无后续假期安排", fill=BLACK, font=font(38, True), anchor="lt")
    else:
        title = f"距{holiday.name}" if holiday.start > today else f"{holiday.name}假期中"
        draw.text(
            (MARGIN, 800), title, fill=BLACK,
            font=fitted_font(draw, title, 48, 370, True), anchor="lt",
        )
        if holiday.start > today:
            countdown = f"{(holiday.start - today).days} 天"
            draw.text(
                (WIDTH - MARGIN, 785), countdown, fill=BLACK,
                font=fitted_font(draw, countdown, 80, 286, True), anchor="rt",
            )
        date_label = f"{holiday.start.year}.{holiday.start.month:02d}.{holiday.start.day:02d}"
        if holiday.end != holiday.start:
            date_label += f"—{holiday.end.month:02d}.{holiday.end.day:02d}"
        date_label += f" · 休 {holiday.days} 天"
        draw.text(
            (MARGIN, 875), date_label, fill=BLACK,
            font=fitted_font(draw, date_label, 30, WIDTH - MARGIN * 2), anchor="lt",
        )

    makeup_days = sorted({
        day for period in holidays for day in period.makeup_days if 0 <= (day - today).days <= 7
    })
    if makeup_days:
        makeup_day = makeup_days[0]
        label = "今天" if makeup_day == today else f"{makeup_day.month}月{makeup_day.day}日"
        reminder = f"补班提醒：{label} 星期{WEEKDAYS[makeup_day.weekday()]}"
        draw.text(
            (MARGIN, 919), reminder, fill=BLACK,
            font=fitted_font(draw, reminder, 32, WIDTH - MARGIN * 2, True), anchor="lt",
        )
    if status:
        draw.text(
            (MARGIN, 958), status, fill=BLACK,
            font=fitted_font(draw, status, 20, WIDTH - MARGIN * 2), anchor="lt",
        )


def main() -> int:
    config = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
    if len(config["weather"]) != 1:
        raise ValueError("The dashboard requires exactly one weather location.")
    display_tz = ZoneInfo(config["display_timezone"])
    now = datetime.now(timezone.utc).astimezone(display_tz)

    weather_data = [(place, fetch_weather(place)) for place in config["weather"]]
    holidays, holiday_status = load_holidays(now.date())

    image = Image.new("L", (WIDTH, HEIGHT), WHITE)
    draw = ImageDraw.Draw(image)
    draw_header(draw, now)
    draw_weather(draw, weather_data)
    draw_holidays(draw, holidays, now.date(), holiday_status)

    shanghai_generated = now.astimezone(ZoneInfo("Asia/Shanghai"))
    generated = shanghai_generated.strftime("%m-%d %H:%M 更新 · 上海时间")
    draw.text((MARGIN, HEIGHT - 21), "Open-Meteo · holiday-cn", fill=BLACK, font=font(18), anchor="lb")
    draw.text((WIDTH - MARGIN, HEIGHT - 21), generated, fill=BLACK, font=font(20), anchor="rb")

    output_dir = Path(os.environ.get("OUTPUT_DIR", ROOT.parent / "public"))
    slug = os.environ.get("DASHBOARD_SLUG", "preview").strip("/") or "preview"
    output = output_dir / slug / "dashboard.png"
    output.parent.mkdir(parents=True, exist_ok=True)
    output_size = tuple(config.get("output_size", (WIDTH, HEIGHT)))
    if output_size != image.size:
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
