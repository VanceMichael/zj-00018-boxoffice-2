from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, Optional, List
import json


@dataclass
class SaleRecord:
    film: str
    cinema: str
    show_time: datetime
    ticket_price: float
    ticket_count: int
    raw_line: str = ""
    source_file: str = ""
    row_number: int = 0

    @property
    def gross_amount(self) -> float:
        return round(self.ticket_price * self.ticket_count, 2)


@dataclass
class FilmShareRule:
    film: str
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
    gross_boxoffice: float = 0.0
    record_count: int = 0

    def add(self, record: SaleRecord):
        self.total_tickets += record.ticket_count
        self.gross_boxoffice += record.gross_amount
        self.record_count += 1


@dataclass
class FilmSummary:
    film: str
    total_tickets: int = 0
    gross_boxoffice: float = 0.0
    special_fund: float = 0.0
    vat: float = 0.0
    net_boxoffice: float = 0.0
    distributable_boxoffice: float = 0.0
    cinema_share: float = 0.0
    theater_chain_share: float = 0.0
    distributor_share: float = 0.0
    producer_share: float = 0.0
    guarantee_activated: bool = False
    guarantee_shortfall: float = 0.0
    rule: Optional[FilmShareRule] = None


@dataclass
class PartySummary:
    party_name: str
    party_type: str
    total_amount: float = 0.0
    film_breakdown: Dict[str, float] = field(default_factory=dict)


@dataclass
class ProcessingStats:
    total_records: int = 0
    valid_records: int = 0
    skipped_records: int = 0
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
        rule = FilmShareRule(
            film=item['film'],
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
