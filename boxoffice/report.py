import os
import csv
from typing import Dict, List
from datetime import datetime
from .models import FilmSummary, PartySummary, ProcessingStats
from .accounting import get_cinema_details


def print_overview(
    film_summaries: Dict[str, FilmSummary],
    party_summaries: Dict[str, PartySummary],
    stats: ProcessingStats,
    use_guarantee: bool,
    date_start: datetime = None,
    date_end: datetime = None,
    film_filter: List[str] = None,
    cinema_filter: List[str] = None,
):
    print("=" * 80)
    print("  电 影 票 房 分 账 结 算 概 览")
    print("=" * 80)
    print()

    _print_filters(date_start, date_end, film_filter, cinema_filter, use_guarantee)
    _print_processing_stats(stats)
    print()
    _print_film_overview(film_summaries)
    print()
    _print_party_overview(party_summaries)
    print()
    _print_grand_total(film_summaries, party_summaries)
    print()
    print("=" * 80)


def _print_filters(date_start, date_end, film_filter, cinema_filter, use_guarantee):
    print("【结算条件】")
    if date_start or date_end:
        date_str = f"{date_start.strftime('%Y-%m-%d') if date_start else '不限'} 至 {date_end.strftime('%Y-%m-%d') if date_end else '不限'}"
        print(f"  结算日期: {date_str}")
    if film_filter:
        print(f"  指定影片: {', '.join(film_filter)}")
    if cinema_filter:
        print(f"  指定影院: {', '.join(cinema_filter)}")
    print(f"  保底条款: {'启用' if use_guarantee else '关闭'}")
    print()


def _print_processing_stats(stats: ProcessingStats):
    print("【数据处理统计】")
    print(f"  总记录数: {stats.total_records}")
    print(f"  有效记录: {stats.valid_records}")
    print(f"  丢弃记录: {stats.skipped_records}")
    if stats.skip_reasons:
        print("  丢弃原因:")
        for reason, count in sorted(stats.skip_reasons.items(), key=lambda x: -x[1]):
            print(f"    - {reason}: {count} 条")


def _print_film_overview(film_summaries: Dict[str, FilmSummary]):
    print("【各影片分账概览】")
    print(f"{'影片':<20} {'总票房(元)':>15} {'专项基金':>12} {'增值税':>12} {'净票房':>15} {'影院分账':>12} {'院线分账':>12} {'发行方':>12} {'制片方':>12} {'保底':>6}")
    print("-" * 130)
    for film in sorted(film_summaries.keys()):
        s = film_summaries[film]
        guarantee_flag = "✓" if s.guarantee_activated else "-"
        film_display = film[:18] + ".." if len(film) > 20 else film
        print(f"{film_display:<20} {s.gross_boxoffice:>15,.2f} {s.special_fund:>12,.2f} {s.vat:>12,.2f} {s.net_boxoffice:>15,.2f} {s.cinema_share:>12,.2f} {s.theater_chain_share:>12,.2f} {s.distributor_share:>12,.2f} {s.producer_share:>12,.2f} {guarantee_flag:>6}")


def _print_party_overview(party_summaries: Dict[str, PartySummary]):
    print("【各分账方汇总】")
    print(f"{'分账方':<25} {'类型':<15} {'金额(元)':>15} {'占比':>8}")
    print("-" * 65)
    total = sum(p.total_amount for p in party_summaries.values())
    party_order = ["国家电影事业发展专项资金", "国家税务总局（增值税）", "影院", "院线", "发行方", "制片方"]
    for name in party_order:
        if name in party_summaries:
            p = party_summaries[name]
            pct = f"{p.total_amount/total*100:.2f}%" if total > 0 else "0.00%"
            type_display = _get_type_display(p.party_type)
            print(f"{name:<25} {type_display:<15} {p.total_amount:>15,.2f} {pct:>8}")


def _get_type_display(party_type: str) -> str:
    mapping = {
        "special_fund": "专项基金",
        "vat": "税费",
        "cinema": "放映端",
        "theater_chain": "放映端",
        "distributor": "发行端",
        "producer": "制作端",
    }
    return mapping.get(party_type, party_type)


def _print_grand_total(film_summaries, party_summaries):
    total_gross = sum(s.gross_boxoffice for s in film_summaries.values())
    total_net = sum(s.net_boxoffice for s in film_summaries.values())
    total_distributed = sum(p.total_amount for p in party_summaries.values())
    print("【合计】")
    print(f"  总票房: {total_gross:,.2f} 元")
    print(f"  净票房: {total_net:,.2f} 元")
    print(f"  分账合计: {total_distributed:,.2f} 元")
    if total_gross > 0:
        fund_pct = sum(p.total_amount for p in party_summaries.values() if p.party_type == "special_fund") / total_gross * 100
        vat_pct = sum(p.total_amount for p in party_summaries.values() if p.party_type == "vat") / total_gross * 100
        print(f"  专项基金占总票房: {fund_pct:.2f}%")
        print(f"  增值税占总票房: {vat_pct:.2f}%")


def export_film_details(
    film_summaries: Dict[str, FilmSummary],
    output_dir: str,
    aggregation,
    rules,
):
    os.makedirs(output_dir, exist_ok=True)
    filepath = os.path.join(output_dir, "影片分账明细.csv")

    with open(filepath, 'w', encoding='utf-8-sig', newline='') as f:
        writer = csv.writer(f)
        writer.writerow([
            "影片", "出票张数", "总票房(元)", "专项基金(元)", "增值税(元)",
            "净票房(元)", "影院分账(元)", "院线分账(元)", "发行方分账(元)",
            "制片方分账(元)", "保底激活", "保底补差(元)",
            "影院分账比例", "院线分账比例", "发行方分账比例", "制片方分账比例"
        ])
        for film in sorted(film_summaries.keys()):
            s = film_summaries[film]
            rule = s.rule
            writer.writerow([
                film, s.total_tickets, s.gross_boxoffice, s.special_fund, s.vat,
                s.net_boxoffice, s.cinema_share, s.theater_chain_share,
                s.distributor_share, s.producer_share,
                "是" if s.guarantee_activated else "否",
                s.guarantee_shortfall if s.guarantee_activated else 0,
                f"{rule.cinema_share*100:.2f}%" if rule else "",
                f"{rule.theater_chain_share*100:.2f}%" if rule else "",
                f"{rule.distributor_share*100:.2f}%" if rule else "",
                f"{rule.producer_share*100:.2f}%" if rule else "",
            ])
    return filepath


def export_cinema_details(aggregation, film_summaries, rules, output_dir: str):
    os.makedirs(output_dir, exist_ok=True)
    filepath = os.path.join(output_dir, "影院分账明细.csv")
    details = get_cinema_details(aggregation, film_summaries, rules)

    with open(filepath, 'w', encoding='utf-8-sig', newline='') as f:
        if details:
            writer = csv.DictWriter(f, fieldnames=list(details[0].keys()))
            writer.writeheader()
            writer.writerows(details)
    return filepath


def export_party_summary(party_summaries: Dict[str, PartySummary], output_dir: str):
    os.makedirs(output_dir, exist_ok=True)
    filepath = os.path.join(output_dir, "分账方汇总.csv")

    with open(filepath, 'w', encoding='utf-8-sig', newline='') as f:
        writer = csv.writer(f)
        all_films = sorted(set(film for p in party_summaries.values() for film in p.film_breakdown.keys()))
        header = ["分账方", "类型", "合计(元)"] + [f"{film}(元)" for film in all_films]
        writer.writerow(header)

        party_order = ["国家电影事业发展专项资金", "国家税务总局（增值税）", "影院", "院线", "发行方", "制片方"]
        for name in party_order:
            if name in party_summaries:
                p = party_summaries[name]
                row = [name, _get_type_display(p.party_type), p.total_amount]
                for film in all_films:
                    row.append(p.film_breakdown.get(film, 0))
                writer.writerow(row)
    return filepath


def export_all_reports(
    film_summaries, party_summaries, stats,
    aggregation, rules, output_dir: str,
):
    os.makedirs(output_dir, exist_ok=True)
    film_file = export_film_details(film_summaries, output_dir, aggregation, rules)
    cinema_file = export_cinema_details(aggregation, film_summaries, rules, output_dir)
    party_file = export_party_summary(party_summaries, output_dir)
    stats_file = _export_stats(stats, output_dir)
    return film_file, cinema_file, party_file, stats_file


def _export_stats(stats: ProcessingStats, output_dir: str):
    filepath = os.path.join(output_dir, "数据处理统计.csv")
    with open(filepath, 'w', encoding='utf-8-sig', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(["统计项", "数值"])
        writer.writerow(["总记录数", stats.total_records])
        writer.writerow(["有效记录", stats.valid_records])
        writer.writerow(["丢弃记录", stats.skipped_records])
        writer.writerow([])
        writer.writerow(["丢弃原因", "数量"])
        for reason, count in sorted(stats.skip_reasons.items(), key=lambda x: -x[1]):
            writer.writerow([reason, count])
    return filepath
