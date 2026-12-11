import os
import hashlib
import logging

import requests

from roller import get_token as get_roller_token, venue_today

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Config — set these as Railway environment variables
# ---------------------------------------------------------------------------
MAILCHIMP_API_KEY  = os.environ["MAILCHIMP_API_KEY"]
MAILCHIMP_DC       = os.environ["MAILCHIMP_DC"]
MAILCHIMP_LIST_ID  = os.environ["MAILCHIMP_LIST_ID"]

MAILCHIMP_BASE = f"https://{MAILCHIMP_DC}.api.mailchimp.com/3.0"
MAILCHIMP_AUTH = ("anystring", MAILCHIMP_API_KEY)

# ---------------------------------------------------------------------------
# Roller — fetch bookings whose SESSION DATE is today
# ---------------------------------------------------------------------------
def fetch_todays_bookings():
    token = get_roller_token()
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json",
    }

    today = venue_today().isoformat()  # YYYY-MM-DD, venue timezone

    # The Reporting API's /bookings operation requires `date` as its search
    # criterion. It returns booking items and can include all booking channels.
    params = {
        "date": today,
    }

    resp = requests.get(
        "https://api.roller.app/bookings",
        headers=headers,
        params=params,
        timeout=15,
    )

    resp.raise_for_status()
    data = resp.json()
    bookings = data if isinstance(data, list) else data.get("data", data.get("bookings", []))

    # Reporting responses may group booking items under `item`/`items`.
    # Flatten them while retaining the parent booking fields.
    flattened = []
    for booking in bookings:
        items = booking.get("item") or booking.get("items")
        if items:
            for item in items:
                flattened.append({**booking, **item})
        else:
            flattened.append(booking)

    logger.info("Found %d booking items for %s", len(flattened), today)
    return flattened


def fetch_roller_customer(customer_id):
    """Fetch the email/name for a reporting booking's customer ID."""
    token = get_roller_token()
    resp = requests.get(
        f"https://api.roller.app/customers/{customer_id}",
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
        },
        timeout=15,
    )
    resp.raise_for_status()
    data = resp.json()
    if isinstance(data, dict):
        return data.get("data", data.get("customer", data))
    return {}


# ---------------------------------------------------------------------------
# Mailchimp — add/update contact and apply roller-booking tag
# ---------------------------------------------------------------------------
def upsert_mailchimp_contact(email, first_name, last_name, booking_date):
    subscriber_hash = hashlib.md5(email.lower().encode()).hexdigest()
    url = f"{MAILCHIMP_BASE}/lists/{MAILCHIMP_LIST_ID}/members/{subscriber_hash}"

    # Upsert the contact
    payload = {
        "email_address": email,
        "status_if_new": "subscribed",
        "merge_fields": {
            "FNAME": first_name,
            "LNAME": last_name,
            "BOOKDATE": booking_date,
        },
    }
    resp = requests.put(url, json=payload, auth=MAILCHIMP_AUTH, timeout=10)
    if resp.status_code not in (200, 204):
        logger.error("Mailchimp upsert failed for %s: %s — %s", email, resp.status_code, resp.text[:200])
        return False

    # Operational tag only; the Customer Journey is triggered by the BOOKDATE field
    tag_url = f"{MAILCHIMP_BASE}/lists/{MAILCHIMP_LIST_ID}/members/{subscriber_hash}/tags"
    tag_resp = requests.post(
        tag_url,
        json={"tags": [{"name": "roller-booking", "status": "active"}]},
        auth=MAILCHIMP_AUTH,
        timeout=10,
    )
    if tag_resp.status_code in (200, 204):
        logger.info("Mailchimp OK + tag applied: %s", email)
        return True
    else:
        logger.error("Tag apply failed for %s: %s — %s", email, tag_resp.status_code, tag_resp.text[:200])
        return False


# ---------------------------------------------------------------------------
# Main sync
# ---------------------------------------------------------------------------
def sync():
    """Returns the number of failed bookings; raises if Roller can't be read."""
    logger.info("=== Roller → Mailchimp sync starting (today's visits) ===")

    bookings = fetch_todays_bookings()
    synced = 0
    failed = 0

    for booking in bookings:
        try:
            customer   = booking.get("customer") or booking.get("guest") or {}
            if not customer:
                customer_id = (
                    booking.get("bookingCustomerId") or
                    booking.get("booking_customerId") or
                    booking.get("customerId")
                )
                if customer_id:
                    customer = fetch_roller_customer(customer_id)
            email      = (customer.get("email") or booking.get("email", "")).strip()
            first_name = customer.get("firstName") or customer.get("first_name") or booking.get("firstName", "")
            last_name  = customer.get("lastName")  or customer.get("last_name")  or booking.get("lastName", "")
            session_date = (
                booking.get("sessionDate") or
                booking.get("session_date") or
                booking.get("bookingDate") or
                booking.get("startDate") or ""
            )
            booking_date = session_date[:10] if session_date else venue_today().isoformat()

            if not email:
                logger.warning("Booking has no email, skipping: %s", booking.get("id", "unknown"))
                continue

            if upsert_mailchimp_contact(email, first_name, last_name, booking_date):
                synced += 1
            else:
                failed += 1

        except Exception as e:
            failed += 1
            logger.exception("Error processing booking %s: %s", booking.get("id", "?"), e)

    logger.info("=== Sync complete: %d/%d contacts added to Mailchimp, %d failed ===", synced, len(bookings), failed)
    return failed


if __name__ == "__main__":
    sync()
