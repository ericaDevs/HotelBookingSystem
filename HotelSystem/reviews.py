import logging

import requests
from django.conf import settings
from django.core.cache import cache

logger = logging.getLogger(__name__)

CACHE_KEY = "google_places_reviews_v1"
CACHE_TIMEOUT = 60 * 60 * 24  # 24 hours


def _initials(name):
    parts = [part[0].upper() for part in (name or "").split() if part]
    return "".join(parts[:2]) or "G"


def get_google_reviews(limit=6):
    """Fetch and cache up to `limit` reviews from Google Places API (New).

    Returns a dict with keys: rating, total_reviews, reviews, maps_url.
    Falls back to empty data if credentials are missing or the API fails.
    """
    api_key = getattr(settings, "GOOGLE_PLACES_API_KEY", "") or ""
    place_id = getattr(settings, "GOOGLE_PLACE_ID", "") or ""
    default_maps_url = getattr(settings, "GOOGLE_REVIEWS_URL", "") or ""

    empty_result = {
        "rating": None,
        "total_reviews": 0,
        "reviews": [],
        "maps_url": default_maps_url,
    }

    if not api_key or not place_id:
        return empty_result

    cached = cache.get(CACHE_KEY)
    if cached is not None:
        return cached

    url = f"https://places.googleapis.com/v1/places/{place_id}"
    headers = {
        "X-Goog-Api-Key": api_key,
        "X-Goog-FieldMask": "rating,userRatingCount,googleMapsUri,reviews",
    }

    try:
        response = requests.get(url, headers=headers, timeout=8)
        response.raise_for_status()
        payload = response.json()
    except (requests.RequestException, ValueError):
        logger.exception("Failed to fetch Google Places reviews.")
        return empty_result

    raw_reviews = payload.get("reviews") or []
    reviews = []
    for item in raw_reviews[:limit]:
        author = item.get("authorAttribution") or {}
        author_name = author.get("displayName") or "Google Guest"
        text_obj = item.get("text") or {}
        rating = int(item.get("rating") or 0)
        reviews.append(
            {
                "author_name": author_name,
                "author_initials": _initials(author_name),
                "author_photo": author.get("photoUri") or "",
                "author_url": author.get("uri") or "",
                "rating": rating,
                "stars": range(rating),
                "empty_stars": range(max(0, 5 - rating)),
                "text": text_obj.get("text") or "",
                "relative_time": item.get("relativePublishTimeDescription") or "",
            }
        )

    result = {
        "rating": payload.get("rating"),
        "total_reviews": payload.get("userRatingCount") or 0,
        "reviews": reviews,
        "maps_url": payload.get("googleMapsUri") or default_maps_url,
    }
    cache.set(CACHE_KEY, result, CACHE_TIMEOUT)
    return result
