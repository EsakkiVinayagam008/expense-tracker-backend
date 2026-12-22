from django.conf import settings
from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import Category

DEFAULT_EXPENSE_CATEGORIES = [
    ("Food", "utensils", "#f97316"),
    ("Travel", "plane", "#38bdf8"),
    ("Shopping", "shopping-bag", "#a855f7"),
    ("Rent", "home", "#ec4899"),
    ("Electricity", "zap", "#eab308"),
    ("Medical", "heart-pulse", "#ef4444"),
    ("Entertainment", "film", "#6366f1"),
]

DEFAULT_INCOME_CATEGORIES = [
    ("Salary", "briefcase", "#10b981"),
    ("Freelance", "laptop", "#14b8a6"),
    ("Business", "building-2", "#3b82f6"),
    ("Interest", "percent", "#84cc16"),
    ("Bonus", "gift", "#f59e0b"),
    ("Other Income", "wallet", "#8b5cf6"),
]


def seed_default_categories(user):
    """Create default expense and income categories for a newly created user."""
    categories = [
        Category(
            user=user,
            name=name,
            type=Category.TYPE_EXPENSE,
            icon=icon,
            color=color,
            is_default=True,
        )
        for name, icon, color in DEFAULT_EXPENSE_CATEGORIES
    ] + [
        Category(
            user=user,
            name=name,
            type=Category.TYPE_INCOME,
            icon=icon,
            color=color,
            is_default=True,
        )
        for name, icon, color in DEFAULT_INCOME_CATEGORIES
    ]
    Category.objects.bulk_create(categories, ignore_conflicts=True)


@receiver(post_save, sender=settings.AUTH_USER_MODEL)
def create_user_default_categories(sender, instance, created, **kwargs):
    if created:
        seed_default_categories(instance)
