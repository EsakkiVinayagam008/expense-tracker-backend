from datetime import date
from decimal import Decimal
from django.contrib.auth import get_user_model
from rest_framework import status
from rest_framework.test import APITestCase

from finance.models import Category

User = get_user_model()


class FinanceModuleTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="owner",
            email="owner@example.com",
            password="StrongPassword!99",
        )
        self.other = User.objects.create_user(
            username="other",
            email="other@example.com",
            password="StrongPassword!99",
        )
        self.client.force_authenticate(user=self.user)

    def test_default_categories_seeded_and_user_isolation(self):
        self.assertTrue(
            Category.objects.filter(user=self.user, name="Food", type="expense").exists()
        )
        self.assertTrue(
            Category.objects.filter(user=self.user, name="Salary", type="income").exists()
        )

        salary_cat = Category.objects.get(user=self.user, name="Salary", type="income")
        inc_res = self.client.post(
            "/api/incomes/",
            {
                "title": "Monthly Salary",
                "amount": "50000.00",
                "category": salary_cat.id,
                "payment_method": "bank_transfer",
                "transaction_date": "2026-12-01",
                "description": "December salary",
            },
            format="json",
        )
        self.assertEqual(inc_res.status_code, status.HTTP_201_CREATED)
        inc_id = inc_res.data["id"]

        # Other user cannot access owner's income
        self.client.force_authenticate(user=self.other)
        forbidden = self.client.get(f"/api/incomes/{inc_id}/")
        self.assertEqual(forbidden.status_code, status.HTTP_404_NOT_FOUND)

    def test_dashboard_calculations_budgets_savings_and_exports(self):
        salary_cat = Category.objects.get(user=self.user, name="Salary", type="income")
        food_cat = Category.objects.get(user=self.user, name="Food", type="expense")
        travel_cat = Category.objects.get(user=self.user, name="Travel", type="expense")

        # Income: 50,000
        self.client.post(
            "/api/incomes/",
            {
                "title": "Salary",
                "amount": "50000.00",
                "category": salary_cat.id,
                "payment_method": "bank_transfer",
                "transaction_date": "2026-12-05",
            },
            format="json",
        )
        # Expenses: Food 4,200 (84% of 5,000 -> warning), Travel 3,500 (> 3,000 -> exceeded)
        self.client.post(
            "/api/expenses/",
            {
                "title": "Groceries",
                "amount": "4200.00",
                "category": food_cat.id,
                "payment_method": "upi",
                "transaction_date": "2026-12-06",
            },
            format="json",
        )
        self.client.post(
            "/api/expenses/",
            {
                "title": "Flight",
                "amount": "3500.00",
                "category": travel_cat.id,
                "payment_method": "credit_card",
                "transaction_date": "2026-12-07",
            },
            format="json",
        )

        # Budgets
        self.client.post(
            "/api/budgets/",
            {"category": food_cat.id, "month": 12, "year": 2026, "amount": "5000.00"},
            format="json",
        )
        self.client.post(
            "/api/budgets/",
            {"category": travel_cat.id, "month": 12, "year": 2026, "amount": "3000.00"},
            format="json",
        )

        # Savings goal + contribution (10,000)
        goal_res = self.client.post(
            "/api/savings-goals/",
            {"name": "Emergency Fund", "target_amount": "50000.00", "current_amount": "0.00"},
            format="json",
        )
        self.assertEqual(goal_res.status_code, status.HTTP_201_CREATED)
        goal_id = goal_res.data["id"]

        tx_res = self.client.post(
            f"/api/savings-goals/{goal_id}/transact/",
            {
                "transaction_type": "contribution",
                "amount": "10000.00",
                "transaction_date": "2026-12-08",
                "note": "December saving",
            },
            format="json",
        )
        self.assertEqual(tx_res.status_code, status.HTTP_200_OK)
        self.assertEqual(Decimal(tx_res.data["goal"]["current_amount"]), Decimal("10000.00"))

        # Dashboard verification
        dash = self.client.get("/api/dashboard/?month=12&year=2026")
        self.assertEqual(dash.status_code, status.HTTP_200_OK)
        summary = dash.data["summary"]
        self.assertEqual(summary["total_income"], 50000.0)
        self.assertEqual(summary["total_expenses"], 7700.0)
        self.assertEqual(summary["net_balance"], 42300.0)
        self.assertEqual(summary["total_savings"], 10000.0)
        self.assertEqual(summary["available_balance_after_savings"], 32300.0)

        statuses = {b["category_name"]: b["status"] for b in dash.data["budget_utilization"]}
        self.assertEqual(statuses["Food"], "warning")
        self.assertEqual(statuses["Travel"], "exceeded")

        # Reports & Exports
        for r_type in [
            "daily",
            "weekly",
            "monthly",
            "yearly",
            "category",
            "income_vs_expense",
            "budget_utilization",
            "savings_progress",
        ]:
            r_res = self.client.get(f"/api/reports/?type={r_type}&month=12&year=2026")
            self.assertEqual(r_res.status_code, status.HTTP_200_OK)

        for fmt in ["csv", "xlsx", "pdf"]:
            exp_res = self.client.get(
                f"/api/reports/export/?type=monthly&export_format={fmt}&month=12&year=2026"
            )
            self.assertEqual(exp_res.status_code, status.HTTP_200_OK)
            self.assertGreater(len(exp_res.content), 50)
