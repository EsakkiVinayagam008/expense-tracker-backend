from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from django.db import transaction
from django.db.models import ProtectedError
from django.http import HttpResponse
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .filters import ExpenseFilter, IncomeFilter
from .models import Budget, Category, Expense, Income, SavingsGoal, SavingsTransaction
from .serializers import (
    BudgetSerializer,
    CategorySerializer,
    ExpenseSerializer,
    IncomeSerializer,
    SavingsGoalSerializer,
    SavingsTransactionSerializer,
)
from .services import (
    build_report_data,
    export_report_csv,
    export_report_excel,
    export_report_pdf,
    get_dashboard_summary,
)


def _parse_month_year(request):
    today = date.today()
    try:
        month = int(request.query_params.get("month", today.month))
        year = int(request.query_params.get("year", today.year))
    except (TypeError, ValueError):
        return today.month, today.year
    if not (1 <= month <= 12):
        month = today.month
    if not (2000 <= year <= 2100):
        year = today.year
    return month, year


class UserScopedModelViewSet(viewsets.ModelViewSet):
    """Base ViewSet enforcing user ownership on all queries and creations."""

    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return self.queryset.filter(user=self.request.user)

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)


class CategoryViewSet(UserScopedModelViewSet):
    queryset = Category.objects.all()
    serializer_class = CategorySerializer
    pagination_class = None
    filterset_fields = ["type", "is_active"]
    search_fields = ["name"]

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        try:
            return super().destroy(request, *args, **kwargs)
        except ProtectedError:
            return Response(
                {
                    "detail": (
                        "This category is used by existing transactions. "
                        "Deactivate it instead to preserve your history."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

    @action(detail=True, methods=["post"], url_path="toggle-active")
    def toggle_active(self, request, pk=None):
        category = self.get_object()
        category.is_active = not category.is_active
        category.save(update_fields=["is_active"])
        return Response(CategorySerializer(category).data)


class IncomeViewSet(UserScopedModelViewSet):
    queryset = Income.objects.select_related("category").all()
    serializer_class = IncomeSerializer
    filterset_class = IncomeFilter
    search_fields = ["title", "description", "notes", "category__name"]
    ordering_fields = ["transaction_date", "amount", "created_at"]


class ExpenseViewSet(UserScopedModelViewSet):
    queryset = Expense.objects.select_related("category").all()
    serializer_class = ExpenseSerializer
    parser_classes = [MultiPartParser, FormParser, JSONParser]
    filterset_class = ExpenseFilter
    search_fields = ["title", "description", "category__name"]
    ordering_fields = ["transaction_date", "amount", "created_at"]


class BudgetViewSet(UserScopedModelViewSet):
    queryset = Budget.objects.select_related("category").all()
    serializer_class = BudgetSerializer
    pagination_class = None
    filterset_fields = ["month", "year", "category"]


class SavingsGoalViewSet(UserScopedModelViewSet):
    queryset = SavingsGoal.objects.prefetch_related("transactions").all()
    serializer_class = SavingsGoalSerializer
    pagination_class = None

    @action(detail=True, methods=["post"], url_path="transact")
    def transact(self, request, pk=None):
        goal = self.get_object()
        tx_type = request.data.get("transaction_type")
        if tx_type not in (
            SavingsTransaction.TYPE_CONTRIBUTION,
            SavingsTransaction.TYPE_WITHDRAWAL,
        ):
            return Response(
                {"detail": "transaction_type must be 'contribution' or 'withdrawal'."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            amount = Decimal(str(request.data.get("amount", "0")))
        except (InvalidOperation, TypeError):
            return Response(
                {"detail": "A valid positive amount is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if amount <= Decimal("0.00"):
            return Response(
                {"detail": "Amount must be greater than zero."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        raw_date = request.data.get("transaction_date")
        if raw_date:
            try:
                tx_date = date.fromisoformat(str(raw_date))
            except ValueError:
                return Response(
                    {"detail": "Invalid transaction_date. Use YYYY-MM-DD."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
        else:
            tx_date = date.today()

        note = str(request.data.get("note", ""))[:240]

        with transaction.atomic():
            locked_goal = SavingsGoal.objects.select_for_update().get(pk=goal.pk)
            if tx_type == SavingsTransaction.TYPE_WITHDRAWAL:
                if amount > locked_goal.current_amount:
                    return Response(
                        {"detail": "Withdrawal amount exceeds current saved balance."},
                        status=status.HTTP_400_BAD_REQUEST,
                    )
                locked_goal.current_amount -= amount
            else:
                locked_goal.current_amount += amount

            locked_goal.sync_completion_status()
            locked_goal.save(update_fields=["current_amount", "is_completed", "updated_at"])

            tx = SavingsTransaction.objects.create(
                user=request.user,
                goal=locked_goal,
                transaction_type=tx_type,
                amount=amount,
                transaction_date=tx_date,
                note=note,
            )

        return Response(
            {
                "goal": SavingsGoalSerializer(locked_goal).data,
                "transaction": SavingsTransactionSerializer(tx).data,
            },
            status=status.HTTP_200_OK,
        )


class DashboardView(APIView):
    """Return complete dashboard metrics, charts, budgets, savings, and recent transactions."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        month, year = _parse_month_year(request)
        payload = get_dashboard_summary(request.user, month, year)
        return Response(payload, status=status.HTTP_200_OK)


class ReportView(APIView):
    """Return structured JSON report data for any of the 8 supported report types."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        month, year = _parse_month_year(request)
        report_type = request.query_params.get("type", "monthly")
        date_from = self._parse_date(request.query_params.get("date_from"))
        date_to = self._parse_date(request.query_params.get("date_to"))
        data = build_report_data(request.user, report_type, month, year, date_from, date_to)
        return Response(data, status=status.HTTP_200_OK)

    @staticmethod
    def _parse_date(raw):
        if not raw:
            return None
        try:
            return datetime.strptime(raw, "%Y-%m-%d").date()
        except ValueError:
            return None


class ReportExportView(APIView):
    """Export any report as .xlsx, .pdf, or .csv."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        month, year = _parse_month_year(request)
        report_type = request.query_params.get("type", "monthly")
        export_format = request.query_params.get("export_format", "csv").lower()
        date_from = ReportView._parse_date(request.query_params.get("date_from"))
        date_to = ReportView._parse_date(request.query_params.get("date_to"))

        data = build_report_data(request.user, report_type, month, year, date_from, date_to)
        filename_base = f"expense_tracker_{report_type}_{year}_{month:02d}"

        if export_format == "xlsx":
            content = export_report_excel(data)
            resp = HttpResponse(
                content,
                content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
            resp["Content-Disposition"] = f'attachment; filename="{filename_base}.xlsx"'
            return resp

        if export_format == "pdf":
            content = export_report_pdf(data, request.user)
            resp = HttpResponse(content, content_type="application/pdf")
            resp["Content-Disposition"] = f'attachment; filename="{filename_base}.pdf"'
            return resp

        content = export_report_csv(data)
        resp = HttpResponse(content, content_type="text/csv; charset=utf-8")
        resp["Content-Disposition"] = f'attachment; filename="{filename_base}.csv"'
        return resp
