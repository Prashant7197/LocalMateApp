"""Demo travel dataset.

Two kinds of content live here and are kept deliberately distinct:

* **Real places** (destinations, cities, attractions). Names are real; coordinates
  and images come only from ``data/wikimedia.json`` (Wikipedia/Wikimedia Commons,
  with licence and attribution). Descriptions are short editorial summaries
  written for this project. No opening hours, entry fees or prices are stated.
* **Fictional records** (guides, stays, experiences). These are invented demo
  profiles. They are labelled as demo everywhere they are shown, have no contact
  details, no photos of people, no ratings, and stays have no bookable inventory.

Everything seeded from this module is registered in ``demo_records`` so it can be
removed with ``python -m localmate.demo cleanup``.
"""

from __future__ import annotations

from dataclasses import dataclass, field

VERIFICATION_UNVERIFIED = "unverified"
KNOWLEDGE_NOTE = (
    "Editorial summary prepared for development. General guidance only — check the "
    "linked sources for current details."
)


@dataclass(frozen=True)
class Source:
    title: str
    url: str


@dataclass(frozen=True)
class Knowledge:
    topic: str
    title: str
    content: str
    sources: tuple[Source, ...] = ()


@dataclass(frozen=True)
class DestinationSeed:
    key: str
    name: str
    country_code: str
    country: str
    region_type: str
    summary: str
    # Approximate bounding box (west, south, east, north) used to relate cities and
    # guides to the destination. Not a precise administrative border.
    bounds: tuple[float, float, float, float]
    center_city: str
    cover_attractions: tuple[str, ...]
    knowledge: tuple[Knowledge, ...]


@dataclass(frozen=True)
class CitySeed:
    key: str
    name: str
    country_code: str
    wikipedia_title: str


@dataclass(frozen=True)
class CategorySeed:
    slug: str
    name: str
    icon: str


@dataclass(frozen=True)
class AttractionSeed:
    key: str
    destination: str
    wikipedia_title: str
    name: str
    town: str
    category: str
    description: str
    hidden_gem_reason: str | None = None


@dataclass(frozen=True)
class GuideSeed:
    key: str
    name: str
    destination: str
    city: str
    languages: tuple[str, ...]
    specialities: tuple[str, ...]
    experience_years: int
    hourly_price: str
    currency: str
    bio: str


@dataclass(frozen=True)
class StaySeed:
    key: str
    name: str
    destination: str
    city: str
    category: str
    region: str
    description: str
    amenities: tuple[str, ...]
    illustrative_image_from: str
    timezone: str


@dataclass(frozen=True)
class ExperienceSeed:
    key: str
    guide: str
    destination: str
    type: str
    title: str
    summary: str
    description: str
    duration_minutes: int
    base_price: str
    currency: str
    meeting_area: str
    image_from: str
    specialities: tuple[str, ...] = field(default_factory=tuple)


# --------------------------------------------------------------------- sources

UK_TOURISM = Source("Uttarakhand Tourism (official)", "https://uttarakhandtourism.gov.in/")
UK_WIKI = Source("Wikipedia: Uttarakhand", "https://en.wikipedia.org/wiki/Uttarakhand")
LONDON_TOURISM = Source("Visit London (official)", "https://www.visitlondon.com/")
LONDON_TFL = Source("Transport for London", "https://tfl.gov.uk/")
LONDON_WIKI = Source("Wikipedia: London", "https://en.wikipedia.org/wiki/London")
TH_TOURISM = Source("Tourism Authority of Thailand (official)", "https://www.tourismthailand.org/")
TH_WIKI = Source("Wikipedia: Thailand", "https://en.wikipedia.org/wiki/Thailand")

# ---------------------------------------------------------------- destinations

DESTINATIONS: tuple[DestinationSeed, ...] = (
    DestinationSeed(
        key="uttarakhand",
        name="Uttarakhand",
        country_code="IN",
        country="India",
        region_type="state",
        summary=(
            "A Himalayan state in northern India known for hill towns such as Mussoorie "
            "and Nainital, the riverside pilgrimage towns of Rishikesh and Haridwar on the "
            "Ganges, high-altitude temples, and national parks including Jim Corbett."
        ),
        bounds=(77.55, 28.70, 81.05, 31.48),
        center_city="dehradun",
        cover_attractions=("naini-lake", "lakshman-jhula", "kempty-falls"),
        knowledge=(
            Knowledge(
                "overview",
                "About Uttarakhand",
                "Uttarakhand stretches from the Ganges plains up to Himalayan peaks. Most "
                "visitors combine a hill station (Mussoorie, Nainital) with the spiritual "
                "towns of Rishikesh and Haridwar, wildlife at Jim Corbett, or a mountain trek. "
                "Dehradun, the capital, is the usual gateway by road, rail and air.",
                (UK_TOURISM, UK_WIKI),
            ),
            Knowledge(
                "highlights",
                "Where to go",
                "Dehradun — gateway city with forest walks and the Forest Research Institute. "
                "Mussoorie — colonial-era hill station above the Doon valley. Rishikesh — yoga "
                "centres, ashrams and river rafting on the Ganges. Haridwar — one of Hinduism's "
                "holiest cities, known for the evening Ganga aarti. Nainital — lake town in the "
                "Kumaon hills. Jim Corbett National Park — India's oldest national park.",
                (UK_TOURISM,),
            ),
            Knowledge(
                "culture",
                "Culture and etiquette",
                "The state's two cultural regions are Garhwal (west) and Kumaon (east). Many "
                "towns are pilgrimage sites: dress modestly at temples and ghats, remove shoes "
                "where asked, and note that some holy towns restrict alcohol and meat.",
                (UK_WIKI,),
            ),
            Knowledge(
                "languages",
                "Languages",
                "Hindi is widely spoken and understood; Garhwali and Kumaoni are regional "
                "languages. English is common in tourism businesses in larger towns.",
                (UK_WIKI,),
            ),
            Knowledge(
                "best_time",
                "When to visit",
                "Spring and autumn are generally the most comfortable seasons. The monsoon "
                "months can bring landslides and road closures in the hills, and higher areas "
                "become very cold in winter. Check current conditions before travelling.",
                (UK_TOURISM,),
            ),
            Knowledge(
                "getting_around",
                "Getting around",
                "Hill towns are reached by road; journeys are slow on mountain roads, so "
                "allow extra time. Trains serve Dehradun, Haridwar and Kathgodam (for "
                "Nainital). Shared taxis and buses connect most towns.",
                (UK_TOURISM,),
            ),
            Knowledge(
                "travel_tips",
                "Travel tips",
                "Carry layers — hill evenings are cool even in summer. Mountain roads close "
                "after heavy rain, so keep spare days. Book wildlife safaris in national parks "
                "through official channels in advance.",
                (UK_TOURISM,),
            ),
            Knowledge(
                "local_experiences",
                "Local experiences",
                "Watch the evening Ganga aarti at Har Ki Pauri, take a yoga class in Rishikesh, "
                "go on a guided forest or birding walk, and try regional Garhwali and Kumaoni "
                "home cooking.",
                (UK_TOURISM,),
            ),
        ),
    ),
    DestinationSeed(
        key="london",
        name="London",
        country_code="GB",
        country="United Kingdom",
        region_type="city",
        summary=(
            "The UK's capital, combining royal landmarks, world-class free museums, large "
            "parks, markets and distinct neighbourhoods along the River Thames."
        ),
        bounds=(-0.51, 51.28, 0.33, 51.69),
        center_city="london",
        cover_attractions=("tower-bridge", "westminster-abbey", "british-museum"),
        knowledge=(
            Knowledge(
                "overview",
                "About London",
                "London spans many neighbourhoods, each with its own character — from "
                "Westminster's landmarks to the markets of Camden and Borough. Many major "
                "national museums offer free general admission.",
                (LONDON_TOURISM, LONDON_WIKI),
            ),
            Knowledge(
                "highlights",
                "Where to go",
                "Westminster — Parliament, Westminster Abbey and Buckingham Palace nearby. The "
                "City and Tower Hill — the Tower of London, Tower Bridge and St Paul's. South "
                "Bank — Tate Modern and riverside walks. South Kensington — the Natural History "
                "Museum and neighbouring museums. Greenwich — maritime history and the Royal "
                "Observatory.",
                (LONDON_TOURISM,),
            ),
            Knowledge(
                "culture",
                "Culture and etiquette",
                "Queue patiently, stand on the right on escalators, and tipping around "
                "10–12.5% is customary in sit-down restaurants when service isn't included.",
                (LONDON_TOURISM,),
            ),
            Knowledge(
                "languages",
                "Languages",
                "English is the main language; London is highly multilingual.",
                (LONDON_WIKI,),
            ),
            Knowledge(
                "best_time",
                "When to visit",
                "London is a year-round destination. Late spring to early autumn has longer "
                "days and outdoor events; winter brings shorter days and seasonal markets.",
                (LONDON_TOURISM,),
            ),
            Knowledge(
                "getting_around",
                "Getting around",
                "The Underground, buses, Overground and river services cover the city. "
                "Contactless payment works across most of the network; check Transport for "
                "London for routes and current disruptions.",
                (LONDON_TFL,),
            ),
            Knowledge(
                "travel_tips",
                "Travel tips",
                "Weather changes quickly — carry a light waterproof. Book timed tickets for "
                "popular paid attractions ahead, and walk between nearby central sights, which "
                "are often closer than the Tube map suggests.",
                (LONDON_TOURISM,),
            ),
            Knowledge(
                "local_experiences",
                "Local experiences",
                "Browse Borough or Camden markets, see a West End show, picnic in a royal park, "
                "and take a riverside walk along the South Bank.",
                (LONDON_TOURISM,),
            ),
        ),
    ),
    DestinationSeed(
        key="thailand",
        name="Thailand",
        country_code="TH",
        country="Thailand",
        region_type="country",
        summary=(
            "A Southeast Asian country known for ornate Buddhist temples, the energy of "
            "Bangkok, the mountain culture of Chiang Mai, and island and beach regions "
            "around Phuket and Krabi."
        ),
        bounds=(97.34, 5.61, 105.64, 20.46),
        center_city="bangkok",
        cover_attractions=("wat-arun", "grand-palace", "railay"),
        knowledge=(
            Knowledge(
                "overview",
                "About Thailand",
                "Most first trips combine Bangkok's temples and markets with the north "
                "(Chiang Mai) or the Andaman coast (Phuket, Krabi). Historic former capitals "
                "such as Ayutthaya and Sukhothai are popular cultural detours.",
                (TH_TOURISM, TH_WIKI),
            ),
            Knowledge(
                "highlights",
                "Where to go",
                "Bangkok — the Grand Palace, riverside temples and night markets. Chiang Mai — "
                "old-city temples, mountain viewpoints and crafts. Phuket — beaches and the "
                "Big Buddha viewpoint. Krabi — limestone cliffs, Railay and island trips. "
                "Ayutthaya — temple ruins of the former royal capital.",
                (TH_TOURISM,),
            ),
            Knowledge(
                "culture",
                "Culture and etiquette",
                "Cover shoulders and knees at temples and remove shoes before entering "
                "buildings. The monarchy is deeply respected and protected by law. Avoid "
                "touching people's heads or pointing feet at people or Buddha images.",
                (TH_TOURISM,),
            ),
            Knowledge(
                "languages",
                "Languages",
                "Thai is the national language. English is common in major tourist areas; a "
                "few Thai greetings such as “sawasdee” are appreciated.",
                (TH_WIKI,),
            ),
            Knowledge(
                "best_time",
                "When to visit",
                "Seasons differ by region: much of the country is drier and cooler from about "
                "November to February, while the Andaman and Gulf coasts have different monsoon "
                "patterns. Check regional conditions for your dates.",
                (TH_TOURISM,),
            ),
            Knowledge(
                "getting_around",
                "Getting around",
                "Domestic flights connect Bangkok with Chiang Mai, Phuket and Krabi. Bangkok "
                "has BTS Skytrain and MRT metro lines plus river boats; overnight trains and "
                "buses link many regions.",
                (TH_TOURISM,),
            ),
            Knowledge(
                "travel_tips",
                "Travel tips",
                "Use licensed taxis or ride-hailing apps and agree prices for tuk-tuks before "
                "riding. Stay hydrated in the heat and use reef-safe sunscreen on island trips.",
                (TH_TOURISM,),
            ),
            Knowledge(
                "local_experiences",
                "Local experiences",
                "Join a Thai cooking class, explore night markets, visit temples at quieter "
                "early hours, and take a long-tail boat trip around Krabi's islands.",
                (TH_TOURISM,),
            ),
        ),
    ),
)

# ---------------------------------------------------------------------- cities

CITIES: tuple[CitySeed, ...] = (
    CitySeed("dehradun", "Dehradun", "IN", "Dehradun"),
    CitySeed("mussoorie", "Mussoorie", "IN", "Mussoorie"),
    CitySeed("rishikesh", "Rishikesh", "IN", "Rishikesh"),
    CitySeed("nainital", "Nainital", "IN", "Nainital"),
    CitySeed("london", "London", "GB", "London"),
    CitySeed("bangkok", "Bangkok", "TH", "Bangkok"),
    CitySeed("chiang-mai", "Chiang Mai", "TH", "Chiang Mai"),
    CitySeed("krabi", "Krabi", "TH", "Krabi (town)"),
)

# ------------------------------------------------------------------ categories

CATEGORIES: tuple[CategorySeed, ...] = (
    CategorySeed("nature", "Nature", "leaf-outline"),
    CategorySeed("heritage", "Historical places", "business-outline"),
    CategorySeed("religious", "Religious places", "flower-outline"),
    CategorySeed("museum", "Museums", "library-outline"),
    CategorySeed("market", "Markets & food", "basket-outline"),
    CategorySeed("park", "Parks & gardens", "rose-outline"),
    CategorySeed("beach", "Beaches & islands", "sunny-outline"),
    CategorySeed("adventure", "Adventure", "trail-sign-outline"),
)

# ----------------------------------------------------------------- attractions

ATTRACTIONS: tuple[AttractionSeed, ...] = (
    # Uttarakhand
    AttractionSeed(
        "fri-dehradun",
        "uttarakhand",
        "Forest Research Institute (India)",
        "Forest Research Institute",
        "Dehradun",
        "heritage",
        "A forestry research campus whose grand colonial-era main building and museums are a popular stop in Dehradun.",
    ),
    AttractionSeed(
        "sahastradhara",
        "uttarakhand",
        "Sahastradhara",
        "Sahastradhara",
        "Dehradun",
        "nature",
        "A spot of small waterfalls and limestone formations on the edge of Dehradun, popular for short day trips.",
    ),
    AttractionSeed(
        "kempty-falls",
        "uttarakhand",
        "Kempty Falls",
        "Kempty Falls",
        "Mussoorie",
        "nature",
        "A waterfall in the hills near Mussoorie, one of the best-known excursions from the town.",
    ),
    AttractionSeed(
        "landour",
        "uttarakhand",
        "Landour",
        "Landour",
        "Mussoorie",
        "heritage",
        "A quiet cantonment area above Mussoorie with old churches, forest walks and long-standing bakeries.",
        "Quieter than Mussoorie's Mall Road, with heritage lanes and forest views.",
    ),
    AttractionSeed(
        "lakshman-jhula",
        "uttarakhand",
        "Lakshman Jhula",
        "Lakshman Jhula",
        "Rishikesh",
        "religious",
        "An iconic suspension bridge over the Ganges in Rishikesh, surrounded by temples and riverside cafés.",
    ),
    AttractionSeed(
        "parmarth-niketan",
        "uttarakhand",
        "Parmarth Niketan",
        "Parmarth Niketan",
        "Rishikesh",
        "religious",
        "A large riverside ashram in Rishikesh known for its evening Ganga aarti and yoga programmes.",
    ),
    AttractionSeed(
        "har-ki-pauri",
        "uttarakhand",
        "Har Ki Pauri",
        "Har Ki Pauri",
        "Haridwar",
        "religious",
        "The most famous ghat in Haridwar, where crowds gather on the Ganges for the evening aarti.",
    ),
    AttractionSeed(
        "mansa-devi",
        "uttarakhand",
        "Mansa Devi Temple, Haridwar",
        "Mansa Devi Temple",
        "Haridwar",
        "religious",
        "A hilltop temple above Haridwar reached by steps or cable car, with views over the city.",
    ),
    AttractionSeed(
        "naini-lake",
        "uttarakhand",
        "Naini Lake",
        "Naini Lake",
        "Nainital",
        "nature",
        "The lake at the heart of Nainital, ringed by hills and promenades, known for rowing boats.",
    ),
    AttractionSeed(
        "jim-corbett",
        "uttarakhand",
        "Jim Corbett National Park",
        "Jim Corbett National Park",
        "Ramnagar",
        "nature",
        "India's oldest national park, known for tiger conservation, grasslands and river valleys. Safaris operate through official zones.",
    ),
    AttractionSeed(
        "valley-of-flowers",
        "uttarakhand",
        "Valley of Flowers National Park",
        "Valley of Flowers National Park",
        "Chamoli",
        "adventure",
        "A high-altitude Himalayan valley and UNESCO World Heritage Site known for alpine flowers, reached on foot.",
        "A seasonal trek-only valley that rewards planning.",
    ),
    AttractionSeed(
        "kedarnath",
        "uttarakhand",
        "Kedarnath Temple",
        "Kedarnath Temple",
        "Kedarnath",
        "religious",
        "A revered Himalayan Shiva temple and major pilgrimage site, reached by a mountain trek; open seasonally.",
    ),
    # London
    AttractionSeed(
        "tower-of-london",
        "london",
        "Tower of London",
        "Tower of London",
        "London",
        "heritage",
        "A historic castle on the Thames with nearly a thousand years of history, home to the Crown Jewels.",
    ),
    AttractionSeed(
        "tower-bridge",
        "london",
        "Tower Bridge",
        "Tower Bridge",
        "London",
        "heritage",
        "London's famous Victorian bascule bridge beside the Tower of London, with walkways offering river views.",
    ),
    AttractionSeed(
        "british-museum",
        "london",
        "British Museum",
        "British Museum",
        "London",
        "museum",
        "A vast museum of world history and culture in Bloomsbury; general admission is free.",
    ),
    AttractionSeed(
        "westminster-abbey",
        "london",
        "Westminster Abbey",
        "Westminster Abbey",
        "London",
        "religious",
        "A Gothic church and coronation site at the heart of Westminster, close to the Houses of Parliament.",
    ),
    AttractionSeed(
        "buckingham-palace",
        "london",
        "Buckingham Palace",
        "Buckingham Palace",
        "London",
        "heritage",
        "The monarch's London residence, known for the Changing of the Guard ceremony outside.",
    ),
    AttractionSeed(
        "hyde-park",
        "london",
        "Hyde Park, London",
        "Hyde Park",
        "London",
        "park",
        "One of London's largest royal parks, with the Serpentine lake and space for walks and picnics.",
    ),
    AttractionSeed(
        "natural-history-museum",
        "london",
        "Natural History Museum, London",
        "Natural History Museum",
        "London",
        "museum",
        "A South Kensington museum of natural science in a striking Victorian building; general admission is free.",
    ),
    AttractionSeed(
        "tate-modern",
        "london",
        "Tate Modern",
        "Tate Modern",
        "London",
        "museum",
        "A modern and contemporary art gallery in a former power station on the South Bank.",
    ),
    AttractionSeed(
        "borough-market",
        "london",
        "Borough Market",
        "Borough Market",
        "London",
        "market",
        "One of London's oldest food markets, near London Bridge, known for produce and street food.",
    ),
    AttractionSeed(
        "camden-market",
        "london",
        "Camden Market",
        "Camden Market",
        "London",
        "market",
        "A sprawling set of markets by the canal in Camden, with stalls, food and alternative culture.",
        "Lively canal-side markets away from the central landmarks.",
    ),
    AttractionSeed(
        "royal-observatory",
        "london",
        "Royal Observatory, Greenwich",
        "Royal Observatory, Greenwich",
        "London",
        "museum",
        "The historic observatory on the Prime Meridian in Greenwich Park, with views over the city.",
    ),
    AttractionSeed(
        "kew-gardens",
        "london",
        "Royal Botanic Gardens, Kew",
        "Kew Gardens",
        "London",
        "park",
        "World-famous botanic gardens in south-west London and a UNESCO World Heritage Site.",
    ),
    # Thailand
    AttractionSeed(
        "grand-palace",
        "thailand",
        "Grand Palace",
        "Grand Palace",
        "Bangkok",
        "heritage",
        "The former royal residence complex in Bangkok, including the Temple of the Emerald Buddha. Strict dress codes apply.",
    ),
    AttractionSeed(
        "wat-arun",
        "thailand",
        "Wat Arun",
        "Wat Arun",
        "Bangkok",
        "religious",
        "The riverside Temple of Dawn in Bangkok, known for its tall, porcelain-decorated central spire.",
    ),
    AttractionSeed(
        "wat-pho",
        "thailand",
        "Wat Pho",
        "Wat Pho",
        "Bangkok",
        "religious",
        "A large Bangkok temple complex famous for its reclining Buddha and as a centre of traditional Thai massage.",
    ),
    AttractionSeed(
        "chatuchak",
        "thailand",
        "Chatuchak Weekend Market",
        "Chatuchak Weekend Market",
        "Bangkok",
        "market",
        "One of the world's largest weekend markets, with thousands of stalls selling crafts, clothes and food.",
    ),
    AttractionSeed(
        "ayutthaya",
        "thailand",
        "Ayutthaya Historical Park",
        "Ayutthaya Historical Park",
        "Ayutthaya",
        "heritage",
        "Ruins of the former Siamese capital, a UNESCO World Heritage Site and a popular day trip from Bangkok.",
    ),
    AttractionSeed(
        "doi-suthep",
        "thailand",
        "Wat Phra That Doi Suthep",
        "Wat Phra That Doi Suthep",
        "Chiang Mai",
        "religious",
        "A mountainside temple overlooking Chiang Mai, reached by a winding road and a long naga staircase.",
    ),
    AttractionSeed(
        "wat-chedi-luang",
        "thailand",
        "Wat Chedi Luang",
        "Wat Chedi Luang",
        "Chiang Mai",
        "religious",
        "A temple in Chiang Mai's old city centred on the ruins of a large historic chedi.",
    ),
    AttractionSeed(
        "doi-inthanon",
        "thailand",
        "Doi Inthanon National Park",
        "Doi Inthanon National Park",
        "Chiang Mai",
        "nature",
        "A national park around Thailand's highest mountain, with waterfalls, forest trails and cool air.",
        "Cool mountain forests that contrast with the lowland heat.",
    ),
    AttractionSeed(
        "phuket-old-town",
        "thailand",
        "Phuket Old Town",
        "Phuket Old Town",
        "Phuket",
        "heritage",
        "The historic centre of Phuket Town, known for colourful Sino-Portuguese shophouses, cafés and a Sunday walking street.",
    ),
    AttractionSeed(
        "phi-phi",
        "thailand",
        "Phi Phi Islands",
        "Phi Phi Islands",
        "Krabi",
        "beach",
        "An island group between Phuket and Krabi known for limestone cliffs, beaches and clear water.",
    ),
    AttractionSeed(
        "railay",
        "thailand",
        "Railay Beach",
        "Railay Beach",
        "Krabi",
        "beach",
        "A peninsula near Krabi reachable by boat, known for beaches and limestone cliffs popular with climbers.",
    ),
)

# ------------------------------------------------------- fictional demo guides

GUIDES: tuple[GuideSeed, ...] = (
    GuideSeed(
        "aarav-negi",
        "Aarav Negi",
        "uttarakhand",
        "mussoorie",
        ("Hindi", "English", "Garhwali"),
        ("sightseeing", "heritage walks", "photography"),
        6,
        "900.00",
        "INR",
        "Fictional demo guide. Grew up in the Mussoorie hills and leads relaxed sightseeing days around Landour, Kempty Falls and the old town.",
    ),
    GuideSeed(
        "meera-rawat",
        "Meera Rawat",
        "uttarakhand",
        "rishikesh",
        ("Hindi", "English"),
        ("yoga and wellness", "riverside culture", "aarti visits"),
        4,
        "800.00",
        "INR",
        "Fictional demo guide. Introduces visitors to Rishikesh's ashrams, ghats and evening aarti, with time for a beginner yoga session.",
    ),
    GuideSeed(
        "kabir-bisht",
        "Kabir Bisht",
        "uttarakhand",
        "nainital",
        ("Hindi", "English", "Kumaoni"),
        ("nature walks", "birding", "wildlife"),
        8,
        "1100.00",
        "INR",
        "Fictional demo guide. Leads lakeside and forest walks around Nainital and helps plan trips to Jim Corbett National Park.",
    ),
    GuideSeed(
        "eleanor-hughes",
        "Eleanor Hughes",
        "london",
        "london",
        ("English", "French"),
        ("historical places", "royal London", "architecture"),
        10,
        "55.00",
        "GBP",
        "Fictional demo guide. Specialises in history walks from the Tower of London to Westminster.",
    ),
    GuideSeed(
        "rohan-mehta",
        "Rohan Mehta",
        "london",
        "london",
        ("English", "Hindi", "Gujarati"),
        ("museums", "food markets", "neighbourhoods"),
        5,
        "45.00",
        "GBP",
        "Fictional demo guide. Plans museum mornings and market afternoons, from Bloomsbury to Borough Market.",
    ),
    GuideSeed(
        "nattaya-srisuk",
        "Nattaya Srisuk",
        "thailand",
        "bangkok",
        ("Thai", "English"),
        ("local culture", "temples", "street food"),
        7,
        "1500.00",
        "THB",
        "Fictional demo guide. Guides respectful temple visits and evening food walks in Bangkok.",
    ),
    GuideSeed(
        "somchai-wongsakul",
        "Somchai Wongsakul",
        "thailand",
        "chiang-mai",
        ("Thai", "English", "Mandarin"),
        ("crafts", "cooking", "mountain temples"),
        9,
        "1300.00",
        "THB",
        "Fictional demo guide. Shares Chiang Mai's crafts villages, cooking traditions and temples on Doi Suthep.",
    ),
    GuideSeed(
        "ploy-chaiyaporn",
        "Ploy Chaiyaporn",
        "thailand",
        "krabi",
        ("Thai", "English"),
        ("islands", "beaches", "snorkelling"),
        3,
        "1400.00",
        "THB",
        "Fictional demo guide. Helps plan island days around Krabi and Railay.",
    ),
)

# -------------------------------------------------------- fictional demo stays

STAYS: tuple[StaySeed, ...] = (
    StaySeed(
        "mountain-view-homestay",
        "Mountain View Homestay (demo)",
        "uttarakhand",
        "mussoorie",
        "homestay",
        "Uttarakhand",
        "Fictional demo homestay used to preview the stays experience. A family-run hill home with valley views and home-cooked meals.",
        ("wifi", "breakfast", "mountain view", "parking"),
        "landour",
        "Asia/Kolkata",
    ),
    StaySeed(
        "riverside-guest-house",
        "Riverside Guest House (demo)",
        "uttarakhand",
        "rishikesh",
        "guest-house",
        "Uttarakhand",
        "Fictional demo guest house near the river, aimed at yoga travellers.",
        ("wifi", "yoga deck", "vegetarian kitchen"),
        "lakshman-jhula",
        "Asia/Kolkata",
    ),
    StaySeed(
        "lakeside-cottages",
        "Lakeside Cottages (demo)",
        "uttarakhand",
        "nainital",
        "resort",
        "Uttarakhand",
        "Fictional demo cottage resort on the hills around the lake.",
        ("wifi", "restaurant", "heating", "lake view"),
        "naini-lake",
        "Asia/Kolkata",
    ),
    StaySeed(
        "city-explorer-hotel",
        "City Explorer Hotel (demo)",
        "london",
        "london",
        "hotel",
        "Greater London",
        "Fictional demo hotel used to preview the stays experience, near central sights and transport.",
        ("wifi", "24-hour reception", "luggage storage"),
        "tower-bridge",
        "Europe/London",
    ),
    StaySeed(
        "thames-hostel",
        "Thames Backpackers (demo)",
        "london",
        "london",
        "hostel",
        "Greater London",
        "Fictional demo hostel with shared dorms and a social kitchen.",
        ("wifi", "shared kitchen", "lockers"),
        "tate-modern",
        "Europe/London",
    ),
    StaySeed(
        "tropical-escape",
        "Tropical Escape Resort (demo)",
        "thailand",
        "krabi",
        "resort",
        "Krabi",
        "Fictional demo beach resort used to preview the stays experience.",
        ("wifi", "pool", "beach access", "restaurant"),
        "railay",
        "Asia/Bangkok",
    ),
    StaySeed(
        "old-city-guest-house",
        "Old City Guest House (demo)",
        "thailand",
        "chiang-mai",
        "guest-house",
        "Chiang Mai",
        "Fictional demo guest house inside Chiang Mai's old city walls.",
        ("wifi", "bicycle rental", "garden"),
        "wat-chedi-luang",
        "Asia/Bangkok",
    ),
    StaySeed(
        "riverside-bangkok-hotel",
        "Chao Phraya Riverside Hotel (demo)",
        "thailand",
        "bangkok",
        "hotel",
        "Bangkok",
        "Fictional demo hotel near the river and temple district.",
        ("wifi", "pool", "river view", "air conditioning"),
        "wat-arun",
        "Asia/Bangkok",
    ),
)

# -------------------------------------------------- fictional demo experiences

EXPERIENCES: tuple[ExperienceSeed, ...] = (
    ExperienceSeed(
        "landour-heritage-walk",
        "aarav-negi",
        "uttarakhand",
        "heritage_tour",
        "Landour heritage walk (demo)",
        "A gentle walk through Landour's old lanes and viewpoints.",
        "Fictional demo experience. A relaxed heritage walk through Landour's lanes, churches and viewpoints above Mussoorie.",
        180,
        "1500.00",
        "INR",
        "Mussoorie",
        "landour",
        ("heritage walks",),
    ),
    ExperienceSeed(
        "rishikesh-aarti-evening",
        "meera-rawat",
        "uttarakhand",
        "religious_tour",
        "Rishikesh ghats and aarti (demo)",
        "An evening by the Ganges ending at the aarti.",
        "Fictional demo experience. Walk the riverside ghats and attend the evening Ganga aarti with explanations of the ritual.",
        150,
        "1200.00",
        "INR",
        "Rishikesh",
        "parmarth-niketan",
        ("aarti visits",),
    ),
    ExperienceSeed(
        "nainital-birding-walk",
        "kabir-bisht",
        "uttarakhand",
        "private_tour",
        "Nainital forest birding walk (demo)",
        "An early-morning forest walk to spot Himalayan birds.",
        "Fictional demo experience. A slow morning walk in the forests around Nainital looking for Himalayan birdlife.",
        210,
        "1800.00",
        "INR",
        "Nainital",
        "naini-lake",
        ("birding",),
    ),
    ExperienceSeed(
        "tower-to-westminster",
        "eleanor-hughes",
        "london",
        "heritage_tour",
        "Tower to Westminster history walk (demo)",
        "Nine centuries of London history on foot.",
        "Fictional demo experience. A walking route from the Tower of London to Westminster with stories of the city's history.",
        180,
        "65.00",
        "GBP",
        "London",
        "tower-of-london",
        ("historical places",),
    ),
    ExperienceSeed(
        "borough-market-tasting",
        "rohan-mehta",
        "london",
        "food_tour",
        "Borough Market tasting walk (demo)",
        "A guided graze through one of London's oldest markets.",
        "Fictional demo experience. Taste your way around Borough Market and learn the stories behind the stalls.",
        120,
        "50.00",
        "GBP",
        "London",
        "borough-market",
        ("food markets",),
    ),
    ExperienceSeed(
        "bangkok-temples-morning",
        "nattaya-srisuk",
        "thailand",
        "religious_tour",
        "Bangkok temples by morning (demo)",
        "Wat Pho and Wat Arun before the midday heat.",
        "Fictional demo experience. Visit Wat Pho and cross the river to Wat Arun with guidance on temple etiquette.",
        240,
        "2200.00",
        "THB",
        "Bangkok",
        "wat-pho",
        ("temples",),
    ),
    ExperienceSeed(
        "chiang-mai-cooking",
        "somchai-wongsakul",
        "thailand",
        "food_tour",
        "Northern Thai cooking session (demo)",
        "Market visit and cooking of northern Thai dishes.",
        "Fictional demo experience. Shop a local market and cook northern Thai dishes together.",
        240,
        "1900.00",
        "THB",
        "Chiang Mai",
        "wat-chedi-luang",
        ("cooking",),
    ),
    ExperienceSeed(
        "krabi-island-day",
        "ploy-chaiyaporn",
        "thailand",
        "private_tour",
        "Krabi islands day planner (demo)",
        "Plan a long-tail boat island day around Railay.",
        "Fictional demo experience. A guided island day around Railay and nearby islands, planned around tides and weather.",
        420,
        "2800.00",
        "THB",
        "Krabi",
        "railay",
        ("islands",),
    ),
)
