#!/usr/bin/env python3
"""
Google Ads Post-Deploy Verification

Runs GAQL queries to verify a campaign deployed correctly.

Usage:
    python verify.py <account_id> <campaign_id>
    python verify.py <account_id> <campaign_id> --json

Requires in .env: same as other Google Ads tools.
"""

import os
import sys
import json
import logging
from dotenv import load_dotenv

load_dotenv()

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger(__name__)


def get_ads_client():
    from google.ads.googleads.client import GoogleAdsClient
    return GoogleAdsClient.load_from_dict({
        "developer_token": os.getenv("GOOGLE_ADS_DEVELOPER_TOKEN"),
        "client_id": os.getenv("GOOGLE_ADS_CLIENT_ID"),
        "client_secret": os.getenv("GOOGLE_ADS_CLIENT_SECRET"),
        "refresh_token": os.getenv("GOOGLE_ADS_REFRESH_TOKEN"),
        "login_customer_id": os.getenv("GOOGLE_ADS_LOGIN_CUSTOMER_ID"),
        "use_proto_plus": True,
    })


def query(client, account_id, gaql):
    service = client.get_service("GoogleAdsService")
    request = client.get_type("SearchGoogleAdsRequest")
    request.customer_id = account_id
    request.query = gaql
    return service.search(request=request)


def verify_campaign(client, account_id, campaign_id):
    checks = []

    log.info("Checking campaign...")
    resp = query(client, account_id, f"""
        SELECT campaign.id, campaign.name, campaign.status,
               campaign_budget.amount_micros, campaign.advertising_channel_type
        FROM campaign WHERE campaign.id = {campaign_id}
    """)
    for row in resp:
        checks.append({
            "check": "Campaign exists",
            "pass": True,
            "detail": f"{row.campaign.name} (status: {row.campaign.status.name}, budget: ${row.campaign_budget.amount_micros / 1_000_000:.2f}/day)"
        })
        break
    else:
        checks.append({"check": "Campaign exists", "pass": False, "detail": "NOT FOUND"})
        return checks

    log.info("Checking ad groups...")
    resp = query(client, account_id, f"""
        SELECT ad_group.id, ad_group.name, ad_group.status
        FROM ad_group WHERE campaign.id = {campaign_id}
    """)
    ad_groups = []
    for row in resp:
        ad_groups.append(row.ad_group.name)
    checks.append({
        "check": "Ad groups created",
        "pass": len(ad_groups) > 0,
        "detail": f"{len(ad_groups)} ad groups: {', '.join(ad_groups)}"
    })

    log.info("Checking keywords...")
    resp = query(client, account_id, f"""
        SELECT ad_group_criterion.keyword.text, ad_group_criterion.keyword.match_type
        FROM ad_group_criterion
        WHERE campaign.id = {campaign_id}
          AND ad_group_criterion.type = 'KEYWORD'
    """)
    kw_count = sum(1 for _ in resp)
    checks.append({
        "check": "Keywords created",
        "pass": kw_count > 0,
        "detail": f"{kw_count} keywords"
    })

    log.info("Checking ads...")
    resp = query(client, account_id, f"""
        SELECT ad_group_ad.ad.id, ad_group_ad.ad.type
        FROM ad_group_ad WHERE campaign.id = {campaign_id}
    """)
    ad_count = sum(1 for _ in resp)
    checks.append({
        "check": "Ads created",
        "pass": ad_count > 0,
        "detail": f"{ad_count} ads"
    })

    log.info("Checking geo targeting...")
    resp = query(client, account_id, f"""
        SELECT campaign_criterion.location.geo_target_constant
        FROM campaign_criterion
        WHERE campaign.id = {campaign_id}
          AND campaign_criterion.type = 'LOCATION'
    """)
    geo_count = sum(1 for _ in resp)
    checks.append({
        "check": "Geo targeting set",
        "pass": geo_count > 0,
        "detail": f"{geo_count} locations"
    })

    log.info("Checking extensions...")
    resp = query(client, account_id, f"""
        SELECT campaign.id, campaign_asset.field_type, campaign_asset.asset
        FROM campaign_asset WHERE campaign.id = {campaign_id}
    """)
    ext_types = []
    for row in resp:
        ext_types.append(row.campaign_asset.field_type.name)
    checks.append({
        "check": "Extensions linked",
        "pass": len(ext_types) > 0,
        "detail": f"{len(ext_types)} extensions: {', '.join(set(ext_types))}" if ext_types else "None"
    })

    return checks


def main():
    if len(sys.argv) < 3:
        print("Usage: python verify.py <account_id> <campaign_id>")
        print("       python verify.py <account_id> <campaign_id> --json")
        raise SystemExit(1)

    account_id = sys.argv[1].replace("-", "")
    campaign_id = sys.argv[2]
    as_json = "--json" in sys.argv

    client = get_ads_client()
    checks = verify_campaign(client, account_id, campaign_id)

    if as_json:
        print(json.dumps(checks, indent=2))
    else:
        print("\n=== Post-Deploy Verification ===\n")
        all_pass = True
        for c in checks:
            status = "PASS" if c["pass"] else "FAIL"
            if not c["pass"]:
                all_pass = False
            print(f"  [{status}] {c['check']}: {c['detail']}")
        print()

        if all_pass:
            print("All checks passed. Campaign is ready for review in Google Ads UI.")
        else:
            print("Some checks failed. Review the details above.")

    if not all(c["pass"] for c in checks):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
