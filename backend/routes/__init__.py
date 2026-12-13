"""
Routes package - API endpoints.
"""

from routes.auth import router as auth_router
from routes.categories import router as categories_router
from routes.oauth import router as oauth_router
from routes.push import router as push_router
from routes.todo import router as todo_router
from routes.users import router as users_router

__all__ = [
    "auth_router",
    "categories_router",
    "oauth_router",
    "push_router",
    "todo_router",
    "users_router",
]
