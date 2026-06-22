from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, Optional, List
from enum import Enum
import json


class SaleType(Enum):
    NORMAL = "normal"
    PRESALE = "presale"
    REFUND = "refund"


@dataclass
class SaleRecord:
    film: str
    cinema: str
    show_time: datetime
    ticket_price: float
    ticket_count: int
    sale_type: SaleType = SaleType.NORMAL
    raw_line: str = ""
    source_file: str = ""
    row_number: int = 0

    @property
    def gross_amount(self) -> float:
        if self.sale_type == SaleType.REFUND:
            return round(-self.ticket_price * self.ticket_count, 2)
        return round(self.ticket_price * self.ticket_count, 2)

    @property
    def is_presale(self) -> bool:
        return self.sale_type == SaleType.PRESALE

    @property
    def is_refund(self) -> bool:
        return self.sale_type == SaleType.REFUND


@dataclass
class FilmShareRule:
    film: str
    release_date: Optional[datetime] = None
    special_fund_rate: float = 0.05
    vat_rate: float = 0.0672
    cinema_share: float = 0.50
    theater_chain_share: float = 0.07
    distributor_share: float = 0.12
    producer_share: float = 0.31
    minimum_price: float = 0.0
    has_guarantee: bool = False
    guarantee_amount: float = 0.0

    def validate(self) -> List[str]:
        errors = []
        total = self.cinema_share + self.theater_chain_share + self.distributor_share + self.producer_share
        if abs(total - 1.0) > 0.0001:
            errors.append(f"影片[{self.film}]分账比例之和不等于100%: {total*100:.2f}%")
        if self.special_fund_rate < 0 or self.special_fund_rate > 1:
            errors.append(f"影片[{self.film}]专项基金比例无效: {self.special_fund_rate}")
        if self.vat_rate < 0 or self.vat_rate > 1:
            errors.append(f"影片[{self.film}]增值税比例无效: {self.vat_rate}")
        if self.minimum_price < 0:
            errors.append(f"影片[{self.film}]最低发行价不能为负: {self.minimum_price}")
        if self.has_guarantee and self.guarantee_amount <= 0:
            errors.append(f"影片[{self.film}]保底金额必须大于0")
        return errors


@dataclass
class AggregatedSales:
    film: str
    cinema: str
    total_tickets: int = 0
    normal_tickets: int = 0
    presale_tickets: int = 0
    refund_tickets: int = 0
    gross_boxoffice: float = 0.0
    normal_boxoffice: float = 0.0
    presale_boxoffice: float = 0.0
    refund_boxoffice: float = 0.0
    record_count: int = 0
    presale_pending_boxoffice: float = 0.0
    presale_settled_boxoffice: float = 0.0

    def add(self, record: SaleRecord, presale_settled: bool = False):
        self.total_tickets += record.ticket_count
        self.record_count += 1

        if record.sale_type == SaleType.NORMAL:
            self.normal_tickets += record.ticket_count
            self.normal_boxoffice += record.gross_amount
            self.gross_boxoffice += record.gross_amount
        elif record.sale_type == SaleType.PRESALE:
            self.presale_tickets += record.ticket_count
            self.presale_boxoffice += record.gross_amount
            self.gross_boxoffice += record.gross_amount
            if presale_settled:
                self.presale_settled_boxoffice += record.gross_amount
            else:
                self.presale_pending_boxoffice += record.gross_amount
        elif record.sale_type == SaleType.REFUND:
            self.refund_tickets += record.ticket_count
            self.refund_boxoffice += record.gross_amount
            self.gross_boxoffice += record.gross_amount

    @property
    def distributable_boxoffice(self) -> float:
        return round(self.normal_boxoffice + self.presale_settled_boxoffice + self.refund_boxoffice, 2)


@dataclass
class FilmSummary:
    film: str
    total_tickets: int = 0
    normal_tickets: int = 0
    presale_tickets: int = 0
    refund_tickets: int = 0
    gross_boxoffice: float = 0.0
    normal_boxoffice: float = 0.0
    presale_boxoffice: float = 0.0
    refund_boxoffice: float = 0.0
    presale_pending_boxoffice: float = 0.0
    presale_settled_boxoffice: float = 0.0
    distributable_boxoffice: float = 0.0
    special_fund: float = 0.0
    vat: float = 0.0
    net_boxoffice: float = 0.0
    cinema_share: float = 0.0
    theater_chain_share: float = 0.0
    distributor_share: float = 0.0
    producer_share: float = 0.0
    refund_special_fund_reversed: float = 0.0
    refund_vat_reversed: float = 0.0
    refund_cinema_reversed: float = 0.0
    refund_theater_chain_reversed: float = 0.0
    refund_distributor_reversed: float = 0.0
    refund_producer_reversed: float = 0.0
    guarantee_activated: bool = False
    guarantee_shortfall: float = 0.0
    rule: Optional[FilmShareRule] = None


@dataclass
class PartySummary:
    party_name: str
    party_type: str
    total_amount: float = 0.0
    normal_amount: float = 0.0
    presale_settled_amount: float = 0.0
    refund_reversed_amount: float = 0.0
    film_breakdown: Dict[str, float] = field(default_factory=dict)


@dataclass
class ProcessingStats:
    total_records: int = 0
    valid_records: int = 0
    skipped_records: int = 0
    normal_records: int = 0
    presale_records: int = 0
    refund_records: int = 0
    presale_settled_count: int = 0
    presale_pending_count: int = 0
    cross_day_refund_count: int = 0
    skip_reasons: Dict[str, int] = field(default_factory=dict)

    def add_skip(self, reason: str):
        self.skipped_records += 1
        self.skip_reasons[reason] = self.skip_reasons.get(reason, 0) + 1


def load_rules(rules_file: str) -> Dict[str, FilmShareRule]:
    rules: Dict[str, FilmShareRule] = {}
    all_errors = []

    with open(rules_file, 'r', encoding='utf-8') as f:
        data = json.load(f)

    if isinstance(data, dict):
        data = [data]

    for item in data:
        release_date = None
        if item.get('release_date'):
            for fmt in ["%Y-%m-%d", "%Y/%m/%d", "%Y.%m.%d"]:
                try:
                    release_date = datetime.strptime(item['release_date'], fmt)
                    break
                except ValueError:
                    continue

        rule = FilmShareRule(
            film=item['film'],
            release_date=release_date,
            special_fund_rate=item.get('special_fund_rate', 0.05),
            vat_rate=item.get('vat_rate', 0.0672),
            cinema_share=item.get('cinema_share', 0.50),
            theater_chain_share=item.get('theater_chain_share', 0.07),
            distributor_share=item.get('distributor_share', 0.12),
            producer_share=item.get('producer_share', 0.31),
            minimum_price=item.get('minimum_price', 0.0),
            has_guarantee=item.get('has_guarantee', False),
            guarantee_amount=item.get('guarantee_amount', 0.0)
        )
        errors = rule.validate()
        if errors:
            all_errors.extend(errors)
        rules[rule.film] = rule

    if all_errors:
        raise ValueError("\n".join(all_errors))

    return rules
