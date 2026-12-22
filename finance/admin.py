from django.contrib import admin
from .models import Budget, Category, Expense, Income, SavingsGoal, SavingsTransaction

admin.site.register(Category)
admin.site.register(Income)
admin.site.register(Expense)
admin.site.register(Budget)
admin.site.register(SavingsGoal)
admin.site.register(SavingsTransaction)
