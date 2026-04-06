# Google Ads Reporting

Pull daily performance data from Google Ads MCC accounts.

## Setup

1. Copy `.env.example` to `.env` and fill in your credentials
2. Install dependencies: `pip install -r requirements.txt`
3. Run OAuth setup (one-time): `python setup_auth.py`

## Scripts

| Script | Description |
|---|---|
| `fetch_report.py` | Pull yesterday's campaign, keyword, ad, and search term data (outputs JSON) |
| `verify.py` | Verify a deployed campaign has all expected components |
| `setup_auth.py` | One-time OAuth2 setup to get a refresh token |

## Usage

```bash
# Fetch yesterday's data for all accounts under MCC
python fetch_report.py

# Dry run
python fetch_report.py --dry-run

# Verify a campaign
python verify.py <account_id> <campaign_id>
python verify.py <account_id> <campaign_id> --json
```

## Env vars

| Variable | Description |
|---|---|
| `GOOGLE_ADS_DEVELOPER_TOKEN` | Google Ads API developer token |
| `GOOGLE_ADS_CLIENT_ID` | OAuth2 client ID |
| `GOOGLE_ADS_CLIENT_SECRET` | OAuth2 client secret |
| `GOOGLE_ADS_REFRESH_TOKEN` | OAuth2 refresh token (from `setup_auth.py`) |
| `GOOGLE_ADS_LOGIN_CUSTOMER_ID` | MCC account ID (digits only) |
