from decimal import Decimal
import os
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q

PAYMENT_METHOD_CHOICES = [
    ("bank_transfer", "Bank Transfer"),
    ("upi", "UPI"),
    ("cash", "Cash"),
    ("credit_card", "Credit Card"),
    ("debit_card", "Debit Card"),
    ("wallet", "Digital Wallet"),
    ("other", "Other"),
]


def validate_receipt_file(file_obj):
    """Validate receipt file size (max 5 MB) and allowed extensions."""
    max_size = 5 * 1024 * 1024
    if file_obj.size > max_size:
        raise ValidationError("Receipt file size must not exceed 5 MB.")
    ext = os.path.splitext(file_obj.name)[1].lower()
    allowed = {".jpg", ".jpeg", ".png", ".webp", ".pdf"}
    if ext not in allowed:
        raise ValidationError("Allowed receipt formats: JPG, JPEG, PNG, WEBP, PDF.")


class Category(models.Model):
    """Income or Expense category scoped to a user."""

    TYPE_EXPENSE = "expense"
    TYPE_INCOME = "income"
    TYPE_CHOICES = [
        (TYPE_EXPENSE, "Expense"),
        (TYPE_INCOME, "Income"),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="categories"
    )
    name = models.CharField(max_length=80)
    type = models.CharField(max_length=10, choices=TYPE_CHOICES)
    icon = models.CharField(max_length=40, default="tag")
    color = models.CharField(max_length=16, default="#6366f1")
    is_default = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["type", "name"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "name", "type"], name="unique_user_category_name_type"
            )
        ]

    def __str__(self) -> str:
        return f"{self.name} ({self.type})"


class Income(models.Model):
    """Incoming money record for a user."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="incomes"
    )
    title = models.CharField(max_length=160)
    amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    category = models.ForeignKey(
        Category, on_delete=models.PROTECT, related_name="incomes"
    )
    payment_method = models.CharField(
        max_length=32, choices=PAYMENT_METHOD_CHOICES, default="bank_transfer"
    )
    transaction_date = models.DateField(db_index=True)
    description = models.TextField(blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-transaction_date", "-created_at"]

    def __str__(self) -> str:
        return f"{self.title} - {self.amount}"


class Expense(models.Model):
    """Daily spending record for a user."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="expenses"
    )
    title = models.CharField(max_length=160)
    amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    category = models.ForeignKey(
        Category, on_delete=models.PROTECT, related_name="expenses"
    )
    payment_method = models.CharField(
        max_length=32, choices=PAYMENT_METHOD_CHOICES, default="upi"
    )
    transaction_date = models.DateField(db_index=True)
    description = models.TextField(blank=True)
    receipt = models.FileField(
        upload_to="receipts/%Y/%m/",
        blank=True,
        null=True,
        validators=[validate_receipt_file],
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-transaction_date", "-created_at"]

    def __str__(self) -> str:
        return f"{self.title} - {self.amount}"


class Budget(models.Model):
    """Monthly overall (category=None) or category-wise spending limit."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="budgets"
    )
    category = models.ForeignKey(
        Category,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="budgets",
    )
    month = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(12)]
    )
    year = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(2000), MaxValueValidator(2100)]
    )
    amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-year", "-month", "category__name"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "category", "month", "year"],
                condition=Q(category__isnull=False),
                name="unique_user_category_budget_month",
            ),
            models.UniqueConstraint(
                fields=["user", "month", "year"],
                condition=Q(category__isnull=True),
                name="unique_user_overall_budget_month",
            ),
        ]

    def __str__(self) -> str:
        label = self.category.name if self.category else "Overall"
        return f"{label} ({self.month}/{self.year}): {self.amount}"


class SavingsGoal(models.Model):
    """Personal savings goal kept separate from expenses."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="savings_goals"
    )
    name = models.CharField(max_length=160)
    target_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    current_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0.00"))],
    )
    target_date = models.DateField(null=True, blank=True)
    description = models.TextField(blank=True)
    color = models.CharField(max_length=16, default="#10b981")
    is_completed = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["is_completed", "-created_at"]

    def sync_completion_status(self):
        self.is_completed = self.current_amount >= self.target_amount

    def __str__(self) -> str:
        return f"{self.name} ({self.current_amount}/{self.target_amount})"


class SavingsTransaction(models.Model):
    """Contribution or withdrawal/adjustment for a savings goal."""

    TYPE_CONTRIBUTION = "contribution"
    TYPE_WITHDRAWAL = "withdrawal"
    TYPE_CHOICES = [
        (TYPE_CONTRIBUTION, "Contribution"),
        (TYPE_WITHDRAWAL, "Withdrawal"),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="savings_transactions",
    )
    goal = models.ForeignKey(
        SavingsGoal, on_delete=models.CASCADE, related_name="transactions"
    )
    transaction_type = models.CharField(max_length=16, choices=TYPE_CHOICES)
    amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    transaction_date = models.DateField(db_index=True)
    note = models.CharField(max_length=240, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-transaction_date", "-created_at"]

    def __str__(self) -> str:
        return f"{self.goal.name}: {self.transaction_type} {self.amount}"
