#!/usr/bin/env python3
"""
Google Ads Daily Reporting Tool

Pulls yesterday's campaign, keyword, ad, and search term performance data
from all child accounts under a Google Ads Manager Account (MCC).

Usage:
    python fetch_report.py           # live run (prints JSON)
    python fetch_report.py --dry-run # same output, labeled as dry run

Requires in .env:
    GOOGLE_ADS_DEVELOPER_TOKEN
    GOOGLE_ADS_CLIENT_ID
    GOOGLE_ADS_CLIENT_SECRET
    GOOGLE_ADS_REFRESH_TOKEN
    GOOGLE_ADS_LOGIN_CUSTOMER_ID  (MCC account ID, digits only)
"""

import os
import sys
import json
import logging
from dotenv import load_dotenv

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
log = logging.getLogger(__name__)

MICROS = 1_000_000


# ---------------------------------------------------------------------------
# Config & auth
# ---------------------------------------------------------------------------

def load_config():
    required = [
        "GOOGLE_ADS_DEVELOPER_TOKEN",
        "GOOGLE_ADS_CLIENT_ID",
        "GOOGLE_ADS_CLIENT_SECRET",
        "GOOGLE_ADS_REFRESH_TOKEN",
        "GOOGLE_ADS_LOGIN_CUSTOMER_ID",
    ]
    config = {}
    missing = []
    for key in required:
        val = os.getenv(key)
        if not val:
            missing.append(key)
        config[key] = val
    if missing:
        log.error("Missing required env vars: %s", ", ".join(missing))
        raise SystemExit(1)
    return config


def get_ads_client(config):
    from google.ads.googleads.client import GoogleAdsClient
    return GoogleAdsClient.load_from_dict({
        "developer_token": config["GOOGLE_ADS_DEVELOPER_TOKEN"],
        "client_id": config["GOOGLE_ADS_CLIENT_ID"],
        "client_secret": config["GOOGLE_ADS_CLIENT_SECRET"],
        "refresh_token": config["GOOGLE_ADS_REFRESH_TOKEN"],
        "login_customer_id": config["GOOGLE_ADS_LOGIN_CUSTOMER_ID"],
        "use_proto_plus": True,
    })


def get_child_accounts(client, mcc_id):
    """Return list of (account_id, account_name) for direct non-manager children."""
    service = client.get_service("GoogleAdsService")
    query = """
        SELECT
          customer_client.client_customer,
          customer_client.descriptive_name,
          customer_client.level,
          customer_client.manager,
          customer_client.status
        FROM customer_client
        WHERE customer_client.level = 1
          AND customer_client.status = 'ENABLED'
    """
    request = client.get_type("SearchGoogleAdsRequest")
    request.customer_id = mcc_id
    request.query = query
    response = service.search(request=request)
    accounts = []
    for row in response:
        if not row.customer_client.manager:
            account_id = row.customer_client.client_customer.split("/")[-1]
            account_name = row.customer_client.descriptive_name or f"Account {account_id}"
            accounts.append((account_id, account_name))
    return accounts


# ---------------------------------------------------------------------------
# GAQL queries
# ---------------------------------------------------------------------------

CAMPAIGN_QUERY = """
SELECT
  segments.date,
  customer.id,
  customer.descriptive_name,
  campaign.id,
  campaign.name,
  campaign.status,
  metrics.impressions,
  metrics.clicks,
  metrics.ctr,
  metrics.average_cpc,
  metrics.cost_micros,
  metrics.conversions,
  metrics.cost_per_conversion
FROM campaign
WHERE segments.date DURING YESTERDAY
"""

KEYWORD_QUERY = """
SELECT
  segments.date,
  customer.id,
  customer.descriptive_name,
  campaign.name,
  ad_group.name,
  ad_group_criterion.keyword.text,
  ad_group_criterion.keyword.match_type,
  metrics.impressions,
  metrics.clicks,
  metrics.ctr,
  metrics.average_cpc,
  metrics.cost_micros,
  metrics.conversions
FROM keyword_view
WHERE segments.date DURING YESTERDAY
  AND ad_group_criterion.type = 'KEYWORD'
"""

AD_QUERY = """
SELECT
  segments.date,
  customer.id,
  customer.descriptive_name,
  campaign.name,
  ad_group.name,
  ad_group_ad.ad.id,
  ad_group_ad.ad.type,
  ad_group_ad.ad.final_urls,
  metrics.impressions,
  metrics.clicks,
  metrics.ctr,
  metrics.cost_micros,
  metrics.conversions
FROM ad_group_ad
WHERE segments.date DURING YESTERDAY
"""

SEARCH_TERM_QUERY = """
SELECT
  segments.date,
  customer.id,
  customer.descriptive_name,
  campaign.name,
  ad_group.name,
  search_term_view.search_term,
  segments.keyword.info.match_type,
  metrics.impressions,
  metrics.clicks,
  metrics.ctr,
  metrics.average_cpc,
  metrics.cost_micros,
  metrics.conversions
FROM search_term_view
WHERE segments.date DURING YESTERDAY
  AND search_term_view.status != 'EXCLUDED'
"""


def run_query(client, customer_id, query):
    service = client.get_service("GoogleAdsService")
    request = client.get_type("SearchGoogleAdsRequest")
    request.customer_id = customer_id
    request.query = query
    return service.search(request)


def fetch_campaigns(client, customer_id):
    rows = []
    try:
        for row in run_query(client, customer_id, CAMPAIGN_QUERY):
            rows.append({
                "date": row.segments.date,
                "account_id": str(row.customer.id),
                "account_name": row.customer.descriptive_name,
                "campaign_id": str(row.campaign.id),
                "campaign_name": row.campaign.name,
                "status": row.campaign.status.name,
                "impressions": row.metrics.impressions,
                "clicks": row.metrics.clicks,
                "ctr": round(row.metrics.ctr, 6),
                "avg_cpc": round(row.metrics.average_cpc / MICROS, 4),
                "cost": round(row.metrics.cost_micros / MICROS, 4),
                "conversions": round(row.metrics.conversions, 2),
                "cost_per_conversion": round(row.metrics.cost_per_conversion / MICROS, 4),
            })
    except Exception as e:
        log.warning("Campaign query failed for account %s: %s", customer_id, e)
    return rows


def fetch_keywords(client, customer_id):
    rows = []
    try:
        for row in run_query(client, customer_id, KEYWORD_QUERY):
            rows.append({
                "date": row.segments.date,
                "account_id": str(row.customer.id),
                "account_name": row.customer.descriptive_name,
                "campaign_name": row.campaign.name,
                "ad_group_name": row.ad_group.name,
                "keyword_text": row.ad_group_criterion.keyword.text,
                "match_type": row.ad_group_criterion.keyword.match_type.name,
                "impressions": row.metrics.impressions,
                "clicks": row.metrics.clicks,
                "ctr": round(row.metrics.ctr, 6),
                "avg_cpc": round(row.metrics.average_cpc / MICROS, 4),
                "cost": round(row.metrics.cost_micros / MICROS, 4),
                "conversions": round(row.metrics.conversions, 2),
            })
    except Exception as e:
        log.warning("Keyword query failed for account %s: %s", customer_id, e)
    return rows


def fetch_ads(client, customer_id):
    rows = []
    try:
        for row in run_query(client, customer_id, AD_QUERY):
            final_urls = list(row.ad_group_ad.ad.final_urls)
            rows.append({
                "date": row.segments.date,
                "account_id": str(row.customer.id),
                "account_name": row.customer.descriptive_name,
                "campaign_name": row.campaign.name,
                "ad_group_name": row.ad_group.name,
                "ad_id": str(row.ad_group_ad.ad.id),
                "ad_type": row.ad_group_ad.ad.type_.name,
                "final_url": final_urls[0] if final_urls else "",
                "impressions": row.metrics.impressions,
                "clicks": row.metrics.clicks,
                "ctr": round(row.metrics.ctr, 6),
                "cost": round(row.metrics.cost_micros / MICROS, 4),
                "conversions": round(row.metrics.conversions, 2),
            })
    except Exception as e:
        log.warning("Ad query failed for account %s: %s", customer_id, e)
    return rows


def fetch_search_terms(client, customer_id):
    rows = []
    try:
        for row in run_query(client, customer_id, SEARCH_TERM_QUERY):
            rows.append({
                "date": row.segments.date,
                "account_id": str(row.customer.id),
                "account_name": row.customer.descriptive_name,
                "campaign_name": row.campaign.name,
                "ad_group_name": row.ad_group.name,
                "search_term": row.search_term_view.search_term,
                "match_type": row.segments.keyword.info.match_type.name,
                "impressions": row.metrics.impressions,
                "clicks": row.metrics.clicks,
                "ctr": round(row.metrics.ctr, 6),
                "avg_cpc": round(row.metrics.average_cpc / MICROS, 4),
                "cost": round(row.metrics.cost_micros / MICROS, 4),
                "conversions": round(row.metrics.conversions, 2),
            })
    except Exception as e:
        log.warning("Search terms query failed for account %s: %s", customer_id, e)
    return rows


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    dry_run = "--dry-run" in sys.argv
    if dry_run:
        log.info("DRY RUN mode.")

    config = load_config()
    log.info("Connecting to Google Ads API...")
    ads_client = get_ads_client(config)

    mcc_id = config["GOOGLE_ADS_LOGIN_CUSTOMER_ID"]
    log.info("Fetching child accounts from MCC %s...", mcc_id)
    accounts = get_child_accounts(ads_client, mcc_id)
    log.info("Found %d client accounts.", len(accounts))

    all_data = {}

    for account_id, account_name in accounts:
        log.info("Processing '%s' (%s)...", account_name, account_id)

        campaigns = fetch_campaigns(ads_client, account_id)
        keywords = fetch_keywords(ads_client, account_id)
        ads = fetch_ads(ads_client, account_id)
        search_terms = fetch_search_terms(ads_client, account_id)

        if not campaigns and not keywords and not ads:
            log.info("  No data yesterday (zero spend or inactive).")
            continue

        log.info("  %d campaigns, %d keywords, %d ads, %d search terms",
                 len(campaigns), len(keywords), len(ads), len(search_terms))

        all_data[account_name] = {
            "account_id": account_id,
            "campaigns": campaigns,
            "keywords": keywords,
            "ads": ads,
            "search_terms": search_terms,
        }

    print(json.dumps(all_data, indent=2))
    log.info("Done.")


if __name__ == "__main__":
    main()
