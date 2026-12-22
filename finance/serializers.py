from decimal import Decimal
from django.db.models import Sum
from rest_framework import serializers

from .models import Budget, Category, Expense, Income, SavingsGoal, SavingsTransaction


class CategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = (
            "id",
            "name",
            "type",
            "icon",
            "color",
            "is_default",
            "is_active",
            "created_at",
        )
        read_only_fields = ("id", "is_default", "created_at")

    def validate(self, attrs):
        user = self.context["request"].user
        name = attrs.get("name", getattr(self.instance, "name", "")).strip()
        cat_type = attrs.get("type", getattr(self.instance, "type", ""))
        qs = Category.objects.filter(user=user, name__iexact=name, type=cat_type)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError(
                {"name": "A category with this name and type already exists."}
            )
        attrs["name"] = name
        return attrs


class IncomeSerializer(serializers.ModelSerializer):
    category_name = serializers.CharField(source="category.name", read_only=True)
    category_color = serializers.CharField(source="category.color", read_only=True)
    category_icon = serializers.CharField(source="category.icon", read_only=True)
    payment_method_label = serializers.CharField(
        source="get_payment_method_display", read_only=True
    )

    class Meta:
        model = Income
        fields = (
            "id",
            "title",
            "amount",
            "category",
            "category_name",
            "category_color",
            "category_icon",
            "payment_method",
            "payment_method_label",
            "transaction_date",
            "description",
            "notes",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "created_at", "updated_at")

    def validate_category(self, category):
        user = self.context["request"].user
        if category.user_id != user.id:
            raise serializers.ValidationError("Invalid category.")
        if category.type != Category.TYPE_INCOME:
            raise serializers.ValidationError("Selected category must be an income category.")
        return category


class ExpenseSerializer(serializers.ModelSerializer):
    category_name = serializers.CharField(source="category.name", read_only=True)
    category_color = serializers.CharField(source="category.color", read_only=True)
    category_icon = serializers.CharField(source="category.icon", read_only=True)
    payment_method_label = serializers.CharField(
        source="get_payment_method_display", read_only=True
    )

    class Meta:
        model = Expense
        fields = (
            "id",
            "title",
            "amount",
            "category",
            "category_name",
            "category_color",
            "category_icon",
            "payment_method",
            "payment_method_label",
            "transaction_date",
            "description",
            "receipt",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "created_at", "updated_at")

    def validate_category(self, category):
        user = self.context["request"].user
        if category.user_id != user.id:
            raise serializers.ValidationError("Invalid category.")
        if category.type != Category.TYPE_EXPENSE:
            raise serializers.ValidationError("Selected category must be an expense category.")
        return category


class BudgetSerializer(serializers.ModelSerializer):
    category_name = serializers.SerializerMethodField(read_only=True)
    category_color = serializers.SerializerMethodField(read_only=True)
    spent = serializers.SerializerMethodField(read_only=True)
    remaining = serializers.SerializerMethodField(read_only=True)
    percentage = serializers.SerializerMethodField(read_only=True)
    status = serializers.SerializerMethodField(read_only=True)

    class Meta:
        model = Budget
        fields = (
            "id",
            "category",
            "category_name",
            "category_color",
            "month",
            "year",
            "amount",
            "spent",
            "remaining",
            "percentage",
            "status",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "created_at", "updated_at")

    def get_category_name(self, obj) -> str:
        return obj.category.name if obj.category else "Overall Monthly Budget"

    def get_category_color(self, obj) -> str:
        return obj.category.color if obj.category else "#6366f1"

    def _get_spent(self, obj) -> Decimal:
        cache_attr = "_cached_spent"
        if hasattr(obj, cache_attr):
            return getattr(obj, cache_attr)
        qs = Expense.objects.filter(
            user=obj.user,
            transaction_date__year=obj.year,
            transaction_date__month=obj.month,
        )
        if obj.category_id is not None:
            qs = qs.filter(category_id=obj.category_id)
        total = qs.aggregate(total=Sum("amount"))["total"] or Decimal("0.00")
        setattr(obj, cache_attr, total)
        return total

    def get_spent(self, obj) -> float:
        return float(self._get_spent(obj))

    def get_remaining(self, obj) -> float:
        return float(obj.amount - self._get_spent(obj))

    def get_percentage(self, obj) -> float:
        if obj.amount <= 0:
            return 0.0
        pct = (self._get_spent(obj) / obj.amount) * Decimal("100")
        return round(float(pct), 2)

    def get_status(self, obj) -> str:
        spent = self._get_spent(obj)
        if spent > obj.amount:
            return "exceeded"
        pct = (spent / obj.amount) * Decimal("100") if obj.amount > 0 else Decimal("0")
        if pct >= Decimal("80"):
            return "warning"
        return "normal"

    def validate_category(self, category):
        if category is None:
            return None
        user = self.context["request"].user
        if category.user_id != user.id:
            raise serializers.ValidationError("Invalid category.")
        if category.type != Category.TYPE_EXPENSE:
            raise serializers.ValidationError("Budgets can only be set on expense categories.")
        return category

    def validate(self, attrs):
        user = self.context["request"].user
        category = attrs.get("category", getattr(self.instance, "category", None))
        month = attrs.get("month", getattr(self.instance, "month", None))
        year = attrs.get("year", getattr(self.instance, "year", None))

        qs = Budget.objects.filter(user=user, month=month, year=year)
        if category is None:
            qs = qs.filter(category__isnull=True)
        else:
            qs = qs.filter(category=category)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            label = category.name if category else "Overall Monthly Budget"
            raise serializers.ValidationError(
                f"A budget for {label} in {month:02d}/{year} already exists."
            )
        return attrs


class SavingsTransactionSerializer(serializers.ModelSerializer):
    goal_name = serializers.CharField(source="goal.name", read_only=True)

    class Meta:
        model = SavingsTransaction
        fields = (
            "id",
            "goal",
            "goal_name",
            "transaction_type",
            "amount",
            "transaction_date",
            "note",
            "created_at",
        )
        read_only_fields = ("id", "goal", "created_at")


class SavingsGoalSerializer(serializers.ModelSerializer):
    progress_percentage = serializers.SerializerMethodField(read_only=True)
    remaining_amount = serializers.SerializerMethodField(read_only=True)
    recent_transactions = serializers.SerializerMethodField(read_only=True)

    class Meta:
        model = SavingsGoal
        fields = (
            "id",
            "name",
            "target_amount",
            "current_amount",
            "target_date",
            "description",
            "color",
            "is_completed",
            "progress_percentage",
            "remaining_amount",
            "recent_transactions",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "is_completed", "created_at", "updated_at")

    def get_progress_percentage(self, obj) -> float:
        if obj.target_amount <= 0:
            return 0.0
        pct = (obj.current_amount / obj.target_amount) * Decimal("100")
        return round(min(float(pct), 100.0), 2)

    def get_remaining_amount(self, obj) -> float:
        return float(max(obj.target_amount - obj.current_amount, Decimal("0.00")))

    def get_recent_transactions(self, obj):
        txns = obj.transactions.all()[:5]
        return SavingsTransactionSerializer(txns, many=True).data

    def create(self, validated_data):
        goal = SavingsGoal(**validated_data)
        goal.sync_completion_status()
        goal.save()
        return goal

    def update(self, instance, validated_data):
        for attr, val in validated_data.items():
            setattr(instance, attr, val)
        instance.sync_completion_status()
        instance.save()
        return instance
