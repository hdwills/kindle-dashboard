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


def ink_box(draw: ImageDraw.ImageDraw, text: str, text_font: ImageFont.FreeTypeFont) -> tuple[int, int, int, int]:
    return draw.textbbox((0, 0), text, font=text_font)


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
    month_text = f"{now.month:02d}"
    day_text = f"{now.day:02d}"
    slash_text = "/"
    num_font = font(154, True)
    slash_font = font(102)
    m_box = ink_box(draw, month_text, num_font)
    d_box = ink_box(draw, day_text, num_font)
    s_box = ink_box(draw, slash_text, slash_font)
    gap = 26
    m_w = m_box[2] - m_box[0]
    d_w = d_box[2] - d_box[0]
    s_w = s_box[2] - s_box[0]
    total_w = m_w + gap + s_w + gap + d_w
    start_x = (WIDTH - total_w) // 2
    num_top_y = 114
    num_origin_y = num_top_y - min(m_box[1], d_box[1])
    num_center_y = num_origin_y + (min(m_box[1], d_box[1]) + max(m_box[3], d_box[3])) / 2
    slash_origin_y = round(num_center_y - (s_box[1] + s_box[3]) / 2)

    draw.text((start_x - m_box[0], num_origin_y), month_text, fill=BLACK, font=num_font)
    draw.text((start_x + m_w + gap - s_box[0], slash_origin_y), slash_text, fill=BLACK, font=slash_font)
    draw.text((start_x + m_w + gap + s_w + gap - d_box[0], num_origin_y), day_text, fill=BLACK, font=num_font)

    lunar = Solar.fromYmd(now.year, now.month, now.day).getLunar()
    lunar_label = f"农历{lunar.getMonthInChinese()}月{lunar.getDayInChinese()} · {solar_term_label(now)}"
    draw.text((WIDTH // 2, 250), lunar_label, fill=BLACK, font=font(32), anchor="mt")
    draw.line((MARGIN, 304, WIDTH - MARGIN, 304), fill=BLACK, width=4)


def temperature_range(daily: dict[str, Any], index: int) -> str:
    return f"{round(daily['temperature_2m_min'][index])}°–{round(daily['temperature_2m_max'][index])}°"


def draw_weather(
    draw: ImageDraw.ImageDraw,
    weather_data: list[tuple[dict[str, Any], dict[str, Any]]],
) -> None:
    place, data = weather_data[0]
    current, daily = data["current"], data["daily"]
    draw.text(
        (MARGIN, 332), place["name"], fill=BLACK,
        font=fitted_font(draw, place["name"], 32, WIDTH - MARGIN * 2), anchor="lt",
    )
    temp_num = f"{round(current['temperature_2m'])}"
    temp_font = fitted_font(draw, temp_num, 158, 300, True)
    deg_font = font(round(temp_font.size * 0.56))
    t_box = ink_box(draw, temp_num, temp_font)
    deg_box = ink_box(draw, "°", deg_font)
    temp_top_y = 398
    temp_origin_x = MARGIN - t_box[0]
    temp_origin_y = temp_top_y - t_box[1]
    deg_origin_x = MARGIN + (t_box[2] - t_box[0]) + 6 - deg_box[0]
    deg_origin_y = temp_top_y - 4 - deg_box[1]
    draw.text((temp_origin_x, temp_origin_y), temp_num, fill=BLACK, font=temp_font)
    draw.text((deg_origin_x, deg_origin_y), "°", fill=BLACK, font=deg_font)

    condition = WEATHER_TEXT.get(int(current["weather_code"]), "未知")
    cond_font = fitted_font(draw, condition, 58, 306, True)
    cond_box = ink_box(draw, condition, cond_font)
    draw.text((WIDTH - MARGIN - cond_box[2], temp_top_y - cond_box[1]), condition, fill=BLACK, font=cond_font)

    today_range = f"今日 {temperature_range(daily, 0)}"
    range_font = fitted_font(draw, today_range, 34, 306, True)
    range_box = ink_box(draw, today_range, range_font)
    temp_bottom_y = temp_origin_y + t_box[3]
    draw.text((WIDTH - MARGIN - range_box[2], temp_bottom_y - range_box[3]), today_range, fill=BLACK, font=range_font)

    apparent = f"体感 {round(current['apparent_temperature'])}°"
    rain = daily["precipitation_probability_max"][0]
    rain_label = f"今日降水 {round(rain)}%" if rain is not None else "今日降水 —"
    draw.text((MARGIN, 548), apparent, fill=BLACK, font=font(30), anchor="lt")
    draw.text((WIDTH - MARGIN, 548), rain_label, fill=BLACK, font=font(30), anchor="rt")

    for day_index, label in enumerate(("明天", "后天"), start=1):
        row_mid = 638 + (day_index - 1) * 74
        day_font = font(36)
        cond_text = WEATHER_TEXT.get(int(daily["weather_code"][day_index]), "未知")
        row_cond_font = fitted_font(draw, cond_text, 36, 218)
        forecast_range = temperature_range(daily, day_index)
        forecast_font = fitted_font(draw, forecast_range, 42, 290, True)

        day_box = ink_box(draw, label, day_font)
        row_cond_box = ink_box(draw, cond_text, row_cond_font)
        fc_box = ink_box(draw, forecast_range, forecast_font)

        draw.text((MARGIN - day_box[0], round(row_mid - (day_box[1] + day_box[3]) / 2)), label, fill=BLACK, font=day_font)
        draw.text((170 - row_cond_box[0], round(row_mid - (row_cond_box[1] + row_cond_box[3]) / 2)), cond_text, fill=BLACK, font=row_cond_font)
        draw.text((WIDTH - MARGIN - fc_box[2], round(row_mid - (fc_box[1] + fc_box[3]) / 2)), forecast_range, fill=BLACK, font=forecast_font)

    draw.line((MARGIN, 756, WIDTH - MARGIN, 756), fill=BLACK, width=4)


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
        title_font = fitted_font(draw, title, 48, 370, True)
        title_box = ink_box(draw, title, title_font)
        if holiday.start > today:
            days_str = str((holiday.start - today).days)
            unit_str = "天"
            unit_font = font(36)
            unit_box = ink_box(draw, unit_str, unit_font)
            unit_gap = 10
            max_days_w = 286 - (unit_box[2] - unit_box[0]) - unit_gap
            days_font = fitted_font(draw, days_str, 88, max_days_w, True)
            days_box = ink_box(draw, days_str, days_font)

            baseline_bottom = 852
            unit_x = WIDTH - MARGIN - unit_box[2]
            days_x = WIDTH - MARGIN - (unit_box[2] - unit_box[0]) - unit_gap - days_box[2]
            draw.text((MARGIN - title_box[0], baseline_bottom - title_box[3]), title, fill=BLACK, font=title_font)
            draw.text((days_x, baseline_bottom - days_box[3]), days_str, fill=BLACK, font=days_font)
            draw.text((unit_x, baseline_bottom - unit_box[3]), unit_str, fill=BLACK, font=unit_font)
        else:
            draw.text((MARGIN - title_box[0], 796 - title_box[1]), title, fill=BLACK, font=title_font)

        date_label = f"{holiday.start.year}.{holiday.start.month:02d}.{holiday.start.day:02d}"
        if holiday.end != holiday.start:
            date_label += f"–{holiday.end.month:02d}.{holiday.end.day:02d}"
        date_label += f" · 休 {holiday.days} 天"
        draw.text(
            (MARGIN, 878), date_label, fill=BLACK,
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
            (MARGIN, 922), reminder, fill=BLACK,
            font=fitted_font(draw, reminder, 30, WIDTH - MARGIN * 2, True), anchor="lt",
        )
    if status:
        draw.text(
            (MARGIN, 956), status, fill=BLACK,
            font=fitted_font(draw, status, 18, WIDTH - MARGIN * 2), anchor="lt",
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
    draw.line((MARGIN, HEIGHT - 54, WIDTH - MARGIN, HEIGHT - 54), fill=BLACK, width=1)
    draw.text((MARGIN, HEIGHT - 20), "Open-Meteo · holiday-cn", fill=BLACK, font=font(18), anchor="lb")
    draw.text((WIDTH - MARGIN, HEIGHT - 20), generated, fill=BLACK, font=font(20), anchor="rb")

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
