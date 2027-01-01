# How the app uses each provider's data

PCGS, Numista and MetalpriceAPI are optional. Each person uses their own key and accepts that provider's terms. This page explains how the app keeps to them. Back to the [main page](../README.md).

## How the app follows PCGS's terms
PCGS's End-User License Agreement, which each person accepts when they set up their own PCGS account and token, grants a limited, revocable licence to use its data, doesn't allow passing the data to anyone else, and asks for a credit wherever the data is used.
- **Credit wherever PCGS data shows:** the Coins page, the coin window after a PCGS lookup, and every printed page of a report that includes PCGS values show a live link to www.pcgs.com and PCGS's required sentence, at least 10-point type: "the Data is obtained from and is subject to a license agreement with Collectors Universe, Inc. and its divisions PCGS and PSA." The value sensors carry the same credit as their attribution.
- **PCGS logo from your own file:** the agreement also asks for PCGS's logo from its Exhibit A. The app can't ship that file. If PCGS gives you the file, put it in `config/coin_catalog/` as `pcgs_logo.png` (or `.svg`, `.jpg`, `.webp`) and reload the Coins page; every PCGS credit, on screen and in reports, then shows it.
- **Not passed to others:** the insurance report leaves PCGS values out by default and uses your own value, then melt value. Tick "Include PCGS price guide values" only for your own copy. CSV exports and backups include PCGS values for your own records. When the catalog holds PCGS data, a CSV export starts with two lines saying it's for your own use only and giving PCGS's credit (import skips them), a backup zip holds `PCGS-DATA-OWN-USE-ONLY.txt`, and the export and backup buttons show the same note.
- **Remove all PCGS data:** Import and export > Remove all PCGS data asks first, then deletes every PCGS value and CoinFacts link, every detail a PCGS lookup filled in, and the PCGS part of the value history, as the agreement asks when it ends. Items set to use the PCGS value go back to Auto. Exports and backups saved earlier keep their copy, so delete those too. PCGS numbers, grades and cert numbers stay, since they are printed on your own holders. Value history points saved before 0.6 can't be split, so they are deleted.
- **100 lookups a day:** the app keeps a daily budget for nightly refreshes and stops at PCGS's limit.

## How the app follows MetalpriceAPI's free plan terms
- **Credit wherever their prices show:** when any spot price in use comes from MetalpriceAPI, the Spot card on the Coins page, the coin window's melt value and every printed page of the inventory report show "Powered by MetalpriceAPI.com" with a link to metalpriceapi.com, in the wording their free plan gives. The melt value, spot price and value sensors carry the same credit as their attribution. Prices you type in by hand show no credit.
- **Text credit only:** the app uses MetalpriceAPI's text credit and doesn't load their badge image from their site.
- **Personal use:** the free plan is for personal use only; commercial use needs a paid plan.

## How the app follows Numista's API terms
- **Your own key:** each person makes their own Numista API key and accepts Numista's terms. The key stays in Home Assistant's settings and only Home Assistant talks to Numista; the Coins page never calls Numista directly.
- **Nothing stored but the N#:** coin details, pictures and price estimates are shown live and never saved, cached or exported. CSV export holds your own fields and the N#.
- **Source shown:** every search result shows its N#, and every Numista screen says "Source: Numista", with the photo credits Numista gives.
- **15 details per search:** Numista allows at most 15 coin detail lookups for each search, counted month to date and since the start of the previous day. The app keeps those counts (counts only, in UTC) and asks you to search first when a lookup would go over.
- **Monthly and parallel limits:** the app stops at 2,000 requests a month and sends at most 4 requests to Numista at once (Numista allows 10).

Values are estimates, not appraisals. This project is not made, affiliated with or endorsed by PCGS, NGC, Numista, metalpriceapi.com, UPCitemdb or any AI company.
