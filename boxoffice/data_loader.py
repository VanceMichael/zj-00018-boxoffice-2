import os
import csv
from datetime import datetime, date
from typing import List, Optional, Tuple, Dict, Set
from .models import SaleRecord, SaleType, ProcessingStats, FilmShareRule

TIME_FORMATS = [
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%d %H:%M",
    "%Y/%m/%d %H:%M:%S",
    "%Y/%m/%d %H:%M",
    "%Y.%m.%d %H:%M:%S",
    "%Y.%m.%d %H:%M",
]


def parse_time(time_str: str) -> Optional[datetime]:
    time_str = time_str.strip()
    for fmt in TIME_FORMATS:
        try:
            return datetime.strptime(time_str, fmt)
        except ValueError:
            continue
    return None


def parse_sale_type(type_str: str) -> SaleType:
    type_str = (type_str or "").strip().lower()
    if type_str in ("presale", "预售", "pre_sale", "pre"):
        return SaleType.PRESALE
    elif type_str in ("refund", "退票", "退款"):
        return SaleType.REFUND
    return SaleType.NORMAL


def load_sales_data(
    sales_dir: str,
    rules: Dict[str, FilmShareRule],
    film_filter: Optional[List[str]] = None,
    cinema_filter: Optional[List[str]] = None,
    date_start: Optional[datetime] = None,
    date_end: Optional[datetime] = None,
) -> Tuple[List[SaleRecord], ProcessingStats]:

    records: List[SaleRecord] = []
    stats = ProcessingStats()
    known_films = set(rules.keys()) if rules else set()

    film_set = set(film_filter) if film_filter else None
    cinema_set = set(cinema_filter) if cinema_filter else None

    if not os.path.isdir(sales_dir):
        raise FileNotFoundError(f"售票流水目录不存在: {sales_dir}")

    for filename in sorted(os.listdir(sales_dir)):
        if not filename.endswith('.csv'):
            continue
        filepath = os.path.join(sales_dir, filename)
        _process_file(filepath, known_films, film_set, cinema_set,
                      date_start, date_end, records, stats)

    stats.valid_records = len(records)
    for r in records:
        if r.sale_type == SaleType.NORMAL:
            stats.normal_records += 1
        elif r.sale_type == SaleType.PRESALE:
            stats.presale_records += 1
        elif r.sale_type == SaleType.REFUND:
            stats.refund_records += 1
    return records, stats


def _process_file(
    filepath: str,
    known_films: Set[str],
    film_set: Optional[Set[str]],
    cinema_set: Optional[Set[str]],
    date_start: Optional[datetime],
    date_end: Optional[datetime],
    records: List[SaleRecord],
    stats: ProcessingStats,
):
    filename = os.path.basename(filepath)
    with open(filepath, 'r', encoding='utf-8-sig') as f:
        reader = csv.DictReader(f)
        for row_num, row in enumerate(reader, start=2):
            stats.total_records += 1
            raw_line = ','.join([str(v) for v in row.values()])

            film = row.get('影片', '').strip()
            cinema = row.get('影院', '').strip()
            show_time_str = row.get('场次时间', '').strip()
            ticket_price_str = row.get('票价', '').strip()
            ticket_count_str = row.get('出票张数', '').strip()
            sale_type_str = row.get('销售类型', '').strip()

            valid, reason = _validate_basic_fields(
                film, cinema, show_time_str, ticket_price_str, ticket_count_str,
                known_films, row_num, filename
            )
            if not valid:
                stats.add_skip(reason)
                continue

            show_time = parse_time(show_time_str)
            if show_time is None:
                stats.add_skip(f"时间格式错误: {show_time_str} (文件:{filename}, 行:{row_num})")
                continue

            try:
                ticket_price = float(ticket_price_str)
                ticket_count = int(ticket_count_str)
            except (ValueError, TypeError):
                stats.add_skip(f"数值格式错误 (文件:{filename}, 行:{row_num})")
                continue

            sale_type = parse_sale_type(sale_type_str)

            valid, reason = _validate_values(
                ticket_price, ticket_count, film, show_time, sale_type,
                date_start, date_end, film_set, cinema_set,
                row_num, filename, cinema
            )
            if not valid:
                if reason:
                    stats.add_skip(reason)
                continue

            record = SaleRecord(
                film=film,
                cinema=cinema,
                show_time=show_time,
                ticket_price=ticket_price,
                ticket_count=ticket_count,
                sale_type=sale_type,
                raw_line=raw_line,
                source_file=filename,
                row_number=row_num
            )
            records.append(record)


def _validate_basic_fields(
    film: str, cinema: str, show_time_str: str,
    ticket_price_str: str, ticket_count_str: str,
    known_films: Set[str], row_num: int, filename: str
) -> Tuple[bool, Optional[str]]:
    if not film:
        return False, f"影片名称为空 (文件:{filename}, 行:{row_num})"
    if not cinema:
        return False, f"影院名称为空 (文件:{filename}, 行:{row_num})"
    if not show_time_str:
        return False, f"场次时间为空 (文件:{filename}, 行:{row_num})"
    if not ticket_price_str:
        return False, f"票价为空 (文件:{filename}, 行:{row_num})"
    if not ticket_count_str:
        return False, f"出票张数为空 (文件:{filename}, 行:{row_num})"
    if known_films and film not in known_films:
        return False, f"影片未配置分账规则: {film} (文件:{filename}, 行:{row_num})"
    return True, None


def _validate_values(
    ticket_price: float, ticket_count: int, film: str,
    show_time: datetime, sale_type: SaleType,
    date_start: Optional[datetime], date_end: Optional[datetime],
    film_set: Optional[Set[str]], cinema_set: Optional[Set[str]],
    row_num: int, filename: str, cinema: str
) -> Tuple[bool, Optional[str]]:
    if ticket_price < 0 and sale_type != SaleType.REFUND:
        return False, f"票价为负: {ticket_price} (文件:{filename}, 行:{row_num})"
    if ticket_count == 0:
        return False, f"出票数为零 (文件:{filename}, 行:{row_num})"
    if ticket_count < 0 and sale_type != SaleType.REFUND:
        return False, f"出票数为负: {ticket_count} (文件:{filename}, 行:{row_num})"

    if film_set and film not in film_set:
        return False, None
    if cinema_set and cinema not in cinema_set:
        return False, None
    if date_start and show_time < date_start:
        return False, None
    if date_end and show_time > date_end:
        return False, None

    return True, None


def detect_cross_day_refunds(records: List[SaleRecord], stats: ProcessingStats, rules: Dict[str, FilmShareRule]) -> None:
    normal_sales_by_film_cinema: Dict[Tuple[str, str], List[SaleRecord]] = {}
    for r in records:
        if r.sale_type != SaleType.REFUND:
            key = (r.film, r.cinema)
            if key not in normal_sales_by_film_cinema:
                normal_sales_by_film_cinema[key] = []
            normal_sales_by_film_cinema[key].append(r)

    for r in records:
        if r.sale_type != SaleType.REFUND:
            continue
        key = (r.film, r.cinema)
        related = normal_sales_by_film_cinema.get(key, [])
        if related:
            show_dates = {s.show_time.date() for s in related}
            if r.show_time.date() not in show_dates and len(show_dates) > 0:
                stats.cross_day_refund_count += 1
