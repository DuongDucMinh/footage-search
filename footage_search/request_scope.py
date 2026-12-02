"""Read explicit source and recording time from a Vietnamese appearance request."""

from datetime import date, datetime, time, timedelta, timezone
import re


_CLOCK = r"(?<![\w:])(?P<hour>\d{1,2})\s*(?P<unit>:|h|giờ)\s*(?P<minute>\d{1,2})?(?:\s+phút)?(?![\w:])"
_DAY = r"\b(?:ngày\s+)?(?:\d{4}-\d{2}-\d{2}|\d{1,2}/\d{1,2}/\d{4}|hôm nay|hôm qua|hôm kia)\b"
_ZONE = r"\b(?:theo\s+)?(?:UTC|GMT)\s*([+-])(\d{1,2})(?::?(\d{2}))?(?!\d)"
_UNRESOLVED = re.compile(
    r"\b(?:hôm qua|hôm nay|hôm kia|(?:sáng|trưa|chiều|tối)\s+(?:qua|nay)|"
    r"tuần (?:trước|này)|(?:ngày|lúc)\s+\d|\d+\s+phút\s+(?:trước|qua)|"
    r"\d{1,2}/\d{1,2}(?![\d/]))\b", re.I,
)


def _sources(text, clips):
    aliases = {}
    for row in clips:
        values = {"area": (row["area"],), "camera": (row["camera"], row.get("camera_name")),
                  "clip": (row["label"], row["clip_id"])}
        for kind, names in values.items():
            for alias in filter(None, names):
                by_kind = aliases.setdefault(alias.casefold(), {})
                by_kind.setdefault(kind, set()).add(row["clip_id"])

    def resolve(match):
        entries = aliases[match["name"].casefold()]
        kind = match.groupdict().get("kind")
        if kind:
            kind = {"camera": "camera", "cam": "camera", "clip": "clip", "video": "clip",
                    "khu": "area", "khu vực": "area"}.get(kind.casefold())
        selected = entries.get(kind, set()) if kind else set().union(*entries.values())
        if not selected:
            raise ValueError("Hãy ghi đúng tên camera, khu vực hoặc clip trong kho.")
        return selected

    if not aliases:
        return text, None

    names = "|".join(map(re.escape, sorted(aliases, key=len, reverse=True)))
    source = rf'[“"]?(?P<name>{names})[”"]?(?![\w/-]|\.[\w])'
    prefix = r"(?:(?:ở|tại|trong)\s+)?(?:các\s+)?(?P<kind>camera|cam|khu vực|khu|địa điểm|clip|video)"
    prefix = rf"(?:{prefix}|ở|tại|trong)(?:\s*[:#]\s*|\s+)"
    typed = re.compile(rf"(?<!\w){prefix}{source}", re.I)
    continuation = re.compile(rf"\s*(?:,\s*(?:(?:và|hoặc)\s+)?|(?:và|hoặc)\s+)(?:{prefix})?{source}", re.I)
    codes = {row["camera"] for row in clips
             if re.fullmatch(r"[A-Za-z]+[-_]?\d+[\w-]*", row["camera"])}
    bare = re.compile(r"(?<![\w/-])(?P<name>" +
                      "|".join(map(re.escape, sorted(codes, key=len, reverse=True))) +
                      r")(?![\w/-]|\.[\w])", re.I) if codes else None

    spans = []
    selected = None
    cursor = 0
    while True:
        matches = [typed.search(text, cursor), bare.search(text, cursor) if bare else None]
        first = min((match for match in matches if match), key=lambda match: match.start(), default=None)
        if first is None:
            break
        group = set(resolve(first))
        cursor = first.end()
        while following := continuation.match(text, cursor):
            group.update(resolve(following))
            cursor = following.end()
        if re.match(
            r"\s+(?:và|hoặc)\s+(?!mặc\b|đội\b|đeo\b|cầm\b|mang\b|đi\b|"
            r"có\b|áo\b|quần\b|váy\b|mũ\b|giày\b|túi\b|ba lô\b|từ\b|lúc\b)\w",
            text[cursor:], re.I,
        ):
            raise ValueError("Có nguồn chưa xác định trong danh sách. Hãy ghi đúng tên camera, khu vực hoặc clip.")
        spans.append((first.start(), cursor))
        selected = group if selected is None else selected & group
    for start, end in reversed(spans):
        text = text[:start] + " " + text[end:]
    if selected == set():
        raise ValueError("Các camera, khu vực hoặc clip trong yêu cầu không giao nhau.")
    return text, selected


def _day(value, today):
    value = re.sub(r"^ngày\s+", "", value, flags=re.I).casefold()
    if value.startswith("hôm"):
        return today - timedelta(days={"hôm nay": 0, "hôm qua": 1, "hôm kia": 2}[value])
    if "/" in value:
        day, month, year = map(int, value.split("/"))
        return date(year, month, day)
    return date.fromisoformat(value)


def _clock(value):
    if value["unit"] == ":" and value["minute"] is None:
        raise ValueError("Hãy ghi đủ giờ và phút, ví dụ 09:00.")
    return time(int(value["hour"]), int(value["minute"] or 0))


def _recording_window(text, local_time):
    # Resolve the timezone before relative dates, including the date across midnight.
    zones = list(re.finditer(_ZONE, text, re.I))
    if len(zones) > 1:
        raise ValueError("Hãy dùng một múi giờ cho khoảng thời gian trong yêu cầu.")
    zone = local_time.tzinfo
    if zones:
        match = zones[0]
        sign, hours, minutes = match.groups()
        if int(minutes or 0) >= 60:
            raise ValueError("Độ lệch múi giờ không hợp lệ.")
        offset = timedelta(hours=int(hours), minutes=int(minutes or 0))
        zone = timezone(offset if sign == "+" else -offset)
        text = text[:match.start()] + " " + text[match.end():]

    text = re.sub(r"\btừ\s+(\d{1,2})\s+(?=(?:đến|tới)\s+\d)", r"từ \1h ", text, flags=re.I)
    days = list(re.finditer(_DAY, text, re.I))
    clocks = list(re.finditer(_CLOCK, text, re.I))
    if len(days) > 2 or len(clocks) > 2 or len(days) == 2 and clocks:
        raise ValueError("Hãy ghi một khoảng ngày hoặc khoảng giờ trong cùng một ngày.")
    if not days:
        if clocks or zones or _UNRESOLVED.search(text):
            raise ValueError("Hãy ghi ngày cụ thể, hôm nay hoặc hôm qua kèm giờ ghi.")
        return text, None, None
    for pair in (days, clocks):
        if len(pair) == 2 and not re.search(r"\b(?:đến|tới)\b|[-–]", text[pair[0].end():pair[1].start()], re.I):
            raise ValueError("Hãy dùng “từ … đến …” để chỉ một khoảng thời gian.")

    today = local_time.astimezone(zone).date()
    first = _day(days[0][0], today)
    last = _day(days[-1][0], today)
    start = datetime.combine(first, time.min, zone)
    end = datetime.combine(last, time.max, zone)
    if len(clocks) == 2:
        start = datetime.combine(first, _clock(clocks[0]), zone)
        end = datetime.combine(last, _clock(clocks[1]), zone)
    elif clocks:
        clock = clocks[0]
        target = datetime.combine(first, _clock(clock), zone)
        before = text[:clock.start()]
        if re.search(r"\b(?:trước|đến)\s*$", before, re.I):
            end = target
        else:
            start = target
            if not re.search(r"\b(?:từ|sau)\s*$", before, re.I):
                end = target + timedelta(minutes=1 if clock["minute"] is not None else 60) - timedelta(microseconds=1)
    if start > end:
        raise ValueError("Giờ bắt đầu phải trước hoặc bằng giờ kết thúc.")

    for match in sorted([*days, *clocks], key=lambda x: x.start(), reverse=True):
        text = text[:match.start()] + " " + text[match.end():]
    if _UNRESOLVED.search(text):
        raise ValueError("Chưa xác định được toàn bộ khoảng ngày và giờ trong yêu cầu.")
    return text, start, end


def read_request(query, clips, local_time):
    text = re.sub(r"\b(?:ở |tại |trong )?tất cả (?:các )?(?:khu vực|camera)\b", " ", query, flags=re.I)
    text, source_ids = _sources(text, clips)
    if re.search(r'\b(?:camera|cam|khu vực|địa điểm|clip|video)\s*[:#]?\s*[“"]?[\w-]+', text, re.I):
        raise ValueError("Hãy ghi đúng tên camera, khu vực hoặc clip trong kho.")
    text, start, end = _recording_window(text, local_time)
    # Remove connectors left behind by extracted scope, not conjunctions between attributes.
    text = re.sub(r"(?:[\s,.;]+(?:từ|đến|tới|lúc|vào|sau|trước|tại|ở|trong)\b)+[\s,.;]*$",
                  "", text, flags=re.I)
    if re.search(
        r"\b(?:ở|tại|trong)\s+(?!(?:vùng|phần|tay|cổ|vai|ngực|lưng|eo|hông|đầu|chân|"
        r"túi|miệng|bên trái|bên phải)\b)[“\"]?\w", text, re.I,
    ):
        raise ValueError("Chưa xác định được địa điểm trong câu. Hãy ghi đúng tên camera hoặc khu vực trong kho.")
    return " ".join(text.strip(" ,.;").split()), source_ids, start, end
