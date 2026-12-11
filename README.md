# Roller → Mailchimp managed sync

**Open-source alternative to the Smart Segments ROLLER Connector for Mailchimp.**

An unofficial tool that connects a venue's ROLLER booking system to Mailchimp, so
follow-up and birthday emails go out on their own.

## What it does

Once a day, it:

- **Adds today's guests to Mailchimp.** Everyone who booked a visit through
  ROLLER is added to (or updated in) your Mailchimp audience with their visit
  date. Mailchimp can then email them the next day, for example to ask for a
  Google review.
- **Sends birthday offers.** It finds people in your Mailchimp audience with a
  birthday in the next two weeks, creates a unique discount code for each one in
  ROLLER, and hands it to Mailchimp to email out.

You write the emails once in Mailchimp. After that, nobody has to export
spreadsheets or copy discount codes by hand.

## Who it's for

- **Venues that use ROLLER**, such as trampoline parks, play centres, attractions
  and leisure venues, and want automatic post-visit and birthday emails in Mailchimp.
- **Agencies or freelancers** who set this up for venue clients. Each venue gets
  its own copy and its own credentials.

You'll need ROLLER API access (a paid ROLLER add-on), a Mailchimp account, and
somewhere to run it daily. It's set up for [Railway](https://railway.app), but
any host that can run a Python script on a schedule will work.

New guests are added to Mailchimp as **subscribed**. Only use this if your
booking process collects permission to send marketing emails.

## Install

Each venue runs its own copy. There's no database or dashboard, and no
venue-specific values in the code: everything is set with environment variables
(listed in [`.env.example`](.env.example)).

**Option A: Railway (recommended).** Follow [Deploy on Railway](#deploy-on-railway)
below. Railway runs it once a day for you.

**Option B: your own server or computer.** Needs Python 3.11+.

```bash
git clone https://github.com/cheersas/roller-mailchimp-sync.git
cd roller-mailchimp-sync
pip install -r requirements.txt
cp .env.example .env   # then fill in your values
```

Run it once to test:

```bash
set -a; . ./.env; set +a; python3 run.py
```

To run it daily at 09:00, add this line with `crontab -e`:

```
0 9 * * * cd /path/to/roller-mailchimp-sync && set -a && . ./.env && set +a && python3 run.py
```

Then complete the ROLLER and Mailchimp setup in [`ONBOARDING.md`](ONBOARDING.md).

## ROLLER API access required

This integration requires ROLLER API access, which is a paid ROLLER add-on. The
venue must have API access enabled and provide an API client ID and secret before
the deployment can import bookings. API access is separate from an ordinary
ROLLER Venue Manager login; see [`ONBOARDING.md`](ONBOARDING.md) for setup.

## Deploy on Railway

1. Fork or copy this repository into the client's private GitHub repository.
2. Create a Railway project from that repository.
3. Railway will use [`railway.json`](railway.json) to build with Nixpacks, run
   `python run.py`, and schedule the job at `0 9 * * *` (09:00 UTC).
4. Add the six required variables below in Railway → service → Variables (see [`.env.example`](.env.example)).
5. Complete the client-facing setup in [`ONBOARDING.md`](ONBOARDING.md).

### Required Railway variables

| Variable | Value |
|---|---|
| `ROLLER_CLIENT_ID` | `<ROLLER_CLIENT_ID>` |
| `ROLLER_CLIENT_SECRET` | `<ROLLER_CLIENT_SECRET>` |
| `ROLLER_DISCOUNT_ID` | `<ROLLER_DISCOUNT_ID>` |
| `MAILCHIMP_API_KEY` | `<MAILCHIMP_API_KEY>` |
| `MAILCHIMP_DC` | `<MAILCHIMP_DC>` |
| `MAILCHIMP_LIST_ID` | `<MAILCHIMP_LIST_ID>` |

Optional: `VENUE_TIMEZONE` (IANA name such as `Australia/Sydney`, default `UTC`) makes
"today" follow the venue's local date.

Keep credentials in Railway Variables or another secrets manager. Do not commit
real values to this repository. `MAILCHIMP_DC` is the data-center suffix in the
Mailchimp API key (for example, `us22`), and `MAILCHIMP_LIST_ID` is the audience
ID, not its display name.

The old `ROLLER_WEBHOOK_SECRET` variable is not used. Do not add it.

## What runs

`run.py` runs both jobs sequentially:

- `app.py` finds today's Roller bookings across booking channels, looks up the
  linked customer email, upserts contacts in Mailchimp,
  writes the visit date to `BOOKDATE`, and applies the `roller-booking` tag.
- `birthday.py` finds birthdays from today through 14 days ahead, creates a
  unique Roller discount code, writes `BDAYCODE` and `BDAYEXP`, and applies the
  `birthday-offer` tag.

## Verify a deployment

Run the service once from Railway, then inspect Railway → Deployments → Logs.
Successful runs end with `Daily sync complete`; a run with errors exits non-zero and
shows as failed. Test one booking and one birthday
contact before activating the corresponding Mailchimp journeys.

For the complete first-time client setup, including Roller, Mailchimp, and
journey configuration, see [`ONBOARDING.md`](ONBOARDING.md).

## License

MIT. See [`LICENSE`](LICENSE).

## Disclaimer

This is an independent, community project. It is not affiliated with, endorsed by, or supported by ROLLER, Mailchimp (Intuit) or Smart Segments. ROLLER, Mailchimp and Smart Segments are trademarks of their respective owners. For help with your ROLLER or Mailchimp account, contact their support directly.
