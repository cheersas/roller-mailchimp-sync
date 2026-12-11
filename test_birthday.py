"""Run: python test_birthday.py  (no network; env vars are dummies)."""
import os
from datetime import date
from unittest import mock

for k in ("ROLLER_CLIENT_ID", "ROLLER_CLIENT_SECRET", "ROLLER_DISCOUNT_ID",
          "MAILCHIMP_API_KEY", "MAILCHIMP_DC", "MAILCHIMP_LIST_ID"):
    os.environ.setdefault(k, "x")

import birthday as b


def member(code="", exp="", tagged=False, bday="05/12"):
    return {"email_address": "a@b.c", "merge_fields": {"BDAY_TXT": bday, "BDAYCODE": code, "BDAYEXP": exp},
            "tags": [{"name": b.BDAY_TAG}] if tagged else []}


# Year-boundary: code made 18 Nov expires 1 Jan 2027 and must stay valid on 5 Dec 2026
m = member("BDAY-X", b.format_expiry(date(2027, 1, 1)))
assert b.has_valid_code(m, date(2026, 12, 5))
# ...and be expired by the next year's window
assert not b.has_valid_code(m, date(2027, 11, 20))
assert not b.has_valid_code(member(), date(2026, 12, 5))
assert not b.has_valid_code(member("BDAY-X", "garbage"), date(2026, 12, 5))
assert b.format_expiry(date(2026, 1, 5)) == "5 January 2026"


def run_sync(m, tag_results):
    """Run sync() for one member; tag_results = outcomes of successive set_tag calls."""
    with mock.patch.object(b, "get_birthday_members", return_value=[m]), \
         mock.patch.object(b, "set_tag", side_effect=tag_results) as tag, \
         mock.patch.object(b, "create_roller_code", return_value=True) as roller, \
         mock.patch.object(b, "set_birthday_code", return_value=True) as patch:
        failed = b.sync()
    return failed, tag.call_count, roller.call_count, patch.call_count


# new member: untag, create code, write, tag
assert run_sync(member(), [True, True]) == (0, 2, 1, 1)
# tag add fails after code written -> failure reported
assert run_sync(member(), [True, False]) == (1, 2, 1, 1)
# retry: valid code but no tag -> only the tag step, no new Roller code
valid = member("BDAY-X", b.format_expiry(date.today().replace(year=date.today().year + 1)))
assert run_sync(valid, [True]) == (0, 1, 0, 0)
# untag fails -> nothing else touched
assert run_sync(member(), [False]) == (1, 1, 0, 0)
print("ok")
