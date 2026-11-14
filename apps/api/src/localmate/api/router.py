from fastapi import APIRouter

from localmate.modules import DOMAIN_MODULES
from localmate.modules.accommodations.router import admin_router as accommodation_admin_router
from localmate.modules.accommodations.router import owner_router as accommodation_owner_router
from localmate.modules.accommodations.router import router as accommodation_router
from localmate.modules.administration.router import router as administration_router
from localmate.modules.ai.router import router as ai_router
from localmate.modules.availability.router import router as availability_router
from localmate.modules.bookings.router import router as bookings_router
from localmate.modules.chat.router import router as chat_router
from localmate.modules.consultations.router import router as consultations_router
from localmate.modules.destinations.router import admin_router as demo_admin_router
from localmate.modules.destinations.router import router as destinations_router
from localmate.modules.experiences.router import router as experiences_router
from localmate.modules.guides.router import admin_router as guide_admin_router
from localmate.modules.guides.router import router as guides_router
from localmate.modules.identity.router import router as identity_router
from localmate.modules.live_tours.router import router as live_tours_router
from localmate.modules.notifications.router import router as notifications_router
from localmate.modules.payments.router import admin_router as finance_router
from localmate.modules.payments.router import router as payments_router
from localmate.modules.places.router import admin_router as places_admin_router
from localmate.modules.places.router import router as places_router
from localmate.modules.profiles.router import router as profiles_router
from localmate.modules.reviews.router import admin_router as reviews_admin_router
from localmate.modules.reviews.router import router as reviews_router
from localmate.modules.safety.router import admin_router as safety_admin_router
from localmate.modules.safety.router import router as safety_router
from localmate.modules.search.router import router as search_router
from localmate.modules.stay_bookings.router import router as stay_bookings_router
from localmate.modules.stays.router import router as stays_router
from localmate.modules.trips.router import public_router as public_trips_router
from localmate.modules.trips.router import router as trips_router

api_router = APIRouter()
api_router.include_router(identity_router)
api_router.include_router(administration_router)
api_router.include_router(accommodation_router)
api_router.include_router(accommodation_owner_router)
api_router.include_router(accommodation_admin_router)
api_router.include_router(profiles_router)
api_router.include_router(guides_router)
api_router.include_router(guide_admin_router)
api_router.include_router(places_router)
api_router.include_router(places_admin_router)
api_router.include_router(experiences_router)
api_router.include_router(availability_router)
api_router.include_router(ai_router)
api_router.include_router(bookings_router)
api_router.include_router(payments_router)
api_router.include_router(finance_router)
api_router.include_router(chat_router)
api_router.include_router(consultations_router)
api_router.include_router(notifications_router)
api_router.include_router(trips_router)
api_router.include_router(public_trips_router)
api_router.include_router(live_tours_router)
api_router.include_router(reviews_router)
api_router.include_router(reviews_admin_router)
api_router.include_router(safety_router)
api_router.include_router(safety_admin_router)
api_router.include_router(search_router)
api_router.include_router(stays_router)
api_router.include_router(stay_bookings_router)
# After accommodation routes so /properties/search and /properties/compare match first.
api_router.include_router(destinations_router)
api_router.include_router(demo_admin_router)
for name in DOMAIN_MODULES - {
    "identity",
    "profiles",
    "guides",
    "places",
    "experiences",
    "availability",
    "ai",
    "bookings",
    "payments",
    "chat",
    "consultations",
    "notifications",
    "trips",
    "live_tours",
    "reviews",
    "safety",
    "administration",
}:
    api_router.include_router(APIRouter(prefix=f"/{name}", tags=[name]))
