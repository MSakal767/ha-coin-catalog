<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/MSakal767/ha-coin-catalog/main/custom_components/coin_catalog/brand/dark_logo.png">
    <img alt="Coin Catalog" src="https://raw.githubusercontent.com/MSakal767/ha-coin-catalog/main/custom_components/coin_catalog/brand/logo.png">
  </picture>
</p>

# Coin Catalog for Home Assistant

**Your smart home knows if the garage door is open. Now it can know what's in the coin box, too.**

Every coin has a story: the Morgan dollar from a grandparent, the proof set you bought the year a child was born, the wheat cent that turned up in your change. Coin Catalog gives each one a home, with its photos, its grade, what you paid and what it may be worth today.

Open the **Coins** page in your sidebar and it's all there:

- 📸 **Snap it.** Photograph a holder label or a package barcode and let the app fill in what it can.
- 📈 **Watch it.** See your collection's value against what you paid, charted over time.
- 🗣️ **Ask it.** With an AI assistant set up, say "How many Silver Eagles do I have?" and get an answer from your own catalog.
- 🏆 **Chase it.** Keep a want list, set goals and see how close you are to finishing a set.
- 🧾 **Prove it.** Print a photo inventory to keep with your insurance papers.

Your catalog lives in your own Home Assistant. There's no Coin Catalog account and no subscription, and every feature is free.

Got a shoebox, a safe or just one favorite silver dollar? **[Install it](INSTALL.md)** and start with the coin you'd never sell.

*Version 0.8.2 (`v0.8.2`). See what changed in the [change log](CHANGELOG.md).*

[![Buy me a coffee](https://img.shields.io/badge/Buy%20me%20a%20coffee-support%20the%20project-FFDD00?logo=buymeacoffee&logoColor=black)](https://buymeacoffee.com/msakal767)

If Coin Catalog earns a spot in your collection, you can [buy me a coffee](https://buymeacoffee.com/msakal767). It's optional and doesn't unlock anything; every feature stays free.

## Personal use: the fine print, kept short
- **Made for collectors:** Coin Catalog is for keeping track of your own coins, for personal, non-commercial use.
- **Bring your own keys:** PCGS, Numista and MetalpriceAPI data are optional. Each person gets their own PCGS token, Numista key and metalpriceapi.com key and accepts that provider's terms; the app has no shared key. MetalpriceAPI's free plan is for personal use only, and commercial use needs a paid plan. PCGS's agreement in particular doesn't allow its data to be sold, published or passed to anyone else.
- **Bring your own AI:** the AI features use whatever AI you set up in Home Assistant, under that service's own terms. The app has no AI key of its own. PCGS data is never sent to the AI.
- **A good guess, not an appraisal:** values are estimates from price guides, melt value or your own figures.
- **Not official:** this project is not made, affiliated with or endorsed by PCGS, NGC, Numista, metalpriceapi.com or UPCitemdb.

These limits come from the price data providers' terms. The app's own code is under the MIT License (see [LICENSE](LICENSE)), which lets others use, change and share the code; it doesn't change what PCGS's or Numista's terms allow with their data.

## What it does
- **Banner:** the Coins page opens with a gold coin logo and "My Coin Catalog". The same coin is the integration's icon in Settings (Home Assistant 2026.3 or newer reads it from the `brand` folder).
- **Coins page:** coins, mint sets, want list, collecting goals with completion, import and export (CSV), up to six photos per item. Search finds grades like MS-65; filters for status, denomination, storage place, goal and value; sold items stay out of the list until you ask for them. On a phone the list is simple rows of name, grade and value, and the item window fills the screen with Save always in view. Add a photo with Choose File, or drag it from your computer onto its box. Click a photo to see it large, with arrows to the coin's other photos; click again for full size. Mint sets have their own Photos section, right under the Mint set details, with boxes for the front and back of the package, the certificate and the coins; a new set stays open after Save so its photos can go in right away.
- **US Mint sets:** Uncirculated, Proof, Silver Proof, Prestige, Special Mint and other packaged sets kept as one item, with original packaging, certificate, Mint order number, what's inside and pure metal content. Add this year's set in one click, add a run of years at once, or copy any item for next year.
- **About 70 fields per coin:** identity, catalog numbers (PCGS, Numista N#, KM, Red Book), grade and holder, metal and size, design, purchase, sale, storage location, notes.
- **Values:**
  - PCGS price guide value by PCGS number and grade, refreshed nightly within a daily budget (PCGS allows 100 lookups a day). Fill a coin from its PCGS cert number or its holder's barcode.
  - Numista search, coin details, years and mints, and price estimates by grade. Shown live and never stored, as Numista's API licence asks (only the N# is kept).
  - Melt value from weight, fineness and gold/silver/platinum spot prices (metalpriceapi.com, or typed in by hand). "Fill metal content" knows standard US silver and gold coins.
  - Red Book: a Red Book number and a Red Book value (each) that you type in from your own copy of the Red Book; there's no free source to look them up. The coin window shows it beside the PCGS value and under Numista's estimates.
  - Your own value. "Auto" uses your value, then your Red Book value, then PCGS, then melt, and never shows less than melt. Because the Red Book value is your own figure, it also carries the insurance report, which leaves PCGS values out.
- **Value history:** one value point a day, kept for about ten years, shown as a chart of value against cost on the "Value and reports" tab (1 month, 3 months, 1 year, all). The value and cost sensors also keep long-term statistics in Home Assistant's History.
- **Insurance inventory report:** a printable page of every item with photos, grade, holder, cost and value, grouped by year, type, denomination or storage place, with subtotals. Print it, or save it as a PDF from the browser's print screen. Storage places and PCGS values are left off unless you ask for them.
- **Scan a slab:** take a photo of a PCGS or NGC holder label and the app reads its QR code or barcode, fills in the cert number and service, and (with a PCGS key) fills the rest from PCGS CoinFacts, for NGC holders too. For an NGC coin or mint set, **Verify on NGC** in the item window opens NGC's own cert check in a new tab: the link from the holder's QR code when one was scanned, otherwise NGC's page for the cert number and grade you entered (ten digits typed without the dash, like 6066357002, become 6066357-002). Without a grade it opens NGC's lookup page, where you type both. NGC only gives its data feed to dealers, so nothing is fetched from NGC; you fill in the grade and details after checking NGC's page. When an item is already set to NGC and the scan reads a plain number from an older label's barcode, the number is kept as an NGC cert for you to check against the label. Works on plain http, because it uses a photo rather than a live camera. For older PCGS labels with only a long barcode, the app sends the barcode to PCGS; if PCGS can't use it, the app tries the cert number it read from the barcode and asks you to check that number against the label.
- **Scan package:** on the Coins and Mint sets tabs, and in any item's window, take a photo of the UPC or EAN barcode on a coin's or set's package. A barcode you've saved before fills in from your own catalog (type, year, title, set details, metal and design; never price, dates, grade or photos), even if that item was later sold or deleted. A new barcode is looked up on UPCitemdb's free plan (no key or account, 100 lookups a day), which knows many US Mint packages from the mid-1990s on. Its product names are written by sellers, so the app only takes the type of set, the year and similar plain facts from them, and offers the package picture as the item's front-of-package photo. Each answer is kept, so a barcode is looked up once. You can also type the numbers under the bars into **Package barcode**. Online lookups can be turned off in the settings.
- **Import, backup and restore:** re-importing an exported CSV updates items by their own id instead of adding them again; rows with no id are always new, so two identical coins or sets stay two items. **Download backup** saves one zip with every item, photo, goal, grading submission and the value history; **Restore a backup** adds what's missing (or replaces items in both) and never deletes.
- **Report check:** the Value and reports tab lists items with no value of your own, which the insurance report would show at melt or $0, with a box on each row to type My value or a Red Book value.
- **Grading notes:** problem checkboxes (cleaned, scratched, damaged and others), details grades, toning type and notes, eye appeal. Grading submissions track what went to PCGS, NGC or another grader, its status, dates, tracking and costs, and one button copies the new grades, cert numbers and fees back to the coins.
- **AI help (optional):** uses the AI already set up in Home Assistant (an AI Task, such as Ollama on your own computer, OpenAI, Google Gemini or Anthropic), through Home Assistant's own `ai_task.generate_data` action. No new key.
  - **Photo to details:** Look up > Fill from photo (AI) reads a photo of a coin, holder label, set package, flip or bag (up to six photos), and lists what it read: year, mint mark, denomination, series, metal, set type, Mint product code, cert number. Empty fields come ticked; nothing you've filled is overwritten unless you tick it; nothing is saved until you press Save. A seller's product number (like APMEX's) can go into Notes. Read my photos (AI) uses a saved item's photos.
  - **Fill gaps:** Suggest missing details (AI) in an item's window, and a Fill gaps tab (administrators) for the whole catalog, suggest empty details like metal, weight, size, series and designers, for you to tick and save. The tab also lists items you hold that have no value at all.
  - **Ask in Assist:** registers "Coin Catalog" as a tool set for Home Assistant's AI conversation agents (Control Home Assistant), so a voice assistant can answer "How many Silver Eagles do I have?" or "What's my gold worth?" from the catalog: counts, values, ounces of metal, spot prices and lists of matching coins.
  - **What stays out:** the AI never sets a grade or a value. PCGS values, numbers and PCGS-filled details are never sent to it (PCGS's agreement doesn't allow passing its data on), and Assist's values leave PCGS values out. Prices, sellers, notes and storage places are never sent, and Assist never says where coins are kept. Photos go as small copies that are deleted as soon as the AI answers.
  - Pick which AI Task to use on the Configure screen if you have more than one. Saved photos also show under Media > Coin Catalog, which is how Home Assistant's AI Task reads them.
- **Help:** a Help tab, and a Help button at the top of the page, explain how to set the app up and how to use each part of it, with a search and links between topics. The Help button opens the topic for the tab you're on, and a new, empty catalog opens on setup.
- **Sensors:** collection value, cost, gain or loss (counted on items that have a value), melt value, coin count, mint set count (with set completion as an attribute), want list count, coins away for grading, gold and silver spot, PCGS lookups left today, Numista requests left this month, last refresh.
- **Services:** `coin_catalog.refresh_values`, `coin_catalog.refresh_spot`.

## Keys (all optional, each person uses their own)
- **PCGS:** free account, then a token from the PCGS Public API page.
- **Numista:** free API key (2,000 requests a month, price estimates included). Making the key means accepting Numista's API Terms of Use; see below.
- **metalpriceapi.com:** free key for spot prices (personal use only, with attribution; commercial use needs a paid plan).
- **UPCitemdb:** no key needed. Package barcode lookups use its free plan (100 a day, 6 a minute). Only barcodes your catalog hasn't saved are sent.

Without keys you can still catalog coins and type values yourself.

## Install
See the [install guide](INSTALL.md): the Marketplace (formerly HACS) once the app is listed there, or a manual copy for testing.

## Where data lives
`config/.storage/coin_catalog.catalog` (the catalog) and `config/coin_catalog/photos/`. Both are in Home Assistant backups. The app's own **Download backup** (Import and export tab) saves both as one zip file you can keep elsewhere.

## What a PCGS lookup fills in
PCGS CoinFacts fills the title, year, denomination, mint mark, series, variety (major, minor and die varieties joined), designation, mintage, designer, edge, country, composition and fineness (from PCGS's metal content), weight, diameter, grade, the price guide value and a link to the coin's CoinFacts page. CoinFacts also gives the mint location, a category and population counts; the catalog has no place for those, so they are left out.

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

## Third-party code
The slab scanner includes ZXing for JavaScript (`@zxing/library` 0.21.3, Apache License 2.0), unchanged, in `frontend/vendor/` with its licence. It loads only when you scan a label and only from your own Home Assistant.

## Checks and releases
- **Automatic checks:** on every push and pull request, GitHub runs the Marketplace (formerly HACS) repository check (`.github/workflows/validate.yaml`) and Home Assistant's hassfest check (`.github/workflows/hassfest.yaml`).
- **Releases:** each version gets a git tag and a GitHub release, such as `v0.7.0`, matching `version` in `manifest.json`. See [RELEASING.md](RELEASING.md).

## Not yet verified
- Slab scanning has not been tried on a real holder label yet, and the exact layout of older PCGS barcodes is not published.
- Package scanning worked on a 2021 Proof Set package. UPCitemdb's own pages list US Mint packages up to about 2020, so other newer ones may not be known. Many older sets carry a dealer's barcode instead of the Mint's.
- AI help is tested with a stand-in AI only. It hasn't been tried yet with Ollama or a cloud AI on a real coin, and how well a local vision model reads small mint marks depends on the model.
- PCGS barcode lookup for an NGC holder sends the text read from the label's code; it hasn't been tried with a real NGC holder yet. An NGC holder has no cert fallback, because PCGS's cert lookup only knows PCGS cert numbers.

Values are estimates, not appraisals. This project is not made, affiliated with or endorsed by PCGS, NGC, Numista, metalpriceapi.com, UPCitemdb or any AI company.
