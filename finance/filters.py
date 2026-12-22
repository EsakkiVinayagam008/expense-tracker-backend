import django_filters
from .models import Expense, Income


class IncomeFilter(django_filters.FilterSet):
    date_from = django_filters.DateFilter(field_name="transaction_date", lookup_expr="gte")
    date_to = django_filters.DateFilter(field_name="transaction_date", lookup_expr="lte")
    month = django_filters.NumberFilter(field_name="transaction_date__month")
    year = django_filters.NumberFilter(field_name="transaction_date__year")
    category = django_filters.NumberFilter(field_name="category_id")
    payment_method = django_filters.CharFilter(field_name="payment_method")

    class Meta:
        model = Income
        fields = ["category", "payment_method", "date_from", "date_to", "month", "year"]


class ExpenseFilter(django_filters.FilterSet):
    date_from = django_filters.DateFilter(field_name="transaction_date", lookup_expr="gte")
    date_to = django_filters.DateFilter(field_name="transaction_date", lookup_expr="lte")
    month = django_filters.NumberFilter(field_name="transaction_date__month")
    year = django_filters.NumberFilter(field_name="transaction_date__year")
    category = django_filters.NumberFilter(field_name="category_id")
    payment_method = django_filters.CharFilter(field_name="payment_method")

    class Meta:
        model = Expense
        fields = ["category", "payment_method", "date_from", "date_to", "month", "year"]
