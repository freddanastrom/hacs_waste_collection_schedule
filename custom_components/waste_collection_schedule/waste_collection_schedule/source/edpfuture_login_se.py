import re
from datetime import date, datetime, timedelta

import requests
from waste_collection_schedule import Collection, Icons  # type: ignore[attr-defined]
from waste_collection_schedule.exceptions import (
    SourceArgumentException,
    SourceArgumentExceptionMultiple,
    SourceArgumentNotFoundWithSuggestions,
)

TITLE = "EDP Future e-services (login)"
DESCRIPTION = "Source for Swedish municipalities using EDP Future e-services that require login with customer number and personal identity number."
URL = "https://www.edpevent.se"
COUNTRY = "se"
SOURCE_CODEOWNERS = ["@freddanastrom"]

TEST_CASES = {
    "Nyköping": {
        "customer_id": "!secret edpfuture_login_se_customer_id",
        "personal_id": "!secret edpfuture_login_se_personal_id",
        "service_provider": "nykoping",
    },
}

SERVICE_PROVIDERS = {
    "nykoping": {
        "title": "Nyköpings kommun",
        "url": "https://www.nykoping.se",
        "portal_url": "https://edpfutureweb.nykoping.se/FutureWebBasic",
    },
}

EXTRA_INFO = [
    {
        "title": data["title"],
        "url": data["url"],
        "default_params": {"service_provider": provider},
    }
    for provider, data in SERVICE_PROVIDERS.items()
]

PARAM_TRANSLATIONS = {
    "en": {
        "customer_id": "Customer number",
        "personal_id": "Personal identity number",
        "service_provider": "Service provider",
        "url": "Portal URL",
        "building_id": "Building ID",
    },
}

PARAM_DESCRIPTIONS = {
    "en": {
        "customer_id": "Customer number (kundnummer), found on your invoice",
        "personal_id": "Personal identity number (personnummer), 12 digits YYYYMMDDXXXX",
        "service_provider": "Preconfigured municipality, e.g. nykoping",
        "url": "Base URL of the EDP Future portal, used instead of service_provider",
        "building_id": "Only needed if the account has more than one building (anläggning)",
    },
}

HOW_TO_GET_ARGUMENTS_DESCRIPTION = {
    "en": "Use the same customer number (kundnummer) and personal identity number (personnummer) as when logging in to the municipality's EDP Future e-services.",
}

ICON_MAP = {
    "Fyrfack 1": Icons.RECYCLING,
    "Fyrfack 2": Icons.RECYCLING,
    "Restavfall": Icons.GENERAL_WASTE,
    "Matavfall": Icons.BIO_KITCHEN,
    "Trädgårdsavfall": Icons.GARDEN,
    "Slam": Icons.GENERAL_WASTE,
}

# The portal is only asked again when a known collection date has passed, or
# at the latest after this many days to pick up rescheduled dates.
MAX_CACHE_AGE = timedelta(days=7)

WASTE_TYPE_REPLACEMENTS = {
    "Fyrfack 1": "Kärl 1",
    "Fyrfack 2": "Kärl 2",
}


class Source:
    def __init__(
        self,
        customer_id: int,
        personal_id: str,
        service_provider: str | None = None,
        url: str | None = None,
        building_id: int | None = None,
    ):
        self._customer_id = str(customer_id).strip()
        self._personal_id = re.sub(r"\D", "", str(personal_id))
        self._building_id = str(building_id) if building_id else None
        self._api_url: str | None = None
        self._entries: list[Collection] = []
        self._exact_dates: set[date] = set()
        self._fetched_at: datetime | None = None

        if url is None:
            if service_provider is None:
                raise SourceArgumentExceptionMultiple(
                    ["service_provider", "url"],
                    "You must provide either a service provider or a url",
                )
            provider = SERVICE_PROVIDERS.get(service_provider.lower())
            if provider is None:
                raise SourceArgumentNotFoundWithSuggestions(
                    "service_provider", service_provider, SERVICE_PROVIDERS.keys()
                )
            url = provider["portal_url"]
        self._url = url.rstrip("/")

        if len(self._personal_id) != 12:
            raise SourceArgumentException(
                "personal_id", "Personal identity number must be 12 digits"
            )

    def _login(self, session: requests.Session) -> tuple[str, list[str]]:
        r = session.post(
            f"{self._url}/EDPLogin/Authenticate",
            data={
                "CustomerId": self._customer_id,
                "Identitynumber": self._personal_id,
            },
            timeout=30,
        )
        r.raise_for_status()
        token = re.search(r'var token = "([^"]+)"', r.text)
        if token is None:
            raise SourceArgumentException(
                "customer_id",
                "Login failed, check customer number and personal identity number",
            )
        buildings = re.search(r'\\"ApprovedBuildings\\":\[([^\]]*)\]', r.text)
        building_ids = re.findall(r"(\d+)", buildings.group(1)) if buildings else []
        return token.group(1), building_ids

    def _get_api_url(self, session: requests.Session) -> str:
        if self._api_url is None:
            r = session.get(
                f"{self._url}/Scripts/libs/assets/config.prod.json", timeout=30
            )
            r.raise_for_status()
            self._api_url = r.json()["api"]["baseUrl"].rstrip("/")
        return self._api_url

    @staticmethod
    def _parse_date(value: str | None) -> tuple[date | None, bool]:
        # Regular services give a date, sludge only a month ("May 2027")
        if not value:
            return None, False
        for fmt, exact in (("%Y-%m-%d", True), ("%b %Y", False)):
            try:
                return datetime.strptime(value, fmt).date(), exact
            except ValueError:
                pass
        return None, False

    def _cache_valid(self) -> bool:
        if self._fetched_at is None:
            return False
        if datetime.now() - self._fetched_at >= MAX_CACHE_AGE:
            return False
        today = date.today()
        return all(d >= today for d in self._exact_dates)

    def fetch(self) -> list[Collection]:
        if self._cache_valid():
            return self._entries

        with requests.Session() as session:
            token, building_ids = self._login(session)
            if self._building_id:
                building_ids = [self._building_id]
            if not building_ids:
                raise SourceArgumentException(
                    "building_id", "No building found for this customer"
                )
            api_url = self._get_api_url(session)

            entries = []
            exact_dates = set()
            for building_id in building_ids:
                r = session.get(
                    f"{api_url}/rh/{building_id}",
                    headers={"api-key": token},
                    timeout=30,
                )
                r.raise_for_status()
                if r.status_code == 204:
                    continue
                for item in r.json():
                    pickup, exact = self._parse_date(item.get("nextDisposalDate"))
                    if pickup is None:
                        continue
                    if exact:
                        exact_dates.add(pickup)
                    waste_type = item.get("wasteType") or ""
                    entries.append(
                        Collection(
                            date=pickup,
                            t=WASTE_TYPE_REPLACEMENTS.get(waste_type, waste_type),
                            icon=ICON_MAP.get(waste_type),
                        )
                    )

        self._entries = entries
        self._exact_dates = exact_dates
        self._fetched_at = datetime.now()
        return entries
