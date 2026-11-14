from sqlalchemy import MetaData
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    metadata = MetaData(
        naming_convention={
            "ix": "ix_%(column_0_label)s",
            "uq": "uq_%(table_name)s_%(column_0_name)s",
            "pk": "pk_%(table_name)s",
        }
    )


# Import model modules so Alembic discovers every table through Base.metadata.
from localmate.modules.accommodations import models as accommodation_models  # noqa: E402,F401
from localmate.modules.administration import models as administration_models  # noqa: E402,F401
from localmate.modules.ai import models as ai_models  # noqa: E402,F401
from localmate.modules.availability import models as availability_models  # noqa: E402,F401
from localmate.modules.bookings import models as booking_models  # noqa: E402,F401
from localmate.modules.chat import models as chat_models  # noqa: E402,F401
from localmate.modules.consultations import models as consultation_models  # noqa: E402,F401
from localmate.modules.experiences import models as experience_models  # noqa: E402,F401
from localmate.modules.guides import models as guide_models  # noqa: E402,F401
from localmate.modules.identity import models as identity_models  # noqa: E402,F401
from localmate.modules.live_tours import models as live_tour_models  # noqa: E402,F401
from localmate.modules.notifications import models as notification_models  # noqa: E402,F401
from localmate.modules.payments import models as payment_models  # noqa: E402,F401
from localmate.modules.places import models as place_models  # noqa: E402,F401
from localmate.modules.profiles import models as profile_models  # noqa: E402,F401
from localmate.modules.reviews import models as review_models  # noqa: E402,F401
from localmate.modules.safety import models as safety_models  # noqa: E402,F401
from localmate.modules.stays import models as stay_models  # noqa: E402,F401
from localmate.modules.stay_bookings import models as stay_booking_models  # noqa: E402,F401
from localmate.modules.trips import models as trip_models  # noqa: E402,F401
