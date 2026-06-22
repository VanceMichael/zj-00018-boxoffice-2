from typing import List, Dict, Tuple
from collections import defaultdict
from datetime import datetime
from .models import (
    SaleRecord, SaleType, FilmShareRule, AggregatedSales,
    FilmSummary, PartySummary, ProcessingStats
)


def is_presale_settled(record: SaleRecord, rule: FilmShareRule) -> bool:
    if record.sale_type != SaleType.PRESALE:
        return True
    if rule is None:
        return False
    if rule.release_date is None:
        return record.show_time is not None
    return record.show_time.date() >= rule.release_date.date()


def aggregate_by_cinema_film(
    records: List[SaleRecord],
    rules: Dict[str, FilmShareRule],
    stats: ProcessingStats = None
) -> Dict[Tuple[str, str], AggregatedSales]:
    aggregation: Dict[Tuple[str, str], AggregatedSales] = {}
    for record in records:
        key = (record.film, record.cinema)
        if key not in aggregation:
            aggregation[key] = AggregatedSales(film=record.film, cinema=record.cinema)
        rule = rules.get(record.film)
        settled = is_presale_settled(record, rule)
        if stats and record.sale_type == SaleType.PRESALE:
            if settled:
                stats.presale_settled_count += 1
            else:
                stats.presale_pending_count += 1
        aggregation[key].add(record, presale_settled=settled)
    return aggregation


def apply_minimum_price(
    records: List[SaleRecord],
    rules: Dict[str, FilmShareRule]
) -> List[SaleRecord]:
    adjusted_records = []
    for record in records:
        rule = rules.get(record.film)
        if rule and rule.minimum_price > 0 and record.ticket_price < rule.minimum_price and record.sale_type != SaleType.REFUND:
            adjusted = SaleRecord(
                film=record.film,
                cinema=record.cinema,
                show_time=record.show_time,
                ticket_price=rule.minimum_price,
                ticket_count=record.ticket_count,
                sale_type=record.sale_type,
                raw_line=record.raw_line,
                source_file=record.source_file,
                row_number=record.row_number
            )
            adjusted_records.append(adjusted)
        else:
            adjusted_records.append(record)
    return adjusted_records


def _calculate_shares_for_amount(
    amount: float,
    rule: FilmShareRule
) -> Tuple[float, float, float, float, float, float]:
    special_fund = round(amount * rule.special_fund_rate, 2)
    after_fund = amount - special_fund
    vat = round(after_fund * rule.vat_rate, 2)
    net = round(after_fund - vat, 2)
    cinema = round(net * rule.cinema_share, 2)
    theater_chain = round(net * rule.theater_chain_share, 2)
    distributor = round(net * rule.distributor_share, 2)
    producer = round(net * rule.producer_share, 2)
    return special_fund, vat, net, cinema, theater_chain, distributor, producer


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

        fs = film_totals[film]
        fs.total_tickets += agg.total_tickets
        fs.normal_tickets += agg.normal_tickets
        fs.presale_tickets += agg.presale_tickets
        fs.refund_tickets += agg.refund_tickets
        fs.gross_boxoffice += agg.gross_boxoffice
        fs.normal_boxoffice += agg.normal_boxoffice
        fs.presale_boxoffice += agg.presale_boxoffice
        fs.refund_boxoffice += agg.refund_boxoffice
        fs.presale_pending_boxoffice += agg.presale_pending_boxoffice
        fs.presale_settled_boxoffice += agg.presale_settled_boxoffice

    for film, summary in film_totals.items():
        rule = rules.get(film)
        if not rule:
            continue

        distributable = summary.normal_boxoffice + summary.presale_settled_boxoffice
        refund_amount = summary.refund_boxoffice
        summary.distributable_boxoffice = round(distributable + refund_amount, 2)

        if distributable > 0:
            sf, vat, net, cin, tc, dist, prod = _calculate_shares_for_amount(distributable, rule)
            summary.special_fund += sf
            summary.vat += vat
            summary.net_boxoffice += net
            summary.cinema_share += cin
            summary.theater_chain_share += tc
            summary.distributor_share += dist
            summary.producer_share += prod

        if refund_amount < 0:
            abs_refund = abs(refund_amount)
            r_sf, r_vat, r_net, r_cin, r_tc, r_dist, r_prod = _calculate_shares_for_amount(abs_refund, rule)
            summary.special_fund -= r_sf
            summary.vat -= r_vat
            summary.net_boxoffice -= r_net
            summary.cinema_share -= r_cin
            summary.theater_chain_share -= r_tc
            summary.distributor_share -= r_dist
            summary.producer_share -= r_prod
            summary.refund_special_fund_reversed = round(r_sf, 2)
            summary.refund_vat_reversed = round(r_vat, 2)
            summary.refund_cinema_reversed = round(r_cin, 2)
            summary.refund_theater_chain_reversed = round(r_tc, 2)
            summary.refund_distributor_reversed = round(r_dist, 2)
            summary.refund_producer_reversed = round(r_prod, 2)

        summary.special_fund = round(summary.special_fund, 2)
        summary.vat = round(summary.vat, 2)
        summary.net_boxoffice = round(summary.net_boxoffice, 2)
        summary.cinema_share = round(summary.cinema_share, 2)
        summary.theater_chain_share = round(summary.theater_chain_share, 2)
        summary.distributor_share = round(summary.distributor_share, 2)
        summary.producer_share = round(summary.producer_share, 2)

        if use_guarantee and rule.has_guarantee and rule.guarantee_amount > 0 and summary.net_boxoffice > 0:
            distributor_plus_producer = summary.distributor_share + summary.producer_share
            if distributor_plus_producer < rule.guarantee_amount:
                summary.guarantee_activated = True
                summary.guarantee_shortfall = round(rule.guarantee_amount - distributor_plus_producer, 2)
                total_other = summary.cinema_share + summary.theater_chain_share
                if total_other > 0:
                    shortfall_from_cinema = round(summary.guarantee_shortfall * (summary.cinema_share / total_other), 2)
                    shortfall_from_chain = round(summary.guarantee_shortfall * (summary.theater_chain_share / total_other), 2)
                    summary.cinema_share -= shortfall_from_cinema
                    summary.theater_chain_share -= shortfall_from_chain
                    dist_prod_sum = rule.distributor_share + rule.producer_share
                    if dist_prod_sum > 0:
                        shortfall_dist = round(summary.guarantee_shortfall * (rule.distributor_share / dist_prod_sum), 2)
                        shortfall_prod = summary.guarantee_shortfall - shortfall_dist
                        summary.distributor_share += shortfall_dist
                        summary.producer_share += shortfall_prod

    return film_totals


def calculate_party_summaries(
    film_summaries: Dict[str, FilmSummary],
    aggregation: Dict[Tuple[str, str], AggregatedSales] = None
) -> Dict[str, PartySummary]:
    parties: Dict[str, PartySummary] = {}

    normal_by_film: Dict[str, float] = defaultdict(float)
    presale_settled_by_film: Dict[str, float] = defaultdict(float)
    refund_by_film: Dict[str, float] = defaultdict(float)

    if aggregation:
        for (film, cinema), agg in aggregation.items():
            normal_by_film[film] += agg.normal_boxoffice
            presale_settled_by_film[film] += agg.presale_settled_boxoffice
            refund_by_film[film] += agg.refund_boxoffice

    for film, summary in film_summaries.items():
        rule = summary.rule
        if not rule:
            continue

        normal_gross = normal_by_film.get(film, summary.normal_boxoffice)
        presale_settled_gross = presale_settled_by_film.get(film, summary.presale_settled_boxoffice)
        refund_gross = refund_by_film.get(film, summary.refund_boxoffice)

        if normal_gross > 0:
            n_sf, n_vat, n_net, n_cin, n_tc, n_dist, n_prod = _calculate_shares_for_amount(normal_gross, rule)
            _add_party(parties, "国家电影事业发展专项资金", "special_fund", n_sf, film, "normal")
            _add_party(parties, "国家税务总局（增值税）", "vat", n_vat, film, "normal")
            _add_party(parties, "影院", "cinema", n_cin, film, "normal")
            _add_party(parties, "院线", "theater_chain", n_tc, film, "normal")
            _add_party(parties, "发行方", "distributor", n_dist, film, "normal")
            _add_party(parties, "制片方", "producer", n_prod, film, "normal")

        if presale_settled_gross > 0:
            p_sf, p_vat, p_net, p_cin, p_tc, p_dist, p_prod = _calculate_shares_for_amount(presale_settled_gross, rule)
            _add_party(parties, "国家电影事业发展专项资金", "special_fund", p_sf, film, "presale_settled")
            _add_party(parties, "国家税务总局（增值税）", "vat", p_vat, film, "presale_settled")
            _add_party(parties, "影院", "cinema", p_cin, film, "presale_settled")
            _add_party(parties, "院线", "theater_chain", p_tc, film, "presale_settled")
            _add_party(parties, "发行方", "distributor", p_dist, film, "presale_settled")
            _add_party(parties, "制片方", "producer", p_prod, film, "presale_settled")

        if refund_gross < 0:
            abs_refund = abs(refund_gross)
            r_sf, r_vat, r_net, r_cin, r_tc, r_dist, r_prod = _calculate_shares_for_amount(abs_refund, rule)
            _add_party(parties, "国家电影事业发展专项资金", "special_fund", -r_sf, film, "refund_reversed")
            _add_party(parties, "国家税务总局（增值税）", "vat", -r_vat, film, "refund_reversed")
            _add_party(parties, "影院", "cinema", -r_cin, film, "refund_reversed")
            _add_party(parties, "院线", "theater_chain", -r_tc, film, "refund_reversed")
            _add_party(parties, "发行方", "distributor", -r_dist, film, "refund_reversed")
            _add_party(parties, "制片方", "producer", -r_prod, film, "refund_reversed")

    return parties


def _add_party(
    parties: Dict[str, PartySummary],
    name: str, party_type: str,
    amount: float, film: str,
    source_type: str = "normal"
):
    if name not in parties:
        parties[name] = PartySummary(party_name=name, party_type=party_type)
    parties[name].total_amount += amount
    parties[name].total_amount = round(parties[name].total_amount, 2)
    parties[name].film_breakdown[film] = round(
        parties[name].film_breakdown.get(film, 0.0) + amount, 2
    )
    if source_type == "normal":
        parties[name].normal_amount += amount
        parties[name].normal_amount = round(parties[name].normal_amount, 2)
    elif source_type == "presale_settled":
        parties[name].presale_settled_amount += amount
        parties[name].presale_settled_amount = round(parties[name].presale_settled_amount, 2)
    elif source_type == "refund_reversed":
        parties[name].refund_reversed_amount += amount
        parties[name].refund_reversed_amount = round(parties[name].refund_reversed_amount, 2)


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
        dist_gross = agg.distributable_boxoffice

        if dist_gross > 0:
            sf, vat, net, cin, tc, dist, prod = _calculate_shares_for_amount(dist_gross, rule)
        elif dist_gross < 0:
            abs_g = abs(dist_gross)
            sf, vat, net, cin, tc, dist, prod = _calculate_shares_for_amount(abs_g, rule)
            sf, vat, net, cin, tc, dist, prod = -sf, -vat, -net, -cin, -tc, -dist, -prod
        else:
            sf = vat = net = cin = tc = dist = prod = 0.0

        detail = {
            "影片": film,
            "影院": cinema,
            "场次记录数": agg.record_count,
            "正场出票": agg.normal_tickets,
            "预售出票": agg.presale_tickets,
            "退票张数": agg.refund_tickets,
            "合计出票": agg.total_tickets,
            "正场票房": round(agg.normal_boxoffice, 2),
            "预售票房": round(agg.presale_boxoffice, 2),
            "预售已转结": round(agg.presale_settled_boxoffice, 2),
            "预售待结算": round(agg.presale_pending_boxoffice, 2),
            "退票冲回": round(agg.refund_boxoffice, 2),
            "总票房": round(agg.gross_boxoffice, 2),
            "可分账票房": round(dist_gross, 2),
            "专项基金": round(sf, 2),
            "增值税": round(vat, 2),
            "净票房": round(net, 2),
            "影院分账": round(cin, 2),
            "院线分账": round(tc, 2),
            "发行方分账": round(dist, 2),
            "制片方分账": round(prod, 2),
            "占影片总票房比例": f"{film_ratio*100:.2f}%",
        }
        details.append(detail)
    return details
