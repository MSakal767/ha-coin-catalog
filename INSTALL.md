# Installing Coin Catalog

Coin Catalog is a custom integration for Home Assistant. It adds a **Coins** page to the sidebar and sensors for your collection's value.

Coin Catalog is for managing your own collection, for personal, non-commercial use. See [Personal use](#personal-use) at the end.

## What you need
- Home Assistant 2026.3 or newer (the integration's icon needs 2026.3; the Marketplace needs 2026.11).
- An administrator account in Home Assistant.
- Optional keys for values: a Numista API key, a PCGS API token and a metalpriceapi.com key. The app works without them; you can type values yourself.

## Option 1: install from the Marketplace (formerly HACS)
This is the easiest way, and it tells you when there is an update. In Home Assistant 2026.11 and newer, HACS is built in as the Marketplace.

1. Go to **Settings > Marketplace**. The first time, accept the warning so Home Assistant can install community content.
2. Select **Add from link** in the upper-right corner.
3. Under **GitHub link**, enter `https://github.com/MSakal767/ha-coin-catalog` (or `MSakal767/ha-coin-catalog`) and select **Add**. If the Marketplace asks for a type, choose **Integration** and select **Add** again. If it asks you to connect GitHub, do that first.
4. Open Coin Catalog's page and select **Install**, check the version, then select **Install** again. The Marketplace reminds you that community projects aren't reviewed or supported by Home Assistant.
5. Restart Home Assistant if it asks you to (a repair notice can restart it for you).
6. Go on to [Add the integration](#add-the-integration).

## Option 2: install by hand
Use this for testing, or if you don't use the Marketplace.

1. Download the release zip and unzip it on your computer.
2. Copy the folder `custom_components/coin_catalog` into your Home Assistant `config/custom_components/` folder. If `custom_components` doesn't exist yet, create it. Two easy ways in:
   - the **Samba share** app: open `\\<your Home Assistant address>\config` from your computer;
   - the **File editor** app, inside Home Assistant.
3. Restart Home Assistant: **Settings > System**, then the power button in the upper-right corner, then **Restart Home Assistant**.

## Add the integration
1. Go to **Settings > Devices & services > Add integration** and search for **Coin Catalog**.
2. Enter any keys you have now, or leave them blank and add them later.
3. **Coins** appears in the sidebar. Its **Help** tab (or the Help button at the top) explains setup and each part of the app.

## Get and enter your keys
Each person gets their own keys and accepts each provider's terms. Enter or change them at **Settings > Devices & services > Coin Catalog > Configure**.
- **Numista** (coin details and price estimates): make a free account at numista.com, then request an API key on Numista's API page. Making the key means accepting Numista's API Terms of Use. The free plan allows 2,000 requests a month.
- **PCGS** (price guide values, lookups by cert number or barcode): sign in with a free PCGS account on the PCGS Public API page (api.pcgs.com/publicapi) and generate an access token. Using it means accepting the PCGS API End User Agreement. PCGS allows 100 lookups a day; set how many the nightly refresh may use.
- **metalpriceapi.com** (gold, silver and platinum spot prices): make a free account and copy your API key. The free plan is for personal use only (MetalpriceAPI says personal exploration and evaluation); commercial use needs one of their paid plans. The free plan also asks for a visible "Powered by MetalpriceAPI.com" credit wherever their prices show, and the app adds it for you. Or type spot prices in by hand on the same screen, and no key or credit is needed.
- **UPCitemdb** (package barcode lookups): nothing to set up. The app uses UPCitemdb's free plan, which needs no key or account and allows 100 lookups a day. Turn it off under **Look up new package barcodes on UPCitemdb** if you'd rather the app only remembered barcodes you've saved.

## Updating to a new version
- **From the Marketplace:** new versions appear under **Settings > Updates**. Install the update, then restart Home Assistant.
- **By hand:** copy the new `custom_components/coin_catalog` folder over the old one (replace all files), then restart Home Assistant.
- **After an update:** a Coins page that was already open keeps running the old version until it's reloaded. It shows a notice with a Reload button when that happens. Press it, or press Ctrl+F5.

Your catalog and photos are kept when you update.

## Where your data lives
- `config/.storage/coin_catalog.catalog`: the catalog itself.
- `config/coin_catalog/photos/`: your coin photos.

Both are included in Home Assistant backups. Removing the integration doesn't delete them.

## Troubleshooting
- **Samba share won't connect over Tailscale:** the Samba share app refuses computers it doesn't recognize. Tailscale addresses start with 100 (100.64.0.0 to 100.127.255.255). In the Samba share app's **Configuration**, add `100.64.0.0/10` under **Allow hosts**, save, and restart the app.
- **Coins isn't in the sidebar:** check that the folder is `config/custom_components/coin_catalog` (not nested one level deeper), restart Home Assistant, and add the integration.
- **"PCGS refused the token":** generate a new token on the PCGS Public API page and enter it under Configure.
- **Scanning a slab:** hold the phone close, with the label flat and in good light. On older PCGS labels, check the cert number the app fills in against the one printed on the label.

## Personal use
- Coin Catalog is for managing your own collection, for personal, non-commercial use.
- Each person must get their own PCGS, Numista and metalpriceapi.com keys and accept those providers' terms. MetalpriceAPI's free plan is for personal use only, and commercial use needs a paid plan. PCGS's agreement doesn't allow its data to be passed to anyone else, so the insurance report leaves PCGS values out unless you include them for your own copy.
- Values are estimates, not appraisals.
- Coin Catalog is not made, affiliated with or endorsed by PCGS, Numista or metalpriceapi.com.

These limits come from the price data providers' terms. The app's own code is under the MIT License (see [LICENSE](LICENSE)), which lets others use, change and share the code; it doesn't change what PCGS's, Numista's or MetalpriceAPI's terms allow with their data.
