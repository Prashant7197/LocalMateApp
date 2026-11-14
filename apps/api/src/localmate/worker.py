import asyncio
from collections.abc import Awaitable, Callable

from celery import Celery  # type: ignore[import-untyped]

from localmate.core.config import get_settings

settings = get_settings()


def run_async[T](operation: Callable[[], Awaitable[T]]) -> T:
    async def wrapped() -> T:
        from localmate.db.session import engine

        try:
            return await operation()
        finally:
            await engine.dispose()

    return asyncio.run(wrapped())


app = Celery("localmate", broker=settings.celery_broker_url, backend=settings.celery_result_backend)
app.conf.update(
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    broker_connection_retry_on_startup=True,
    task_default_retry_delay=30,
    task_routes={"*.dead_letter": {"queue": "dead_letter"}},
    worker_prefetch_multiplier=1,
)
app.conf.beat_schedule = {
    "expire-live-tour-location": {
        "task": "live_tours.maintain",
        "schedule": 60.0,
    },
    "maintain-safety-check-ins-and-retention": {
        "task": "safety.maintain",
        "schedule": 60.0,
    },
    "enforce-platform-retention-and-deletion": {
        "task": "platform.enforce_retention",
        "schedule": 3600.0,
    },
    "expire-stay-booking-holds": {
        "task": "stay_bookings.expire",
        "schedule": 30.0,
    },
}


@app.task(name="bookings.expire_requests")  # type: ignore[untyped-decorator]
def expire_booking_requests() -> int:
    from localmate.db.session import async_session_factory
    from localmate.modules.bookings.service import BookingService

    async def run() -> int:
        async with async_session_factory() as session:
            count = await BookingService(session, settings).expire_requests()
            await session.commit()
            return count

    return run_async(run)


@app.task(name="stay_bookings.expire")  # type: ignore[untyped-decorator]
def expire_stay_booking_holds() -> int:
    from localmate.db.session import async_session_factory
    from localmate.modules.stay_bookings.service import StayBookingService

    async def run() -> int:
        async with async_session_factory() as session:
            count = await StayBookingService(session, settings).expire()
            await session.commit()
            return count

    return run_async(run)


@app.task(name="payments.process_due_payouts")  # type: ignore[untyped-decorator]
def process_due_payouts() -> int:
    from localmate.db.session import async_session_factory
    from localmate.modules.payments.provider import payment_provider
    from localmate.modules.payments.service import PaymentService

    async def run() -> int:
        async with async_session_factory() as session:
            count = await PaymentService(
                session, settings, payment_provider(settings)
            ).process_due_payouts()
            await session.commit()
            return count

    return run_async(run)


@app.task(name="notifications.dispatch")  # type: ignore[untyped-decorator]
def dispatch_notifications() -> int:
    from localmate.db.session import async_session_factory
    from localmate.modules.notifications.service import NotificationService

    async def run() -> int:
        async with async_session_factory() as session:
            service = NotificationService(session, settings)
            expanded = await service.expand_outbox()
            delivered = await service.deliver_pending()
            await session.commit()
            return expanded + delivered

    return run_async(run)


@app.task(name="chat.enforce_retention")  # type: ignore[untyped-decorator]
def enforce_chat_retention() -> int:
    from localmate.db.session import async_session_factory
    from localmate.modules.chat.service import ChatService

    async def run() -> int:
        async with async_session_factory() as session:
            count = await ChatService(session, settings).enforce_retention()
            await session.commit()
            return count

    return run_async(run)


@app.task(name="consultations.maintain")  # type: ignore[untyped-decorator]
def maintain_consultations() -> int:
    from localmate.db.session import async_session_factory
    from localmate.modules.consultations.provider import consultation_provider
    from localmate.modules.consultations.service import ConsultationService

    async def run() -> int:
        async with async_session_factory() as session:
            service = ConsultationService(session, settings, consultation_provider(settings))
            count = await service.expire_requests() + await service.terminate_due()
            await session.commit()
            return count

    return run_async(run)


@app.task(name="live_tours.maintain")  # type: ignore[untyped-decorator]
def maintain_live_tours() -> int:
    from localmate.db.session import async_session_factory
    from localmate.modules.live_tours.service import LiveTourService

    async def run() -> int:
        async with async_session_factory() as session:
            count = await LiveTourService(session, settings).maintain()
            await session.commit()
            return count

    return run_async(run)


@app.task(name="safety.maintain")  # type: ignore[untyped-decorator]
def maintain_safety() -> int:
    from localmate.db.session import async_session_factory
    from localmate.modules.guides.storage import object_store
    from localmate.modules.safety.service import SafetyService

    async def run() -> int:
        async with async_session_factory() as session:
            count = await SafetyService(session, settings, object_store(settings)).maintain()
            await session.commit()
            return count

    return run_async(run)


@app.task(
    name="platform.enforce_retention",
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_jitter=True,
    max_retries=5,
)  # type: ignore[untyped-decorator]
def maintain_platform_data() -> int:
    from localmate.core.maintenance import enforce_retention
    from localmate.db.session import async_session_factory

    async def run() -> int:
        async with async_session_factory() as session:
            count = await enforce_retention(session, settings)
            await session.commit()
            return count

    return run_async(run)
