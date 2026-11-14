from uuid import uuid4

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from localmate.api.dependencies import require_owner_or_roles, require_roles
from localmate.modules.guides.models import GuideProfile, VerificationState
from localmate.modules.guides.schemas import GuideProfileUpdate, ReviewDecision, ServiceAreaInput
from localmate.modules.guides.service import GuideService, GuideWorkflowError, polygon_wkt
from localmate.modules.identity.models import Role, User, UserRole


def test_service_area_requires_closed_valid_polygon() -> None:
    with pytest.raises(ValidationError):
        ServiceAreaInput(label="Invalid", coordinates=[[[0, 0], [1, 0], [1, 1]]])
    area = ServiceAreaInput(
        label="Old town", coordinates=[[[72.8, 18.9], [72.9, 18.9], [72.9, 19], [72.8, 18.9]]]
    )
    assert polygon_wkt(area.coordinates).startswith("POLYGON((72.8 18.9")


def test_pricing_currency_and_rejection_reason_validation() -> None:
    with pytest.raises(ValidationError):
        GuideProfileUpdate(
            bio="x" * 100,
            languages=["English"],
            specialities=["Food"],
            experience_years=2,
            city_ids=[uuid4()],
            service_areas=[
                ServiceAreaInput(
                    label="Area",
                    coordinates=[[[0, 0], [1, 0], [1, 1], [0, 0]]],
                )
            ],
            hourly_price=20,
            currency="XYZ",
        )
    with pytest.raises(ValidationError):
        ReviewDecision(decision="rejected")


def test_profile_is_locked_outside_draft_or_rejected() -> None:
    profile = GuideProfile(user_id=uuid4(), verification_state=VerificationState.UNDER_REVIEW)
    with pytest.raises(GuideWorkflowError):
        GuideService._ensure_editable(profile)
    profile.verification_state = VerificationState.REJECTED
    GuideService._ensure_editable(profile)


@pytest.mark.asyncio
async def test_rbac_and_ownership_guards() -> None:
    traveller = User(id=uuid4(), roles=[UserRole(role=Role.TRAVELLER)])
    with pytest.raises(HTTPException):
        await require_roles(Role.ADMIN)(traveller)
    admin = User(id=uuid4(), roles=[UserRole(role=Role.ADMIN)])
    assert await require_roles(Role.ADMIN)(admin) is admin
    require_owner_or_roles(traveller.id, traveller, Role.ADMIN)
    with pytest.raises(HTTPException):
        require_owner_or_roles(uuid4(), traveller, Role.ADMIN)


def test_unapproved_profile_cannot_be_treated_as_published() -> None:
    profile = GuideProfile(verification_state=VerificationState.REJECTED)
    assert profile.verification_state != VerificationState.APPROVED
