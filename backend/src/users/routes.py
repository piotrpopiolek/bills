from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from src.db.main import get_session
from src.deps import CurrentUser
from src.users.schemas import UsageStats, UserWithUsageResponse
from src.users.services import UserService

router = APIRouter()


async def get_user_service(
    session: Annotated[AsyncSession, Depends(get_session)],
) -> UserService:
    return UserService(session)


ServiceDependency = Annotated[UserService, Depends(get_user_service)]


@router.get(
    "/me",
    response_model=UserWithUsageResponse,
    status_code=status.HTTP_200_OK,
    summary="Get current user profile with usage statistics",
    description="Get current authenticated user profile including freemium usage statistics (bills processed this month, monthly limit, remaining bills).",
)
async def get_current_user_profile(
    current_user: CurrentUser, service: ServiceDependency
) -> UserWithUsageResponse:
    """
    Get current authenticated user profile with usage statistics.

    This endpoint requires authentication via JWT access token.
    Returns user profile along with freemium usage tracking:
    - Number of bills processed in current month
    - Monthly limit (100 for free tier)
    - Remaining bills available this month

    Args:
        current_user: Current authenticated user (injected by dependency)
        service: UserService dependency

    Returns:
        UserWithUsageResponse with user profile and usage statistics

    Raises:
        401: If token is invalid or user not found
    """

    usage_data = await service.get_user_usage_stats(current_user.id)

    # Build response
    return UserWithUsageResponse(
        id=current_user.id,
        external_id=current_user.external_id,
        is_active=current_user.is_active,
        created_at=current_user.created_at,
        updated_at=current_user.updated_at,
        usage=UsageStats(**usage_data),
    )
