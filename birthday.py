import os
import hashlib
import logging
import secrets
import string
from datetime import datetime, date, timedelta

import requests

from roller import get_token as get_roller_token, venue_today

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Config — Railway environment variables
# ---------------------------------------------------------------------------
ROLLER_DISCOUNT_ID   = os.environ["ROLLER_DISCOUNT_ID"]

MAILCHIMP_API_KEY  = os.environ["MAILCHIMP_API_KEY"]
MAILCHIMP_DC       = os.environ["MAILCHIMP_DC"]
MAILCHIMP_LIST_ID  = os.environ["MAILCHIMP_LIST_ID"]

MAILCHIMP_BASE = f"https://{MAILCHIMP_DC}.api.mailchimp.com/3.0"
MAILCHIMP_AUTH = ("anystring", MAILCHIMP_API_KEY)

# ---------------------------------------------------------------------------
# Generate a unique birthday code
# ---------------------------------------------------------------------------
def generate_code():
    chars = string.ascii_uppercase + string.digits
    suffix = "".join(secrets.choice(chars) for _ in range(8))
    return f"BDAY-{suffix}"


# ---------------------------------------------------------------------------
# Create discount code in Roller
# ---------------------------------------------------------------------------
def create_roller_code(code: str) -> bool:
    token = get_roller_token()
    resp = requests.post(
        f"https://api.roller.app/discounts/{ROLLER_DISCOUNT_ID}/codes",
        json={"codes": [code]},
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        },
        timeout=10,
    )
    if resp.status_code in (200, 201):
        logger.info("Roller code created: %s", code)
        return True
    else:
        logger.error("Roller code creation failed: %s — %s", resp.status_code, resp.text[:300])
        return False


# ---------------------------------------------------------------------------
# Mailchimp — get members whose birthday is within the next 14 days
# ---------------------------------------------------------------------------
BDAY_TAG = "birthday-offer"
EXPIRY_FMT = "%d %B %Y"  # strptime accepts non-padded days; written via format_expiry()


def format_expiry(d: date) -> str:
    return f"{d.day} {d:%B %Y}"  # portable replacement for %-d


def has_valid_code(member: dict, today: date) -> bool:
    """A code is valid until its expiry date (birthday + >=30 days), so it also
    covers daily re-runs across a year boundary."""
    fields = member.get("merge_fields", {})
    if not fields.get("BDAYCODE"):
        return False
    try:
        return datetime.strptime(fields.get("BDAYEXP", ""), EXPIRY_FMT).date() >= today
    except ValueError:
        logger.warning("Unparseable BDAYEXP %r for %s — treating code as expired",
                       fields.get("BDAYEXP"), member.get("email_address"))
        return False


def has_tag(member: dict) -> bool:
    return any(t.get("name") == BDAY_TAG for t in member.get("tags", []))


def get_birthday_members():
    """Returns members with a birthday in the next 0-14 days who still need work:
    no valid code (full flow), or a valid code but no trigger tag (tag only)."""
    today = venue_today()
    # (catches new signups whose birthday is already <14 days away)
    target_range = {(today + timedelta(days=i)).strftime("%d/%m") for i in range(0, 15)}

    members = []
    offset = 0
    count = 100

    while True:
        resp = requests.get(
            f"{MAILCHIMP_BASE}/lists/{MAILCHIMP_LIST_ID}/members",
            auth=MAILCHIMP_AUTH,
            params={
                "count": count,
                "offset": offset,
                "status": "subscribed",
                "fields": "members.id,members.email_address,members.merge_fields,members.tags",
            },
            timeout=15,
        )
        resp.raise_for_status()  # a partial member list must not look like a complete one

        batch = resp.json().get("members", [])
        if not batch:
            break

        for member in batch:
            bday = member.get("merge_fields", {}).get("BDAY_TXT", "")
            # Birthday stored as DD/MM plain text
            if bday[:5] not in target_range:
                continue
            if has_valid_code(member, today) and has_tag(member):
                logger.info("Skipping %s — valid code already sent", member["email_address"])
                continue
            members.append(member)

        if len(batch) < count:
            break
        offset += count

    logger.info("Found %d members needing a birthday offer", len(members))
    return members


# ---------------------------------------------------------------------------
# Mailchimp — update member with birthday code and trigger tag
# ---------------------------------------------------------------------------
def set_tag(subscriber_hash: str, email: str, status: str) -> bool:
    resp = requests.post(
        f"{MAILCHIMP_BASE}/lists/{MAILCHIMP_LIST_ID}/members/{subscriber_hash}/tags",
        json={"tags": [{"name": BDAY_TAG, "status": status}]},
        auth=MAILCHIMP_AUTH,
        timeout=10,
    )
    if resp.status_code in (200, 204):
        return True
    logger.error("Tag %s failed for %s: %s", status, email, resp.text[:200])
    return False


def set_birthday_code(subscriber_hash: str, email: str, code: str, expiry: str) -> bool:
    resp = requests.patch(
        f"{MAILCHIMP_BASE}/lists/{MAILCHIMP_LIST_ID}/members/{subscriber_hash}",
        json={"merge_fields": {"BDAYCODE": code, "BDAYEXP": expiry}},
        auth=MAILCHIMP_AUTH,
        timeout=10,
    )
    if resp.status_code not in (200, 204):
        logger.error("Mailchimp merge field update failed for %s: %s", email, resp.text[:200])
        return False
    return True


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def sync():
    """Returns the number of failed members; raises if Mailchimp can't be read."""
    logger.info("=== Birthday sync starting ===")

    today = venue_today()
    members = get_birthday_members()
    # birthday is <=14 days away, so this is at least 30 days past it
    expiry_date = format_expiry(today + timedelta(days=44))
    sent = failed = 0

    for member in members:
        email = member["email_address"]
        subscriber_hash = hashlib.md5(email.lower().encode()).hexdigest()

        try:
            if not has_valid_code(member, today):
                # Order matters for retries: clear the old tag first (a failure here
                # changes nothing), then create the code, write it, and only then
                # re-add the tag. If the tag add fails, the next run sees a valid
                # code with no tag and retries just the tag.
                if not set_tag(subscriber_hash, email, "inactive"):
                    failed += 1
                    continue
                code = generate_code()
                if not create_roller_code(code):
                    failed += 1
                    continue
                if not set_birthday_code(subscriber_hash, email, code, expiry_date):
                    failed += 1
                    continue
                logger.info("Birthday code set for %s: %s", email, code)

            if set_tag(subscriber_hash, email, "active"):
                sent += 1
            else:
                failed += 1
        except Exception:
            failed += 1
            logger.exception("Birthday offer failed for %s", email)

    logger.info("=== Birthday sync complete: %d sent, %d failed ===", sent, failed)
    return failed


if __name__ == "__main__":
    sync()
