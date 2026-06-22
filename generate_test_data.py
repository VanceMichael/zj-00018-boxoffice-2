#!/usr/bin/env python3
import csv
import random
from datetime import datetime, timedelta
import os

random.seed(42)

FILMS = [
    ("龙凤奇缘", "2026-06-10", 35.0, 55.0),
    ("星河迷航", "2026-06-12", 40.0, 65.0),
    ("江南烟雨", "2026-06-13", 30.0, 50.0),
    ("极速营救", "2026-06-11", 25.0, 45.0),
    ("童心未泯", "2026-06-10", 28.0, 48.0),
]

CINEMAS = [
    "万达影城（CBD店）",
    "百老汇影城（万象城店）",
    "CGV影城（合生汇店）",
    "博纳国际影城（悠唐店）",
    "首都电影院（西单店）",
    "金逸影城（朝阳大悦城店）",
    "耀莱成龙影城（五棵松店）",
    "华谊兄弟影院（望京店）",
]

DATES = [
    "2026-06-08", "2026-06-09",
    "2026-06-10", "2026-06-11", "2026-06-12",
    "2026-06-13", "2026-06-14", "2026-06-15", "2026-06-16",
]

TIMES = [
    "09:30:00", "10:15:00", "11:00:00", "12:30:00", "13:45:00",
    "14:30:00", "15:15:00", "16:00:00", "17:30:00", "18:45:00",
    "19:30:00", "20:15:00", "21:00:00", "22:30:00",
]

SALE_TYPES = ["normal", "normal", "normal", "normal", "normal", "presale", "presale", "refund"]


def generate_normal_records(count: int = 200):
    records = []
    for _ in range(count):
        film, release_date, min_p, max_p = random.choice(FILMS)
        cinema = random.choice(CINEMAS)
        date = random.choice(DATES)
        time = random.choice(TIMES)
        show_time = f"{date} {time}"
        ticket_price = round(random.uniform(min_p, max_p), 2)
        ticket_count = random.randint(1, 8)
        sale_type = random.choice(SALE_TYPES)

        if sale_type == "presale":
            release_dt = datetime.strptime(release_date, "%Y-%m-%d").date()
            show_dt = datetime.strptime(date, "%Y-%m-%d").date()
            if show_dt < release_dt - timedelta(days=3) or show_dt > release_dt + timedelta(days=5):
                sale_type = "normal"

        if sale_type == "refund":
            ticket_count = random.randint(1, 3)

        records.append([film, cinema, show_time, ticket_price, ticket_count, sale_type])
    return records


def generate_error_records(count: int = 50):
    records = []
    for _ in range(count):
        error_type = random.randint(0, 7)
        film, release_date, min_p, max_p = random.choice(FILMS)
        cinema = random.choice(CINEMAS)
        date = random.choice(DATES)
        time = random.choice(TIMES)
        show_time = f"{date} {time}"
        ticket_price = round(random.uniform(min_p, max_p), 2)
        ticket_count = random.randint(1, 8)

        if error_type == 0:
            ticket_price = -round(random.uniform(10, 50), 2)
        elif error_type == 1:
            ticket_count = 0
        elif error_type == 2:
            ticket_count = -random.randint(1, 5)
        elif error_type == 3:
            film = "无名电影"
        elif error_type == 4:
            show_time = "2026/13/40 25:70:80"
        elif error_type == 5:
            film = ""
        elif error_type == 6:
            show_time = "invalid-date"
        elif error_type == 7:
            ticket_price = "abc"

        records.append([film, cinema, show_time, ticket_price, ticket_count, "normal"])
    return records


def write_csv(filepath, records):
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    with open(filepath, 'w', encoding='utf-8-sig', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(["影片", "影院", "场次时间", "票价", "出票张数", "销售类型"])
        for r in records:
            writer.writerow(r)


if __name__ == "__main__":
    print("▶ 生成测试数据...")

    normal_records = generate_normal_records(400)
    write_csv("data/sales/duanwu_normal.csv", normal_records)
    print(f"  ✓ 正常数据: data/sales/duanwu_normal.csv ({len(normal_records)} 条)")
    presale_cnt = sum(1 for r in normal_records if r[5] == "presale")
    refund_cnt = sum(1 for r in normal_records if r[5] == "refund")
    print(f"    - 正场: {len(normal_records) - presale_cnt - refund_cnt} 条")
    print(f"    - 预售: {presale_cnt} 条")
    print(f"    - 退票: {refund_cnt} 条")

    error_records = generate_error_records(50)
    write_csv("data/sales/duanwu_with_errors.csv", normal_records + error_records)
    print(f"  ✓ 含错误数据: data/sales/duanwu_with_errors.csv ({len(normal_records + error_records)} 条, 含 {len(error_records)} 条错误)")

    normal_records2 = generate_normal_records(150)
    write_csv("data/sales/duanwu_day1.csv", normal_records2)
    print(f"  ✓ 额外数据: data/sales/duanwu_day1.csv ({len(normal_records2)} 条)")

    total = sum(r[3] * r[4] for r in normal_records if isinstance(r[3], (int, float)) and isinstance(r[4], (int, float)))
    print(f"\n  正常数据总票房: {total:,.2f} 元")
    print("✓ 测试数据生成完成!")
