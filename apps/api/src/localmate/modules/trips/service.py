import io
import json
from datetime import UTC, datetime, time, timedelta
from uuid import UUID

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    Flowable,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from localmate.core.security import hash_token, new_opaque_token
from localmate.modules.bookings.models import Booking
from localmate.modules.experiences.models import Experience, PublicationState
from localmate.modules.guides.models import GuideProfile, VerificationState
from localmate.modules.identity.models import User
from localmate.modules.notifications.models import NotificationOutbox
from localmate.modules.places.models import Place
from localmate.modules.trips.models import (
    Trip,
    TripDay,
    TripItem,
    TripParticipant,
    TripRole,
    TripSavedPlace,
    TripShareLink,
    TripVersion,
)
from localmate.modules.trips.schemas import (
    DayResponse,
    DayUpdate,
    ItemMove,
    ItemResponse,
    ItemWrite,
    ParticipantInvite,
    ParticipantResponse,
    ShareResponse,
    TripCreate,
    TripResponse,
    TripUpdate,
    VersionResponse,
)


class TripError(ValueError):
    pass


class TripService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(self, user: User, body: TripCreate) -> TripResponse:
        now = datetime.now(UTC)
        trip = Trip(
            owner_id=user.id,
            destination_id=body.destination_id,
            title=body.title,
            start_date=body.start_date,
            end_date=body.end_date,
            timezone=body.timezone,
            budget_minor=body.budget_minor,
            currency=body.currency,
            traveller_notes=body.traveller_notes,
            private=True,
            current_version=1,
            created_at=now,
            updated_at=now,
        )
        self.session.add(trip)
        await self.session.flush()
        days = []
        cursor = body.start_date
        order = 0
        while cursor <= body.end_date:
            days.append(
                TripDay(
                    trip_id=trip.id,
                    day_date=cursor,
                    title=None,
                    notes="",
                    sort_order=order,
                )
            )
            cursor += timedelta(days=1)
            order += 1
        self.session.add_all(days)
        await self.session.flush()
        response = await self.response(trip)
        await self._record_version(trip, user.id, "trip.created", response.offline_snapshot)
        return response

    async def list_for(self, user: User) -> list[TripResponse]:
        participant_trip_ids = select(TripParticipant.trip_id).where(
            TripParticipant.user_id == user.id, TripParticipant.status == "accepted"
        )
        items = list(
            await self.session.scalars(
                select(Trip)
                .where((Trip.owner_id == user.id) | (Trip.id.in_(participant_trip_ids)))
                .order_by(Trip.updated_at.desc())
            )
        )
        return [await self.response(item) for item in items]

    async def require(self, trip_id: UUID, user: User, edit: bool = False) -> Trip:
        trip = await self.session.get(Trip, trip_id)
        if not trip:
            raise TripError("Trip not found")
        if trip.owner_id == user.id:
            return trip
        participant = await self.session.scalar(
            select(TripParticipant).where(
                TripParticipant.trip_id == trip.id,
                TripParticipant.user_id == user.id,
                TripParticipant.status == "accepted",
            )
        )
        if not participant or (edit and participant.role != TripRole.EDITOR):
            raise TripError("Trip not found")
        return trip

    async def update(self, trip_id: UUID, user: User, body: TripUpdate) -> TripResponse:
        trip = await self.require(trip_id, user, edit=True)
        self._expect(trip, body.expected_version)
        if body.title is not None:
            trip.title = body.title
        if body.budget_minor is not None:
            trip.budget_minor = body.budget_minor
        if body.traveller_notes is not None:
            trip.traveller_notes = body.traveller_notes
        await self._changed(trip, user.id, "trip.updated")
        return await self.response(trip)

    async def add_item(self, trip_id: UUID, user: User, body: ItemWrite) -> TripResponse:
        trip = await self.require(trip_id, user, edit=True)
        self._expect(trip, body.expected_version)
        day = await self.session.get(TripDay, body.day_id)
        if not day or day.trip_id != trip.id:
            raise TripError("Trip day not found")
        await self._validate_reference(trip, body)
        booking = await self.session.get(Booking, body.booking_id) if body.booking_id else None
        now = datetime.now(UTC)
        self.session.add(
            TripItem(
                trip_id=trip.id,
                day_id=day.id,
                kind=body.kind,
                title=body.title,
                notes=body.notes,
                starts_at=body.starts_at,
                ends_at=body.ends_at,
                sort_order=body.sort_order,
                travel_minutes_from_previous=body.travel_minutes_from_previous,
                estimated_cost_minor=body.estimated_cost_minor,
                place_id=body.place_id,
                experience_id=body.experience_id,
                guide_id=body.guide_id,
                booking_id=body.booking_id,
                booking_starts_at=booking.starts_at if booking else None,
                booking_ends_at=booking.ends_at if booking else None,
                created_at=now,
                updated_at=now,
            )
        )
        await self._changed(trip, user.id, "item.added")
        return await self.response(trip)

    async def update_day(
        self, trip_id: UUID, day_id: UUID, user: User, body: DayUpdate
    ) -> TripResponse:
        trip = await self.require(trip_id, user, edit=True)
        self._expect(trip, body.expected_version)
        day = await self.session.get(TripDay, day_id)
        if not day or day.trip_id != trip.id:
            raise TripError("Trip day not found")
        day.title = body.title
        day.notes = body.notes
        await self._changed(trip, user.id, "day.updated")
        return await self.response(trip)

    async def delete_item(
        self, trip_id: UUID, item_id: UUID, user: User, expected_version: int
    ) -> TripResponse:
        trip = await self.require(trip_id, user, edit=True)
        self._expect(trip, expected_version)
        item = await self.session.get(TripItem, item_id)
        if not item or item.trip_id != trip.id:
            raise TripError("Trip item not found")
        await self.session.delete(item)
        await self._changed(trip, user.id, "item.deleted")
        return await self.response(trip)

    async def move_item(
        self, trip_id: UUID, item_id: UUID, user: User, body: ItemMove
    ) -> TripResponse:
        trip = await self.require(trip_id, user, edit=True)
        self._expect(trip, body.expected_version)
        item = await self.session.get(TripItem, item_id)
        day = await self.session.get(TripDay, body.day_id)
        if not item or item.trip_id != trip.id or not day or day.trip_id != trip.id:
            raise TripError("Trip item not found")
        item.day_id = day.id
        item.starts_at = body.starts_at
        item.ends_at = body.ends_at
        item.sort_order = body.sort_order
        item.travel_minutes_from_previous = body.travel_minutes_from_previous
        item.updated_at = datetime.now(UTC)
        # Intentionally no Booking update: this is only the traveller's itinerary view.
        await self._changed(trip, user.id, "item.moved")
        return await self.response(trip)

    async def save_place(self, trip_id: UUID, place_id: UUID, user: User) -> TripResponse:
        trip = await self.require(trip_id, user, edit=True)
        place = await self.session.get(Place, place_id)
        if not place or place.curation_state != "published":
            raise TripError("Place not found")
        existing = await self.session.scalar(
            select(TripSavedPlace.id).where(
                TripSavedPlace.trip_id == trip.id, TripSavedPlace.place_id == place.id
            )
        )
        if not existing:
            self.session.add(
                TripSavedPlace(
                    trip_id=trip.id,
                    place_id=place.id,
                    saved_by=user.id,
                    saved_at=datetime.now(UTC),
                )
            )
            await self._changed(trip, user.id, "place.saved")
        return await self.response(trip)

    async def invite(
        self, trip_id: UUID, user: User, body: ParticipantInvite
    ) -> ParticipantResponse:
        trip = await self.require(trip_id, user)
        if trip.owner_id != user.id or body.role == TripRole.OWNER:
            raise TripError("Only the owner can invite participants")
        raw = new_opaque_token()
        participant = TripParticipant(
            trip_id=trip.id,
            user_id=None,
            email=str(body.email).lower(),
            role=body.role,
            status="invited",
            invitation_token_hash=hash_token(raw),
            invited_at=datetime.now(UTC),
        )
        self.session.add(participant)
        await self.session.flush()
        return ParticipantResponse(
            id=participant.id,
            email=participant.email,
            role=participant.role,
            status=participant.status,
            invitation_token=raw,
        )

    async def accept_invitation(self, raw_token: str, user: User) -> TripResponse:
        participant = await self.session.scalar(
            select(TripParticipant).where(
                TripParticipant.invitation_token_hash == hash_token(raw_token),
                TripParticipant.status == "invited",
            )
        )
        if not participant or participant.email != user.email.lower():
            raise TripError("Invitation not found")
        participant.user_id = user.id
        participant.status = "accepted"
        participant.accepted_at = datetime.now(UTC)
        participant.invitation_token_hash = None
        trip = await self.session.get(Trip, participant.trip_id)
        assert trip
        await self._changed(trip, user.id, "participant.joined")
        return await self.response(trip)

    async def create_share(self, trip_id: UUID, user: User, days: int) -> ShareResponse:
        trip = await self.require(trip_id, user)
        if trip.owner_id != user.id:
            raise TripError("Only the owner can share this trip")
        raw = new_opaque_token()
        now = datetime.now(UTC)
        link = TripShareLink(
            trip_id=trip.id,
            token_hash=hash_token(raw),
            expires_at=now + timedelta(days=days),
            created_by=user.id,
            created_at=now,
        )
        self.session.add(link)
        await self.session.flush()
        return ShareResponse(
            id=link.id,
            url=f"/shared/trips/{raw}",
            expires_at=link.expires_at,
        )

    async def revoke_share(self, trip_id: UUID, link_id: UUID, user: User) -> None:
        trip = await self.require(trip_id, user)
        link = await self.session.get(TripShareLink, link_id)
        if trip.owner_id != user.id or not link or link.trip_id != trip.id:
            raise TripError("Share link not found")
        link.revoked_at = datetime.now(UTC)

    async def shared(self, raw_token: str) -> TripResponse:
        link = await self.session.scalar(
            select(TripShareLink).where(
                TripShareLink.token_hash == hash_token(raw_token),
                TripShareLink.revoked_at.is_(None),
                TripShareLink.expires_at > datetime.now(UTC),
            )
        )
        if not link:
            raise TripError("Shared trip not found")
        trip = await self.session.get(Trip, link.trip_id)
        assert trip
        return await self.response(trip)

    async def versions(self, trip_id: UUID, user: User) -> list[VersionResponse]:
        trip = await self.require(trip_id, user)
        items = list(
            await self.session.scalars(
                select(TripVersion)
                .where(TripVersion.trip_id == trip.id)
                .order_by(TripVersion.version.desc())
            )
        )
        return [
            VersionResponse(
                version=item.version,
                actor_id=item.actor_id,
                change_type=item.change_type,
                created_at=item.created_at,
                snapshot=json.loads(item.snapshot_json),
            )
            for item in items
        ]

    async def response(self, trip: Trip) -> TripResponse:
        days = list(
            await self.session.scalars(
                select(TripDay).where(TripDay.trip_id == trip.id).order_by(TripDay.sort_order)
            )
        )
        items = list(
            await self.session.scalars(
                select(TripItem)
                .where(TripItem.trip_id == trip.id)
                .order_by(TripItem.day_id, TripItem.sort_order)
            )
        )
        saved = list(
            await self.session.scalars(
                select(TripSavedPlace.place_id).where(TripSavedPlace.trip_id == trip.id)
            )
        )
        spent = sum(item.estimated_cost_minor for item in items)
        day_responses = [DayResponse.model_validate(day, from_attributes=True) for day in days]
        item_responses = [self._item_response(item, days) for item in items]
        snapshot: dict[str, object] = {
            "id": str(trip.id),
            "title": trip.title,
            "start_date": trip.start_date.isoformat(),
            "end_date": trip.end_date.isoformat(),
            "timezone": trip.timezone,
            "budget_minor": trip.budget_minor,
            "spent_minor": spent,
            "remaining_minor": trip.budget_minor - spent,
            "currency": trip.currency,
            "traveller_notes": trip.traveller_notes,
            "current_version": trip.current_version,
            "days": [day.model_dump(mode="json") for day in day_responses],
            "items": [item.model_dump(mode="json") for item in item_responses],
            "saved_place_ids": [str(value) for value in saved],
        }
        return TripResponse(
            id=trip.id,
            owner_id=trip.owner_id,
            title=trip.title,
            destination_id=trip.destination_id,
            start_date=trip.start_date,
            end_date=trip.end_date,
            timezone=trip.timezone,
            budget_minor=trip.budget_minor,
            spent_minor=spent,
            remaining_minor=trip.budget_minor - spent,
            currency=trip.currency,
            traveller_notes=trip.traveller_notes,
            private=trip.private,
            current_version=trip.current_version,
            days=day_responses,
            items=item_responses,
            saved_place_ids=saved,
            offline_snapshot=snapshot,
        )

    async def calendar(self, trip_id: UUID, user: User) -> bytes:
        trip = await self.require(trip_id, user)
        return await self._calendar_bytes(trip)

    async def shared_calendar(self, raw_token: str) -> bytes:
        trip = await self.shared(raw_token)
        entity = await self.session.get(Trip, trip.id)
        assert entity
        return await self._calendar_bytes(entity)

    async def pdf(self, trip_id: UUID, user: User) -> bytes:
        trip = await self.require(trip_id, user)
        return self._pdf_bytes(await self.response(trip))

    async def shared_pdf(self, raw_token: str) -> bytes:
        return self._pdf_bytes(await self.shared(raw_token))

    async def _calendar_bytes(self, trip: Trip) -> bytes:
        response = await self.response(trip)
        days = {day.id: day for day in response.days}
        lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//LocalMate AI//Trip//EN"]
        for item in response.items:
            day = days[item.day_id]
            start = datetime.combine(day.day_date, item.starts_at or time(9))
            end = datetime.combine(day.day_date, item.ends_at or time(10))
            lines.extend(
                [
                    "BEGIN:VEVENT",
                    f"UID:{item.id}@localmate.ai",
                    f"DTSTART:{start.strftime('%Y%m%dT%H%M%S')}",
                    f"DTEND:{end.strftime('%Y%m%dT%H%M%S')}",
                    f"SUMMARY:{self._ics(item.title)}",
                    f"DESCRIPTION:{self._ics(item.notes)}",
                    "END:VEVENT",
                ]
            )
        lines.append("END:VCALENDAR")
        return ("\r\n".join(lines) + "\r\n").encode()

    @staticmethod
    def _pdf_bytes(trip: TripResponse) -> bytes:
        output = io.BytesIO()
        document = SimpleDocTemplate(
            output,
            pagesize=A4,
            rightMargin=18 * mm,
            leftMargin=18 * mm,
            topMargin=18 * mm,
            bottomMargin=18 * mm,
            title=trip.title,
            author="LocalMate AI",
        )
        styles = getSampleStyleSheet()
        title_style = ParagraphStyle(
            "TripTitle",
            parent=styles["Title"],
            textColor=colors.HexColor("#193A34"),
            alignment=TA_CENTER,
            spaceAfter=10,
        )
        story: list[Flowable] = [
            Paragraph(trip.title, title_style),
            Paragraph(
                f"{trip.start_date.isoformat()} to {trip.end_date.isoformat()}",
                styles["Heading2"],
            ),
            Paragraph(
                f"Budget: {trip.currency} {trip.budget_minor / 100:.2f} | "
                f"Planned: {trip.currency} {trip.spent_minor / 100:.2f}",
                styles["BodyText"],
            ),
            Spacer(1, 8),
        ]
        if trip.traveller_notes:
            story.extend(
                [
                    Paragraph("Traveller notes", styles["Heading2"]),
                    Paragraph(trip.traveller_notes, styles["BodyText"]),
                ]
            )
        by_day: dict[UUID, list[ItemResponse]] = {day.id: [] for day in trip.days}
        for item in trip.items:
            by_day[item.day_id].append(item)
        for index, day in enumerate(trip.days):
            if index:
                story.append(PageBreak())
            story.append(
                Paragraph(
                    day.title or day.day_date.strftime("%A, %d %B %Y"),
                    styles["Heading1"],
                )
            )
            if day.notes:
                story.append(Paragraph(day.notes, styles["BodyText"]))
            rows: list[list[object]] = [["Time", "Plan", "Travel", "Cost"]]
            for item in sorted(by_day[day.id], key=lambda value: value.sort_order):
                schedule = item.starts_at.strftime("%H:%M") if item.starts_at else "Flexible"
                warning = " [Booking time unchanged]" if item.booking_schedule_mismatch else ""
                rows.append(
                    [
                        schedule,
                        Paragraph(
                            f"<b>{item.title}</b>{warning}<br/>{item.notes}",
                            styles["BodyText"],
                        ),
                        f"{item.travel_minutes_from_previous} min",
                        f"{trip.currency} {item.estimated_cost_minor / 100:.2f}",
                    ]
                )
            table = Table(rows, colWidths=[24 * mm, 92 * mm, 22 * mm, 28 * mm], repeatRows=1)
            table.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#193A34")),
                        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#D7CDC2")),
                        ("VALIGN", (0, 0), (-1, -1), "TOP"),
                        (
                            "ROWBACKGROUNDS",
                            (0, 1),
                            (-1, -1),
                            [colors.white, colors.HexColor("#F8F3EC")],
                        ),
                        ("PADDING", (0, 0), (-1, -1), 6),
                    ]
                )
            )
            story.extend([Spacer(1, 8), table])

        def footer(canvas: object, doc: object) -> None:
            page = canvas.getPageNumber()  # type: ignore[attr-defined]
            canvas.saveState()  # type: ignore[attr-defined]
            canvas.setFont("Helvetica", 8)  # type: ignore[attr-defined]
            canvas.drawCentredString(A4[0] / 2, 9 * mm, f"LocalMate AI | Page {page}")  # type: ignore[attr-defined]
            canvas.restoreState()  # type: ignore[attr-defined]

        document.build(story, onFirstPage=footer, onLaterPages=footer)
        return output.getvalue()

    async def _validate_reference(self, trip: Trip, body: ItemWrite) -> None:
        if body.place_id:
            place = await self.session.get(Place, body.place_id)
            if not place or place.curation_state != "published":
                raise TripError("Place not found")
        if body.experience_id:
            experience = await self.session.get(Experience, body.experience_id)
            if not experience or experience.state != PublicationState.PUBLISHED:
                raise TripError("Experience not found")
        if body.guide_id:
            guide = await self.session.get(GuideProfile, body.guide_id)
            if not guide or guide.verification_state != VerificationState.APPROVED:
                raise TripError("Guide not found")
        if body.booking_id:
            booking = await self.session.get(Booking, body.booking_id)
            if not booking or booking.traveller_id != trip.owner_id:
                raise TripError("Booking not found")

    async def _changed(self, trip: Trip, actor: UUID, change: str) -> None:
        trip.current_version += 1
        trip.updated_at = datetime.now(UTC)
        await self.session.flush()
        response = await self.response(trip)
        await self._record_version(trip, actor, change, response.offline_snapshot)
        participants = list(
            await self.session.scalars(
                select(TripParticipant.user_id).where(
                    TripParticipant.trip_id == trip.id,
                    TripParticipant.status == "accepted",
                    TripParticipant.user_id.is_not(None),
                    TripParticipant.user_id != actor,
                )
            )
        )
        for participant_id in participants:
            if participant_id:
                self.session.add(
                    NotificationOutbox(
                        user_id=participant_id,
                        event_type="trip.updated",
                        payload_json=json.dumps(
                            {
                                "trip_id": str(trip.id),
                                "version": trip.current_version,
                                "deep_link": f"localmate://trips/{trip.id}",
                            }
                        ),
                        created_at=datetime.now(UTC),
                    )
                )

    async def _record_version(
        self, trip: Trip, actor: UUID, change: str, snapshot: dict[str, object]
    ) -> None:
        self.session.add(
            TripVersion(
                trip_id=trip.id,
                version=trip.current_version,
                actor_id=actor,
                change_type=change,
                snapshot_json=json.dumps(snapshot),
                created_at=datetime.now(UTC),
            )
        )

    @staticmethod
    def _expect(trip: Trip, version: int) -> None:
        if trip.current_version != version:
            raise TripError(f"Trip changed; reload version {trip.current_version}")

    @staticmethod
    def _item_response(item: TripItem, days: list[TripDay]) -> ItemResponse:
        day_date = next(day.day_date for day in days if day.id == item.day_id)
        mismatch = False
        if item.booking_id and item.booking_starts_at:
            mismatch = day_date != item.booking_starts_at.date() or (
                item.starts_at is not None
                and item.starts_at.replace(tzinfo=None)
                != item.booking_starts_at.timetz().replace(tzinfo=None)
            )
        return ItemResponse(
            id=item.id,
            day_id=item.day_id,
            kind=item.kind,
            title=item.title,
            notes=item.notes,
            starts_at=item.starts_at,
            ends_at=item.ends_at,
            sort_order=item.sort_order,
            travel_minutes_from_previous=item.travel_minutes_from_previous,
            estimated_cost_minor=item.estimated_cost_minor,
            place_id=item.place_id,
            experience_id=item.experience_id,
            guide_id=item.guide_id,
            booking_id=item.booking_id,
            booking_schedule_mismatch=mismatch,
        )

    @staticmethod
    def _ics(value: str) -> str:
        escaped = value.replace("\\", "\\\\")
        escaped = escaped.replace(";", "\\;").replace(",", "\\,")
        return escaped.replace("\n", "\\n")
