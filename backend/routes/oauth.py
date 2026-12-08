"""
Social login routes - sign-in with Google and GitHub.
"""

from fastapi import APIRouter

from config.oauth import enabled_providers
from models.schemas import ProvidersResponse

router = APIRouter(prefix="/auth", tags=["auth"])


@router.get("/providers")
def list_providers() -> ProvidersResponse:
    """
    List the providers the server is configured for.

    Public: the sign-in page needs it to decide which buttons to show.
    """
    return ProvidersResponse(providers=enabled_providers())
