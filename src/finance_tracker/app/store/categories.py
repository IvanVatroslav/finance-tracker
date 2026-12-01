"""The seeded taxonomy plus each user's own categories."""

from __future__ import annotations

import re
import unicodedata

from finance_tracker.app.store.core import Store, param


def category_slug(name: str) -> str:
    """'Kućni ljubimci' -> 'u_kucni_ljubimci'; a user's own category id."""
    ascii_ = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    slug = re.sub(r"[^a-z0-9]+", "_", ascii_.lower()).strip("_")[:30]
    return f"u_{slug or 'kategorija'}"


class Categories:
    def __init__(self, store: Store):
        self._store = store

    def categories(self, user_id: str | None = None) -> list[dict]:
        """The seeded taxonomy plus the caller's own categories (custom = true)."""
        seed = self._store.cached(
            "categories",
            f"select category_id, name, is_transfer, is_income from `{self._store.project}.core.categories` order by name",
            [],
        )
        if not user_id:
            return seed
        own = self._store.cached(
            "user_categories",
            f"""
            select category_id, name, false as is_transfer, false as is_income
            from `{self._store.project}.core.user_categories` where user_id = @user_id order by name
            """,
            [param("user_id", "STRING", user_id)],
        )
        return [{**category, "custom": False} for category in seed] + [
            {**category, "custom": True} for category in own
        ]

    def add_category(self, user_id: str, name: str) -> dict:
        """A category of the caller's own. Same name twice returns the existing one."""
        category_id = category_slug(name)
        for category in self.categories(user_id):
            if category["category_id"] == category_id:
                return category
        self._store.run(
            f"""
            insert into `{self._store.project}.core.user_categories` (user_id, category_id, name, created_at)
            values (@user_id, @category_id, @name, current_timestamp())
            """,
            [
                param("user_id", "STRING", user_id),
                param("category_id", "STRING", category_id),
                param("name", "STRING", name.strip()),
            ],
        )
        self._store.cache.clear()
        return {
            "category_id": category_id,
            "name": name.strip(),
            "is_transfer": False,
            "is_income": False,
            "custom": True,
        }
