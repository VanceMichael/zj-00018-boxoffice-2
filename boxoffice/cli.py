import os
import sys
from datetime import datetime
from typing import List, Optional
import click

from .models import load_rules
from .data_loader import load_sales_data, detect_cross_day_refunds
from .accounting import (
    aggregate_by_cinema_film, apply_minimum_price,
    calculate_film_shares, calculate_party_summaries
)
from .report import print_overview, export_all_reports


def _parse_date(date_str: Optional[str]) -> Optional[datetime]:
    if not date_str:
        return None
    for fmt in ["%Y-%m-%d", "%Y/%m/%d", "%Y.%m.%d"]:
        try:
            return datetime.strptime(date_str, fmt)
        except ValueError:
            continue
    raise click.BadParameter(f"日期格式错误: {date_str}, 支持 YYYY-MM-DD, YYYY/MM/DD, YYYY.MM.DD")


@click.group(help="电影票房分账结算系统 - 端午档三亿票房分账神器")
def cli():
    pass


@cli.command(help="运行票房分账结算")
@click.option('--sales-dir', '-s', default='data/sales', show_default=True,
              help='售票流水CSV文件目录')
@click.option('--rules-file', '-r', default='data/rules/share_rules.json', show_default=True,
              help='分账规则JSON文件')
@click.option('--output-dir', '-o', default='output', show_default=True,
              help='报告输出目录')
@click.option('--film', '-f', multiple=True, help='指定影片，可多次指定')
@click.option('--cinema', '-c', multiple=True, help='指定影院，可多次指定')
@click.option('--date-start', help='结算开始日期 (YYYY-MM-DD)')
@click.option('--date-end', help='结算结束日期 (YYYY-MM-DD)')
@click.option('--no-guarantee', is_flag=True, help='关闭保底条款计算')
@click.option('--no-export', is_flag=True, help='仅打印概览，不导出CSV文件')
def run(sales_dir, rules_file, output_dir, film, cinema, date_start, date_end, no_guarantee, no_export):
    """运行完整的票房分账结算流程"""
    try:
        film_filter = list(film) if film else None
        cinema_filter = list(cinema) if cinema else None
        dt_start = _parse_date(date_start)
        dt_end = _parse_date(date_end)
        use_guarantee = not no_guarantee

        click.echo(f"▶ 加载分账规则: {rules_file}")
        rules = load_rules(rules_file)
        click.echo(f"  ✓ 已加载 {len(rules)} 部影片的分账规则")

        click.echo(f"▶ 读取售票流水: {sales_dir}")
        records, stats = load_sales_data(
            sales_dir, rules, film_filter, cinema_filter, dt_start, dt_end
        )
        click.echo(f"  ✓ 共读取 {stats.total_records} 条记录，有效 {stats.valid_records} 条，丢弃 {stats.skipped_records} 条")
        click.echo(f"  ✓ 正场 {stats.normal_records} 条，预售 {stats.presale_records} 条，退票 {stats.refund_records} 条")

        detect_cross_day_refunds(records, stats, rules)

        if not records:
            click.echo("\n✗ 没有有效记录可处理，请检查过滤条件或数据文件")
            sys.exit(1)

        click.echo("▶ 应用最低发行价调整")
        adjusted_records = apply_minimum_price(records, rules)

        click.echo("▶ 按影院和影片汇总票房（区分预售/正场/退票）")
        aggregation = aggregate_by_cinema_film(adjusted_records, rules, stats)
        click.echo(f"  ✓ 共 {len(aggregation)} 个(影片+影院)组合")
        click.echo(f"  ✓ 预售已转结 {stats.presale_settled_count} 条，预售待结算 {stats.presale_pending_count} 条，跨日退款 {stats.cross_day_refund_count} 条")

        click.echo("▶ 计算分账（含预售转结和退款冲回）")
        film_summaries = calculate_film_shares(aggregation, rules, use_guarantee)
        party_summaries = calculate_party_summaries(film_summaries, aggregation)

        click.echo("\n")
        print_overview(
            film_summaries, party_summaries, stats, use_guarantee,
            dt_start, dt_end, film_filter, cinema_filter
        )

        if not no_export:
            click.echo(f"\n▶ 导出报告到: {output_dir}")
            film_file, cinema_file, party_file, stats_file = export_all_reports(
                film_summaries, party_summaries, stats, aggregation, rules, output_dir
            )
            click.echo(f"  ✓ 影片分账明细: {film_file}")
            click.echo(f"  ✓ 影院分账明细: {cinema_file}")
            click.echo(f"  ✓ 分账方汇总: {party_file}")
            click.echo(f"  ✓ 数据处理统计: {stats_file}")

        click.echo("\n✓ 分账计算完成!")

    except FileNotFoundError as e:
        click.echo(f"\n✗ 错误: {e}", err=True)
        sys.exit(1)
    except ValueError as e:
        click.echo(f"\n✗ 配置错误: {e}", err=True)
        sys.exit(1)
    except Exception as e:
        click.echo(f"\n✗ 未知错误: {e}", err=True)
        sys.exit(1)


@cli.command(help="检查售票流水数据质量")
@click.option('--sales-dir', '-s', default='data/sales', show_default=True,
              help='售票流水CSV文件目录')
@click.option('--rules-file', '-r', default='data/rules/share_rules.json', show_default=True,
              help='分账规则JSON文件')
def check(sales_dir, rules_file):
    """检查数据质量，列出所有异常记录"""
    try:
        click.echo(f"▶ 加载分账规则: {rules_file}")
        rules = load_rules(rules_file)
        click.echo(f"  ✓ 已加载 {len(rules)} 部影片的分账规则")

        click.echo(f"▶ 检查售票流水: {sales_dir}")
        records, stats = load_sales_data(sales_dir, rules)
        detect_cross_day_refunds(records, stats, rules)

        click.echo("\n" + "=" * 60)
        click.echo("  数 据 质 量 检 查 报 告")
        click.echo("=" * 60)
        click.echo()
        click.echo(f"总记录数: {stats.total_records}")
        click.echo(f"有效记录: {stats.valid_records}")
        click.echo(f"  正场售票: {stats.normal_records}")
        click.echo(f"  预售售票: {stats.presale_records}")
        click.echo(f"    已转结: {stats.presale_settled_count}")
        click.echo(f"    待结算: {stats.presale_pending_count}")
        click.echo(f"  退票记录: {stats.refund_records}")
        click.echo(f"    跨日退款: {stats.cross_day_refund_count}")
        click.echo(f"丢弃记录: {stats.skipped_records}")

        if stats.skip_reasons:
            click.echo("\n异常记录明细:")
            for reason, count in sorted(stats.skip_reasons.items(), key=lambda x: -x[1]):
                click.echo(f"  {count:4d} 条 - {reason}")
        else:
            click.echo("\n✓ 数据质量良好，无异常记录!")

        click.echo()
        films = set(r.film for r in records)
        cinemas = set(r.cinema for r in records)
        click.echo(f"涉及影片: {len(films)} 部 - {', '.join(sorted(films))}")
        click.echo(f"涉及影院: {len(cinemas)} 家 - {', '.join(sorted(cinemas))}")

        normal_records = [r for r in records if not r.is_refund]
        refund_records = [r for r in records if r.is_refund]
        presale_records = [r for r in records if r.is_presale]
        total_amount = sum(r.gross_amount for r in records)
        normal_amount = sum(r.gross_amount for r in normal_records)
        presale_amount = sum(r.gross_amount for r in presale_records)
        refund_amount = sum(r.gross_amount for r in refund_records)
        total_tickets = sum(r.ticket_count for r in normal_records + presale_records) - sum(r.ticket_count for r in refund_records)
        click.echo(f"总票房: {total_amount:,.2f} 元")
        click.echo(f"  正场票房: {normal_amount:,.2f} 元")
        click.echo(f"  预售票房: {presale_amount:,.2f} 元")
        click.echo(f"  退票冲回: {refund_amount:,.2f} 元")
        click.echo(f"净出票: {total_tickets:,d} 张")

    except FileNotFoundError as e:
        click.echo(f"\n✗ 错误: {e}", err=True)
        sys.exit(1)
    except Exception as e:
        click.echo(f"\n✗ 检查失败: {e}", err=True)
        sys.exit(1)


@cli.command(help="列出可用的影片和影院")
@click.option('--sales-dir', '-s', default='data/sales', show_default=True,
              help='售票流水CSV文件目录')
@click.option('--rules-file', '-r', default='data/rules/share_rules.json', show_default=True,
              help='分账规则JSON文件')
def list(sales_dir, rules_file):
    """列出系统中可用的影片和影院"""
    try:
        click.echo("=" * 60)
        click.echo("  可 用 资 源 列 表")
        click.echo("=" * 60)

        click.echo("\n【分账规则配置的影片】")
        rules = load_rules(rules_file)
        for film in sorted(rules.keys()):
            rule = rules[film]
            release_info = ""
            if rule.release_date:
                release_info = f" [上映: {rule.release_date.strftime('%Y-%m-%d')}]"
            guarantee_info = ""
            if rule.has_guarantee:
                guarantee_info = f" [保底: {rule.guarantee_amount:,.0f}元]"
            min_price_info = ""
            if rule.minimum_price > 0:
                min_price_info = f" [最低价: {rule.minimum_price}元]"
            click.echo(f"  ✓ {film} - 影院{rule.cinema_share*100:.0f}% / 院线{rule.theater_chain_share*100:.0f}% / 发行{rule.distributor_share*100:.0f}% / 制片{rule.producer_share*100:.0f}%{release_info}{min_price_info}{guarantee_info}")

        click.echo("\n【售票流水包含的影片】")
        if os.path.isdir(sales_dir):
            records, stats = load_sales_data(sales_dir, rules)
            films = sorted(set(r.film for r in records))
            cinemas = sorted(set(r.cinema for r in records))
            for film in films:
                film_records = [r for r in records if r.film == film]
                normal = [r for r in film_records if not r.is_refund and not r.is_presale]
                presale = [r for r in film_records if r.is_presale]
                refund = [r for r in film_records if r.is_refund]
                normal_total = sum(r.gross_amount for r in normal)
                presale_total = sum(r.gross_amount for r in presale)
                refund_total = sum(r.gross_amount for r in refund)
                click.echo(f"  {film} - {len(film_records)} 条记录, 正场{normal_total:,.2f}元 + 预售{presale_total:,.2f}元 + 退票{refund_total:,.2f}元")
            click.echo("\n【售票流水包含的影院】")
            for cinema in cinemas:
                cinema_records = [r for r in records if r.cinema == cinema]
                total = sum(r.gross_amount for r in cinema_records)
                click.echo(f"  {cinema} - {len(cinema_records)} 条记录, 票房 {total:,.2f} 元")
        else:
            click.echo(f"  (目录不存在: {sales_dir})")

    except FileNotFoundError as e:
        click.echo(f"\n✗ 错误: {e}", err=True)
        sys.exit(1)
    except Exception as e:
        click.echo(f"\n✗ 操作失败: {e}", err=True)
        sys.exit(1)


@cli.command(help="验证分账规则文件")
@click.option('--rules-file', '-r', default='data/rules/share_rules.json', show_default=True,
              help='分账规则JSON文件')
def validate_rules(rules_file):
    """验证分账规则文件的合法性"""
    try:
        click.echo(f"▶ 验证分账规则: {rules_file}")
        rules = load_rules(rules_file)
        click.echo(f"\n✓ 规则文件有效，共 {len(rules)} 部影片配置")
        click.echo()
        for film, rule in sorted(rules.items()):
            click.echo(f"【{film}】")
            if rule.release_date:
                click.echo(f"  上映日期: {rule.release_date.strftime('%Y-%m-%d')}")
            click.echo(f"  专项基金: {rule.special_fund_rate*100:.2f}%")
            click.echo(f"  增值税: {rule.vat_rate*100:.2f}%")
            click.echo(f"  分账比例: 影院 {rule.cinema_share*100:.2f}% | 院线 {rule.theater_chain_share*100:.2f}% | 发行 {rule.distributor_share*100:.2f}% | 制片 {rule.producer_share*100:.2f}%")
            total = rule.cinema_share + rule.theater_chain_share + rule.distributor_share + rule.producer_share
            click.echo(f"  比例合计: {total*100:.2f}% {'✓' if abs(total-1) < 0.0001 else '✗ 不匹配!'}")
            if rule.minimum_price > 0:
                click.echo(f"  最低发行价: {rule.minimum_price} 元")
            if rule.has_guarantee:
                click.echo(f"  保底金额: {rule.guarantee_amount:,.2f} 元")
            click.echo()
    except FileNotFoundError as e:
        click.echo(f"\n✗ 错误: {e}", err=True)
        sys.exit(1)
    except ValueError as e:
        click.echo(f"\n✗ 规则验证失败:\n{e}", err=True)
        sys.exit(1)


def main():
    cli()


if __name__ == '__main__':
    main()
