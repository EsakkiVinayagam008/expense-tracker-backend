from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    BudgetViewSet,
    CategoryViewSet,
    DashboardView,
    ExpenseViewSet,
    IncomeViewSet,
    ReportExportView,
    ReportView,
    SavingsGoalViewSet,
)

router = DefaultRouter()
router.register(r"categories", CategoryViewSet, basename="category")
router.register(r"incomes", IncomeViewSet, basename="income")
router.register(r"expenses", ExpenseViewSet, basename="expense")
router.register(r"budgets", BudgetViewSet, basename="budget")
router.register(r"savings-goals", SavingsGoalViewSet, basename="savings-goal")

urlpatterns = [
    path("", include(router.urls)),
    path("dashboard/", DashboardView.as_view(), name="dashboard"),
    path("reports/", ReportView.as_view(), name="reports"),
    path("reports/export/", ReportExportView.as_view(), name="reports-export"),
]
