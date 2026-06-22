from typing import List, Dict, Tuple
from collections import defaultdict
from .models import (
    SaleRecord, FilmShareRule, AggregatedSales,
    FilmSummary, PartySummary
)


def aggregate_by_cinema_film(records: List[SaleRecord]) -> Dict[Tuple[str, str], AggregatedSales]:
    aggregation: Dict[Tuple[str, str], AggregatedSales] = {}
    for record in records:
        key = (record.film, record.cinema)
        if key not in aggregation:
            aggregation[key] = AggregatedSales(film=record.film, cinema=record.cinema)
        aggregation[key].add(record)
    return aggregation


def apply_minimum_price(
    records: List[SaleRecord],
    rules: Dict[str, FilmShareRule]
) -> List[SaleRecord]:
    adjusted_records = []
    for record in records:
        rule = rules.get(record.film)
        if rule and rule.minimum_price > 0 and record.ticket_price < rule.minimum_price:
            adjusted = SaleRecord(
                film=record.film,
                cinema=record.cinema,
                show_time=record.show_time,
                ticket_price=rule.minimum_price,
                ticket_count=record.ticket_count,
                raw_line=record.raw_line,
                source_file=record.source_file,
                row_number=record.row_number
            )
            adjusted_records.append(adjusted)
        else:
            adjusted_records.append(record)
    return adjusted_records


def calculate_film_shares(
    aggregation: Dict[Tuple[str, str], AggregatedSales],
    rules: Dict[str, FilmShareRule],
    use_guarantee: bool = True
) -> Dict[str, FilmSummary]:
    film_totals: Dict[str, FilmSummary] = {}

    for (film, cinema), agg in aggregation.items():
        if film not in film_totals:
            rule = rules.get(film)
            film_totals[film] = FilmSummary(film=film, rule=rule)

        film_totals[film].total_tickets += agg.total_tickets
        film_totals[film].gross_boxoffice += agg.gross_boxoffice

    for film, summary in film_totals.items():
        rule = rules.get(film)
        if not rule:
            continue

        summary.special_fund = round(summary.gross_boxoffice * rule.special_fund_rate, 2)
        after_fund = summary.gross_boxoffice - summary.special_fund
        summary.vat = round(after_fund * rule.vat_rate, 2)
        summary.net_boxoffice = round(after_fund - summary.vat, 2)
        summary.distributable_boxoffice = summary.net_boxoffice

        summary.cinema_share = round(summary.distributable_boxoffice * rule.cinema_share, 2)
        summary.theater_chain_share = round(summary.distributable_boxoffice * rule.theater_chain_share, 2)
        summary.distributor_share = round(summary.distributable_boxoffice * rule.distributor_share, 2)
        summary.producer_share = round(summary.distributable_boxoffice * rule.producer_share, 2)

        if use_guarantee and rule.has_guarantee and rule.guarantee_amount > 0:
            distributor_plus_producer = summary.distributor_share + summary.producer_share
            if distributor_plus_producer < rule.guarantee_amount:
                summary.guarantee_activated = True
                summary.guarantee_shortfall = round(rule.guarantee_amount - distributor_plus_producer, 2)
                total_other = summary.cinema_share + summary.theater_chain_share
                shortfall_from_cinema = round(summary.guarantee_shortfall * (summary.cinema_share / total_other), 2)
                shortfall_from_chain = round(summary.guarantee_shortfall * (summary.theater_chain_share / total_other), 2)
                summary.cinema_share -= shortfall_from_cinema
                summary.theater_chain_share -= shortfall_from_chain
                shortfall_dist = round(summary.guarantee_shortfall * (rule.distributor_share / (rule.distributor_share + rule.producer_share)), 2)
                shortfall_prod = summary.guarantee_shortfall - shortfall_dist
                summary.distributor_share += shortfall_dist
                summary.producer_share += shortfall_prod

    return film_totals


def calculate_party_summaries(
    film_summaries: Dict[str, FilmSummary]
) -> Dict[str, PartySummary]:
    parties: Dict[str, PartySummary] = {}

    for film, summary in film_summaries.items():
        rule = summary.rule
        if not rule:
            continue

        _add_party(parties, "国家电影事业发展专项资金", "special_fund",
                   summary.special_fund, film)
        _add_party(parties, "国家税务总局（增值税）", "vat",
                   summary.vat, film)
        _add_party(parties, "影院", "cinema",
                   summary.cinema_share, film)
        _add_party(parties, "院线", "theater_chain",
                   summary.theater_chain_share, film)
        _add_party(parties, "发行方", "distributor",
                   summary.distributor_share, film)
        _add_party(parties, "制片方", "producer",
                   summary.producer_share, film)

    return parties


def _add_party(
    parties: Dict[str, PartySummary],
    name: str, party_type: str,
    amount: float, film: str
):
    if name not in parties:
        parties[name] = PartySummary(party_name=name, party_type=party_type)
    parties[name].total_amount += amount
    parties[name].total_amount = round(parties[name].total_amount, 2)
    parties[name].film_breakdown[film] = round(
        parties[name].film_breakdown.get(film, 0.0) + amount, 2
    )


def get_cinema_details(
    aggregation: Dict[Tuple[str, str], AggregatedSales],
    film_summaries: Dict[str, FilmSummary],
    rules: Dict[str, FilmShareRule]
) -> List[Dict]:
    details = []
    for (film, cinema), agg in sorted(aggregation.items()):
        rule = rules.get(film)
        summary = film_summaries.get(film)
        if not rule or not summary:
            continue

        film_ratio = agg.gross_boxoffice / summary.gross_boxoffice if summary.gross_boxoffice > 0 else 0
        special_fund = round(agg.gross_boxoffice * rule.special_fund_rate, 2)
        after_fund = agg.gross_boxoffice - special_fund
        vat = round(after_fund * rule.vat_rate, 2)
        net = round(after_fund - vat, 2)

        detail = {
            "影片": film,
            "影院": cinema,
            "场次记录数": agg.record_count,
            "出票张数": agg.total_tickets,
            "总票房": round(agg.gross_boxoffice, 2),
            "专项基金": special_fund,
            "增值税": vat,
            "净票房": net,
            "影院分账": round(net * rule.cinema_share, 2),
            "院线分账": round(net * rule.theater_chain_share, 2),
            "发行方分账": round(net * rule.distributor_share, 2),
            "制片方分账": round(net * rule.producer_share, 2),
            "占影片总票房比例": f"{film_ratio*100:.2f}%",
        }
        details.append(detail)
    return details
