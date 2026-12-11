# Client onboarding: Roller → Mailchimp sync

This guide is for setting up one venue. The deployment is intentionally
single-client: each venue gets its own private repository and Railway service.

## Before you start

Collect:

- An administrator for the venue's Roller account.
- An administrator for the venue's Mailchimp account and audience.
- The venue's Google review URL (for the post-visit email).
- The Railway project/repository created from this template.

The venue must also have **ROLLER API access enabled**. This is a paid ROLLER
add-on and is separate from a normal Venue Manager login. If API access has not
been purchased or enabled, contact the venue's ROLLER customer success manager
or ROLLER support before continuing. The integration cannot retrieve bookings
or create birthday discount codes without it.

Do not send API keys or client secrets in email, chat, README files, or Git. Put
them directly into Railway Variables.

## 1. Prepare Roller

### Create API credentials

Ask the venue's Roller administrator to create an API/OAuth client in the
Roller developer or integrations area. Record the generated **client ID** and
**client secret** as `ROLLER_CLIENT_ID` and `ROLLER_CLIENT_SECRET`.

The client needs permission to:

- read bookings; and
- create discount codes for the birthday offer.

The exact Roller admin labels can vary by account. If the account does not show
API-client or integration settings, contact Roller support or the venue's Roller
account representative rather than reusing another venue's credentials.

### Create or select the birthday discount

In Roller, create a discount configured for the birthday offer, or select an
existing discount that accepts generated codes. Copy its numeric discount ID
from the Roller admin URL/details/API response and record it as
`ROLLER_DISCOUNT_ID`.

The sync creates codes in this discount through
`POST /discounts/{ROLLER_DISCOUNT_ID}/codes`. Do not use a discount name or a
public promo code in this variable.

## 2. Prepare Mailchimp

Choose the audience that should receive booking and birthday messages. In
Audience → Manage Audience → Settings → Audience fields and *|MERGE|* tags,
create these fields if they do not already exist:

| Label | Type | Merge tag | Format/use |
|---|---|---|---|
| Booking Date | Date | `BOOKDATE` | Visit date written as `YYYY-MM-DD` |
| Birthday | Text | `BDAY_TXT` | Customer birthday as `DD/MM`, with no year |
| Birthday Code | Text | `BDAYCODE` | Generated Roller code |
| Birthday Code Expiry | Text | `BDAYEXP` | Display date, for example `24 December 2026` |

Mailchimp's standard `FNAME` and `LNAME` fields are also used. Keep the merge
tags exactly as shown; they are part of the code contract.

Find the audience ID in the Mailchimp audience settings/API URL and record it as
`MAILCHIMP_LIST_ID`. The data-center value is the suffix in the API key after the
hyphen, such as `us22`; record it as `MAILCHIMP_DC`.

## 3. Configure the Railway service

In Railway → the client's service → Variables, add:

| Variable | Value |
|---|---|
| `ROLLER_CLIENT_ID` | Roller client ID |
| `ROLLER_CLIENT_SECRET` | Roller client secret |
| `ROLLER_DISCOUNT_ID` | Roller discount ID |
| `MAILCHIMP_API_KEY` | Mailchimp API key |
| `MAILCHIMP_DC` | Mailchimp data-center suffix |
| `MAILCHIMP_LIST_ID` | Mailchimp audience ID |
| `VENUE_TIMEZONE` | *Optional.* The venue's IANA timezone, e.g. `Australia/Sydney` or `America/Chicago`. Defaults to `UTC`. Set it so "today's bookings" and birthday windows use the venue's local date. |

The repository's [`railway.json`](railway.json) supplies the build, start
command, and daily cron (`0 9 * * *`, 09:00 UTC). No code edits or webhook secret
are required. If the venue needs a different local run time, convert it to UTC
and change the template only for that client's service.

Deploy, run once manually if available, and check the deployment logs. A normal
run ends with `=== Daily sync complete ===`. Missing variables or API errors fail the run (non-zero exit, shown as a failed
deployment in Railway); a failed booking job does not prevent the birthday job from
being attempted.

## 4. Create the post-visit journey

Create a Mailchimp Customer Journey named `Post-Visit Review Request`:

1. Use a date-based starting point using the `Booking Date` / `BOOKDATE` field.
2. Set the timing to one day after the field date.
3. Add a **Send Email** step.
4. Write and brand the email, including the venue's Google review URL.
5. Test with a disposable audience contact and activate the journey.

Suggested copy:

**Subject:** How was your visit? We'd love to hear from you ⭐

Hi *|FNAME|*,

We hope you had an amazing time with us yesterday. Your feedback means a lot —
it helps us make every visit even better.

[Leave us a Google Review]

Thanks for choosing us. Hope to see you again!

The sync applies `roller-booking` as an operational tag, but the date field is
the journey's trigger. A contact must have a valid `BOOKDATE` value for the
journey to schedule the email.

## 5. Create the birthday journey

Create a Customer Journey named `Birthday Offer`:

1. Use **Tag added** as the starting point, with the exact tag
   `birthday-offer`.
2. Add a **Send Email** step immediately after the starting point.
3. Include the generated code and expiry fields in the email:
   `*|BDAYCODE|*` and `*|BDAYEXP|*`.
4. Test with a contact whose `BDAY_TXT` is within the next 14 days, then
   activate the journey.

The daily job only processes subscribed contacts whose `BDAY_TXT` is formatted
as `DD/MM`. It skips a contact whose existing code has not yet expired (and who already has the
tag), so each birthday gets one code per year. Otherwise it clears the tag, creates a new Roller code, writes `BDAYCODE`/`BDAYEXP`, and then
re-adds `birthday-offer`. In the Birthday Offer journey, enable **re-entry** so the email
sends again each year.

## 6. Test and hand over

Use a test contact and confirm:

- A booking with an email appears/updates in the selected audience.
- `BOOKDATE` contains the visit date and `roller-booking` is applied.
- A birthday test contact has `BDAY_TXT` as `DD/MM`.
- A Roller birthday code is created under the selected discount.
- `BDAYCODE` and `BDAYEXP` are written before `birthday-offer` is applied.
- Both journeys are active and the test emails render correctly.
- Railway logs show both jobs completing without errors.

After testing, remove any temporary test contact or tag if appropriate. Keep
the venue's credentials only in Railway and rotate/revoke them if they were ever
shared outside the approved admin channels.
