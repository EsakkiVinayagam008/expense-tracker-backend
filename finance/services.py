import calendar
import csv
import io
from datetime import date, timedelta
from decimal import Decimal

from django.db.models import Sum
from django.db.models.functions import TruncMonth
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from .models import Budget, Expense, Income, SavingsGoal, SavingsTransaction


def _month_shift(year: int, month: int, delta: int):
    """Return (year, month) shifted by delta months."""
    total = year * 12 + (month - 1) + delta
    return total // 12, (total % 12) + 1


def _month_label(year: int, month: int) -> str:
    return f"{calendar.month_abbr[month]} {year}"


def _budget_rows(user, month: int, year: int):
    budgets = Budget.objects.filter(user=user, month=month, year=year).select_related("category")
    expenses_qs = Expense.objects.filter(
        user=user, transaction_date__year=year, transaction_date__month=month
    )
    total_month_expense = expenses_qs.aggregate(total=Sum("amount"))["total"] or Decimal("0.00")
    cat_totals = {
        row["category_id"]: row["total"]
        for row in expenses_qs.values("category_id").annotate(total=Sum("amount"))
    }

    rows = []
    for b in budgets:
        spent = total_month_expense if b.category_id is None else cat_totals.get(b.category_id, Decimal("0.00"))
        remaining = b.amount - spent
        pct = round(float((spent / b.amount) * Decimal("100")), 2) if b.amount > 0 else 0.0
        if spent > b.amount:
            status = "exceeded"
        elif pct >= 80.0:
            status = "warning"
        else:
            status = "normal"

        rows.append(
            {
                "id": b.id,
                "category_id": b.category_id,
                "category_name": b.category.name if b.category else "Overall Monthly Budget",
                "category_color": b.category.color if b.category else "#6366f1",
                "is_overall": b.category_id is None,
                "budget_amount": float(b.amount),
                "spent": float(spent),
                "remaining": float(remaining),
                "percentage": pct,
                "status": status,
            }
        )
    return rows


def get_dashboard_summary(user, month: int, year: int) -> dict:
    """Compute all dashboard cards, charts, budgets, savings, and recent transactions."""
    incomes_month = Income.objects.filter(
        user=user, transaction_date__year=year, transaction_date__month=month
    )
    expenses_month = Expense.objects.filter(
        user=user, transaction_date__year=year, transaction_date__month=month
    )

    total_income = incomes_month.aggregate(total=Sum("amount"))["total"] or Decimal("0.00")
    total_expenses = expenses_month.aggregate(total=Sum("amount"))["total"] or Decimal("0.00")
    net_balance = total_income - total_expenses

    savings_goals = SavingsGoal.objects.filter(user=user)
    total_savings = savings_goals.aggregate(total=Sum("current_amount"))["total"] or Decimal("0.00")

    savings_month_txns = SavingsTransaction.objects.filter(
        user=user, transaction_date__year=year, transaction_date__month=month
    )
    contrib = (
        savings_month_txns.filter(transaction_type=SavingsTransaction.TYPE_CONTRIBUTION).aggregate(
            total=Sum("amount")
        )["total"]
        or Decimal("0.00")
    )
    withdraw = (
        savings_month_txns.filter(transaction_type=SavingsTransaction.TYPE_WITHDRAWAL).aggregate(
            total=Sum("amount")
        )["total"]
        or Decimal("0.00")
    )
    net_savings_contributions = contrib - withdraw
    available_balance = net_balance - net_savings_contributions

    # 12-month window ending at selected month/year
    start_year, start_month = _month_shift(year, month, -11)
    window_start = date(start_year, start_month, 1)
    _, last_day = calendar.monthrange(year, month)
    window_end = date(year, month, last_day)

    income_by_m = {
        (r["m"].year, r["m"].month): float(r["total"])
        for r in Income.objects.filter(
            user=user, transaction_date__gte=window_start, transaction_date__lte=window_end
        )
        .annotate(m=TruncMonth("transaction_date"))
        .values("m")
        .annotate(total=Sum("amount"))
    }
    expense_by_m = {
        (r["m"].year, r["m"].month): float(r["total"])
        for r in Expense.objects.filter(
            user=user, transaction_date__gte=window_start, transaction_date__lte=window_end
        )
        .annotate(m=TruncMonth("transaction_date"))
        .values("m")
        .annotate(total=Sum("amount"))
    }

    monthly_spending_trend = []
    for offset in range(-11, 1):
        y, m = _month_shift(year, month, offset)
        monthly_spending_trend.append(
            {
                "month": m,
                "year": y,
                "label": _month_label(y, m),
                "amount": expense_by_m.get((y, m), 0.0),
            }
        )

    income_vs_expense = []
    for offset in range(-5, 1):
        y, m = _month_shift(year, month, offset)
        income_vs_expense.append(
            {
                "month": m,
                "year": y,
                "label": _month_label(y, m),
                "income": income_by_m.get((y, m), 0.0),
                "expense": expense_by_m.get((y, m), 0.0),
            }
        )

    cat_rows = (
        expenses_month.values("category_id", "category__name", "category__color")
        .annotate(total=Sum("amount"))
        .order_by("-total")
    )
    expense_by_category = []
    for row in cat_rows:
        amt = row["total"] or Decimal("0.00")
        pct = round(float((amt / total_expenses) * Decimal("100")), 2) if total_expenses > 0 else 0.0
        expense_by_category.append(
            {
                "category_id": row["category_id"],
                "name": row["category__name"],
                "color": row["category__color"],
                "amount": float(amt),
                "percentage": pct,
            }
        )

    top_expense_categories = expense_by_category[:5]
    budget_utilization = _budget_rows(user, month, year)

    savings_progress = []
    for g in savings_goals:
        pct = (
            round(min(float((g.current_amount / g.target_amount) * Decimal("100")), 100.0), 2)
            if g.target_amount > 0
            else 0.0
        )
        savings_progress.append(
            {
                "id": g.id,
                "name": g.name,
                "target_amount": float(g.target_amount),
                "current_amount": float(g.current_amount),
                "target_date": g.target_date.isoformat() if g.target_date else None,
                "color": g.color,
                "is_completed": g.is_completed,
                "progress_percentage": pct,
            }
        )

    # Recent 10 transactions (combined income + expense)
    recent_incomes = [
        {
            "id": f"inc-{inc.id}",
            "raw_id": inc.id,
            "type": "income",
            "title": inc.title,
            "amount": float(inc.amount),
            "category_name": inc.category.name,
            "category_color": inc.category.color,
            "payment_method": inc.get_payment_method_display(),
            "transaction_date": inc.transaction_date.isoformat(),
            "created_at": inc.created_at.isoformat(),
        }
        for inc in Income.objects.filter(user=user).select_related("category")[:10]
    ]
    recent_expenses = [
        {
            "id": f"exp-{exp.id}",
            "raw_id": exp.id,
            "type": "expense",
            "title": exp.title,
            "amount": float(exp.amount),
            "category_name": exp.category.name,
            "category_color": exp.category.color,
            "payment_method": exp.get_payment_method_display(),
            "transaction_date": exp.transaction_date.isoformat(),
            "created_at": exp.created_at.isoformat(),
        }
        for exp in Expense.objects.filter(user=user).select_related("category")[:10]
    ]
    recent_transactions = sorted(
        recent_incomes + recent_expenses,
        key=lambda x: (x["transaction_date"], x["created_at"]),
        reverse=True,
    )[:10]

    return {
        "period": {"month": month, "year": year, "label": _month_label(year, month)},
        "summary": {
            "total_income": float(total_income),
            "total_expenses": float(total_expenses),
            "net_balance": float(net_balance),
            "total_savings": float(total_savings),
            "net_savings_contributions": float(net_savings_contributions),
            "available_balance_after_savings": float(available_balance),
        },
        "charts": {
            "income_vs_expense": income_vs_expense,
            "expense_by_category": expense_by_category,
            "monthly_spending_trend": monthly_spending_trend,
        },
        "budget_utilization": budget_utilization,
        "savings_progress": savings_progress,
        "top_expense_categories": top_expense_categories,
        "recent_transactions": recent_transactions,
    }


def build_report_data(
    user,
    report_type: str,
    month: int,
    year: int,
    date_from: date | None = None,
    date_to: date | None = None,
) -> dict:
    """Generate structured report payload (columns, rows, summary) for all 8 report types."""
    if not date_from or not date_to:
        _, last_day = calendar.monthrange(year, month)
        date_from = date(year, month, 1)
        date_to = date(year, month, last_day)

    incomes = Income.objects.filter(
        user=user, transaction_date__gte=date_from, transaction_date__lte=date_to
    ).select_related("category")
    expenses = Expense.objects.filter(
        user=user, transaction_date__gte=date_from, transaction_date__lte=date_to
    ).select_related("category")

    if report_type == "daily":
        daily_map = {}
        for inc in incomes:
            key = inc.transaction_date.isoformat()
            daily_map.setdefault(key, {"date": key, "income": 0.0, "expense": 0.0})
            daily_map[key]["income"] += float(inc.amount)
        for exp in expenses:
            key = exp.transaction_date.isoformat()
            daily_map.setdefault(key, {"date": key, "income": 0.0, "expense": 0.0})
            daily_map[key]["expense"] += float(exp.amount)

        rows = []
        for k in sorted(daily_map.keys(), reverse=True):
            item = daily_map[k]
            rows.append(
                [
                    item["date"],
                    round(item["income"], 2),
                    round(item["expense"], 2),
                    round(item["income"] - item["expense"], 2),
                ]
            )
        return {
            "report_type": "daily",
            "title": f"Daily Income & Expenses ({date_from} to {date_to})",
            "columns": ["Date", "Income", "Expenses", "Net"],
            "rows": rows,
            "summary": {
                "total_income": round(sum(r[1] for r in rows), 2),
                "total_expenses": round(sum(r[2] for r in rows), 2),
            },
        }

    if report_type == "weekly":
        week_map = {}
        for exp in expenses:
            iso_year, iso_week, _ = exp.transaction_date.isocalendar()
            key = f"{iso_year}-W{iso_week:02d}"
            week_start = exp.transaction_date - timedelta(days=exp.transaction_date.weekday())
            week_end = week_start + timedelta(days=6)
            if key not in week_map:
                week_map[key] = {
                    "week": key,
                    "range": f"{week_start.isoformat()} to {week_end.isoformat()}",
                    "count": 0,
                    "total": 0.0,
                }
            week_map[key]["count"] += 1
            week_map[key]["total"] += float(exp.amount)

        rows = [
            [v["week"], v["range"], v["count"], round(v["total"], 2)]
            for _, v in sorted(week_map.items(), reverse=True)
        ]
        return {
            "report_type": "weekly",
            "title": f"Weekly Expense Summary ({date_from} to {date_to})",
            "columns": ["Week", "Date Range", "Transactions", "Total Spent"],
            "rows": rows,
            "summary": {"total_expenses": round(sum(r[3] for r in rows), 2)},
        }

    if report_type == "yearly":
        inc_m = {
            r["m"].month: float(r["total"])
            for r in Income.objects.filter(user=user, transaction_date__year=year)
            .annotate(m=TruncMonth("transaction_date"))
            .values("m")
            .annotate(total=Sum("amount"))
        }
        exp_m = {
            r["m"].month: float(r["total"])
            for r in Expense.objects.filter(user=user, transaction_date__year=year)
            .annotate(m=TruncMonth("transaction_date"))
            .values("m")
            .annotate(total=Sum("amount"))
        }
        rows = []
        for m in range(1, 13):
            inc_val = round(inc_m.get(m, 0.0), 2)
            exp_val = round(exp_m.get(m, 0.0), 2)
            rows.append([calendar.month_name[m], inc_val, exp_val, round(inc_val - exp_val, 2)])
        return {
            "report_type": "yearly",
            "title": f"Yearly Financial Summary ({year})",
            "columns": ["Month", "Income", "Expenses", "Net Balance"],
            "rows": rows,
            "summary": {
                "total_income": round(sum(r[1] for r in rows), 2),
                "total_expenses": round(sum(r[2] for r in rows), 2),
            },
        }

    if report_type == "category":
        total_exp = float(expenses.aggregate(total=Sum("amount"))["total"] or 0.0)
        cat_rows = (
            expenses.values("category__name")
            .annotate(total=Sum("amount"))
            .order_by("-total")
        )
        rows = []
        for r in cat_rows:
            amt = float(r["total"])
            pct = round((amt / total_exp) * 100.0, 2) if total_exp > 0 else 0.0
            rows.append([r["category__name"], round(amt, 2), f"{pct}%"])
        return {
            "report_type": "category",
            "title": f"Category-wise Expenses ({date_from} to {date_to})",
            "columns": ["Category", "Amount Spent", "Share (%)"],
            "rows": rows,
            "summary": {"total_expenses": round(total_exp, 2)},
        }

    if report_type == "income_vs_expense":
        summary = get_dashboard_summary(user, month, year)
        rows = [
            [
                row["label"],
                round(row["income"], 2),
                round(row["expense"], 2),
                round(row["income"] - row["expense"], 2),
            ]
            for row in summary["charts"]["income_vs_expense"]
        ]
        return {
            "report_type": "income_vs_expense",
            "title": f"Income vs Expense Report (6 Months ending {_month_label(year, month)})",
            "columns": ["Month", "Income", "Expenses", "Net Savings/Deficit"],
            "rows": rows,
            "summary": {
                "total_income": round(sum(r[1] for r in rows), 2),
                "total_expenses": round(sum(r[2] for r in rows), 2),
            },
        }

    if report_type == "budget_utilization":
        b_rows = _budget_rows(user, month, year)
        rows = [
            [
                r["category_name"],
                round(r["budget_amount"], 2),
                round(r["spent"], 2),
                round(r["remaining"], 2),
                f"{r['percentage']}%",
                r["status"].upper(),
            ]
            for r in b_rows
        ]
        return {
            "report_type": "budget_utilization",
            "title": f"Budget Utilization Report ({_month_label(year, month)})",
            "columns": ["Category", "Budget", "Spent", "Remaining", "Used (%)", "Status"],
            "rows": rows,
            "summary": {"total_budgets": len(rows)},
        }

    if report_type == "savings_progress":
        goals = SavingsGoal.objects.filter(user=user)
        rows = []
        for g in goals:
            pct = (
                round(min(float((g.current_amount / g.target_amount) * Decimal("100")), 100.0), 2)
                if g.target_amount > 0
                else 0.0
            )
            rows.append(
                [
                    g.name,
                    float(g.target_amount),
                    float(g.current_amount),
                    float(max(g.target_amount - g.current_amount, Decimal("0.00"))),
                    f"{pct}%",
                    "Completed" if g.is_completed else "In Progress",
                    g.target_date.isoformat() if g.target_date else "-",
                ]
            )
        return {
            "report_type": "savings_progress",
            "title": "Savings Progress Report",
            "columns": [
                "Goal",
                "Target",
                "Saved",
                "Remaining",
                "Progress (%)",
                "Status",
                "Target Date",
            ],
            "rows": rows,
            "summary": {"total_goals": len(rows)},
        }

    # Default: "monthly" financial statement (all income + expense entries)
    combined = []
    for inc in incomes:
        combined.append(
            [
                inc.transaction_date.isoformat(),
                "Income",
                inc.title,
                inc.category.name,
                inc.get_payment_method_display(),
                float(inc.amount),
            ]
        )
    for exp in expenses:
        combined.append(
            [
                exp.transaction_date.isoformat(),
                "Expense",
                exp.title,
                exp.category.name,
                exp.get_payment_method_display(),
                float(exp.amount),
            ]
        )
    combined.sort(key=lambda r: r[0], reverse=True)
    tot_inc = sum(r[5] for r in combined if r[1] == "Income")
    tot_exp = sum(r[5] for r in combined if r[1] == "Expense")

    return {
        "report_type": "monthly",
        "title": f"Monthly Financial Statement ({date_from} to {date_to})",
        "columns": ["Date", "Type", "Title", "Category", "Payment Method", "Amount"],
        "rows": combined,
        "summary": {
            "total_income": round(tot_inc, 2),
            "total_expenses": round(tot_exp, 2),
            "net_balance": round(tot_inc - tot_exp, 2),
        },
    }


def export_report_csv(report_data: dict) -> bytes:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([report_data["title"]])
    writer.writerow([])
    writer.writerow(report_data["columns"])
    for row in report_data["rows"]:
        writer.writerow(row)
    return buf.getvalue().encode("utf-8-sig")


def export_report_excel(report_data: dict) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Report"

    ws.append([report_data["title"]])
    ws["A1"].font = Font(bold=True, size=14)
    ws.append([])
    ws.append(report_data["columns"])

    header_fill = PatternFill(start_color="1E293B", end_color="1E293B", fill_type="solid")
    header_font = Font(bold=True, color="FFFFFF")
    for col_idx in range(1, len(report_data["columns"]) + 1):
        cell = ws.cell(row=3, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font

    for row in report_data["rows"]:
        ws.append(row)

    for col in ws.columns:
        max_len = max((len(str(cell.value or "")) for cell in col), default=10)
        ws.column_dimensions[col[0].column_letter].width = min(max_len + 4, 42)

    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def export_report_pdf(report_data: dict, user) -> bytes:
    out = io.BytesIO()
    doc = SimpleDocTemplate(out, pagesize=A4, topMargin=36, bottomMargin=36)
    styles = getSampleStyleSheet()
    elements = [
        Paragraph(f"<b>{report_data['title']}</b>", styles["Title"]),
        Paragraph(
            f"Prepared for: {user.email} | Currency: {user.currency_symbol}",
            styles["Normal"],
        ),
        Spacer(1, 14),
    ]

    table_data = [report_data["columns"]] + [
        [str(cell) for cell in row] for row in report_data["rows"]
    ]
    if len(table_data) == 1:
        table_data.append(["No records found for this period"] + [""] * (len(report_data["columns"]) - 1))

    table = Table(table_data, repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e293b")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.whitesmoke),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
                ("PADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    elements.append(table)
    doc.build(elements)
    return out.getvalue()
