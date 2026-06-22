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
    print("=" * 90)
    print("  电 影 票 房 分 账 结 算 概 览")
    print("=" * 90)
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
    print("=" * 90)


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
    print(f"    - 正场售票: {stats.normal_records} 条")
    print(f"    - 预售售票: {stats.presale_records} 条")
    print(f"      - 已转结: {stats.presale_settled_count} 条")
    print(f"      - 待结算: {stats.presale_pending_count} 条")
    print(f"    - 退票记录: {stats.refund_records} 条")
    print(f"      - 跨日退款: {stats.cross_day_refund_count} 条")
    print(f"  丢弃记录: {stats.skipped_records}")
    if stats.skip_reasons:
        print("  丢弃原因:")
        for reason, count in sorted(stats.skip_reasons.items(), key=lambda x: -x[1]):
            print(f"    - {reason}: {count} 条")


def _print_film_overview(film_summaries: Dict[str, FilmSummary]):
    print("【各影片分账概览】")
    header = (f"{'影片':<14} {'总票房':>12} {'正场':>10} {'预售已结':>10} {'预售待结':>10} "
              f"{'退票冲回':>10} {'可分账':>12} {'专项基金':>10} {'增值税':>10} "
              f"{'影院':>10} {'院线':>8} {'发行':>8} {'制片':>8} {'保底':>4}")
    print(header)
    print("-" * 150)
    for film in sorted(film_summaries.keys()):
        s = film_summaries[film]
        guarantee_flag = "✓" if s.guarantee_activated else "-"
        film_display = film[:12] + ".." if len(film) > 14 else film
        print(f"{film_display:<14} {s.gross_boxoffice:>12,.2f} {s.normal_boxoffice:>10,.2f} "
              f"{s.presale_settled_boxoffice:>10,.2f} {s.presale_pending_boxoffice:>10,.2f} "
              f"{s.refund_boxoffice:>10,.2f} {s.distributable_boxoffice:>12,.2f} "
              f"{s.special_fund:>10,.2f} {s.vat:>10,.2f} "
              f"{s.cinema_share:>10,.2f} {s.theater_chain_share:>8,.2f} "
              f"{s.distributor_share:>8,.2f} {s.producer_share:>8,.2f} {guarantee_flag:>4}")


def _print_party_overview(party_summaries: Dict[str, PartySummary]):
    print("【各分账方汇总（含预售转结/退款冲回明细）】")
    header = (f"{'分账方':<22} {'类型':<10} {'合计金额':>12} {'正场贡献':>12} "
              f"{'预售转结':>12} {'退款冲回':>12}")
    print(header)
    print("-" * 82)
    total = sum(p.total_amount for p in party_summaries.values())
    party_order = ["国家电影事业发展专项资金", "国家税务总局（增值税）", "影院", "院线", "发行方", "制片方"]
    for name in party_order:
        if name in party_summaries:
            p = party_summaries[name]
            type_display = _get_type_display(p.party_type)
            print(f"{name:<22} {type_display:<10} {p.total_amount:>12,.2f} "
                  f"{p.normal_amount:>12,.2f} {p.presale_settled_amount:>12,.2f} "
                  f"{p.refund_reversed_amount:>12,.2f}")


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
    total_normal = sum(s.normal_boxoffice for s in film_summaries.values())
    total_presale_settled = sum(s.presale_settled_boxoffice for s in film_summaries.values())
    total_presale_pending = sum(s.presale_pending_boxoffice for s in film_summaries.values())
    total_refund = sum(s.refund_boxoffice for s in film_summaries.values())
    total_net = sum(s.net_boxoffice for s in film_summaries.values())
    total_distributed = sum(p.total_amount for p in party_summaries.values())
    print("【合计】")
    print(f"  总票房: {total_gross:,.2f} 元")
    print(f"    - 正场票房: {total_normal:,.2f} 元")
    print(f"    - 预售已转结: {total_presale_settled:,.2f} 元")
    print(f"    - 预售待结算: {total_presale_pending:,.2f} 元")
    print(f"    - 退票冲回: {total_refund:,.2f} 元")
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
            "影片", "总出票", "正场出票", "预售出票", "退票张数",
            "总票房(元)", "正场票房(元)", "预售票房(元)", "预售已转结(元)", "预售待结算(元)",
            "退票冲回(元)", "可分账票房(元)", "专项基金(元)", "增值税(元)",
            "净票房(元)", "影院分账(元)", "院线分账(元)", "发行方分账(元)",
            "制片方分账(元)", "退票冲回-专项基金(元)", "退票冲回-增值税(元)",
            "退票冲回-影院(元)", "退票冲回-院线(元)", "退票冲回-发行方(元)", "退票冲回-制片方(元)",
            "保底激活", "保底补差(元)",
            "影院分账比例", "院线分账比例", "发行方分账比例", "制片方分账比例"
        ])
        for film in sorted(film_summaries.keys()):
            s = film_summaries[film]
            rule = s.rule
            writer.writerow([
                film, s.total_tickets, s.normal_tickets, s.presale_tickets, s.refund_tickets,
                s.gross_boxoffice, s.normal_boxoffice, s.presale_boxoffice,
                s.presale_settled_boxoffice, s.presale_pending_boxoffice,
                s.refund_boxoffice, s.distributable_boxoffice, s.special_fund, s.vat,
                s.net_boxoffice, s.cinema_share, s.theater_chain_share,
                s.distributor_share, s.producer_share,
                s.refund_special_fund_reversed, s.refund_vat_reversed,
                s.refund_cinema_reversed, s.refund_theater_chain_reversed,
                s.refund_distributor_reversed, s.refund_producer_reversed,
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
        header = ["分账方", "类型", "合计(元)", "正场贡献(元)", "预售转结(元)", "退款冲回(元)"] + [f"{film}(元)" for film in all_films]
        writer.writerow(header)

        party_order = ["国家电影事业发展专项资金", "国家税务总局（增值税）", "影院", "院线", "发行方", "制片方"]
        for name in party_order:
            if name in party_summaries:
                p = party_summaries[name]
                row = [name, _get_type_display(p.party_type), p.total_amount,
                       p.normal_amount, p.presale_settled_amount, p.refund_reversed_amount]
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
        writer.writerow(["  正场售票", stats.normal_records])
        writer.writerow(["  预售售票", stats.presale_records])
        writer.writerow(["    预售已转结", stats.presale_settled_count])
        writer.writerow(["    预售待结算", stats.presale_pending_count])
        writer.writerow(["  退票记录", stats.refund_records])
        writer.writerow(["    跨日退款", stats.cross_day_refund_count])
        writer.writerow(["丢弃记录", stats.skipped_records])
        writer.writerow([])
        writer.writerow(["丢弃原因", "数量"])
        for reason, count in sorted(stats.skip_reasons.items(), key=lambda x: -x[1]):
            writer.writerow([reason, count])
    return filepath
