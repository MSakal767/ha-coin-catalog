<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/MSakal767/ha-coin-catalog/main/custom_components/coin_catalog/brand/dark_logo.png">
    <img alt="My Coin Catalog" src="https://raw.githubusercontent.com/MSakal767/ha-coin-catalog/main/custom_components/coin_catalog/brand/logo.png">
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

*Version 0.8.3 (`v0.8.3`). See what changed in the [change log](CHANGELOG.md).*

## See it

![The Coins page: totals at the top and a list of coins with photo, grade, value and cost](https://raw.githubusercontent.com/MSakal767/ha-coin-catalog/main/docs/images/coins-page.png)

*Every coin in one list, with what it's worth and what you paid.*

![A chart of the collection's value against its cost over a year](https://raw.githubusercontent.com/MSakal767/ha-coin-catalog/main/docs/images/value-over-time.png)

*Your collection's value over time, and the insurance report right below it.*

![A coin's window with photos of both sides](https://raw.githubusercontent.com/MSakal767/ha-coin-catalog/main/docs/images/coin-photos.png)

*Up to six photos for each item.*

![The Coins page and a coin's window on a phone](https://raw.githubusercontent.com/MSakal767/ha-coin-catalog/main/docs/images/phone.png)

*On your phone, too.*

The pictures show a made-up sample collection. Its values and metal prices are examples.

## What it does

- **Coins, mint sets and a want list,** with about 70 optional details for each item. Fill in as many or as few as you like.
- **Values your way:** your own figure, your Red Book's, PCGS's price guide (with your own key) or melt value.
- **Scanning:** read a PCGS or NGC holder label, or the barcode on a mint set's package, from a photo.
- **Goals and grading:** see how close a set is to done, and keep track of what's out for grading.
- **An insurance report** with photos, ready to print or save as a PDF.
- **Import, export and backup:** CSV for spreadsheets, and one zip file that holds everything.
- **Optional AI help:** fill in details from a photo, suggest missing ones, or ask your voice assistant about your coins. It uses the AI you already have in Home Assistant.
- **Sensors** for the collection's value, cost, metal and counts, for your dashboards and automations.

**[See the full feature list](docs/FEATURES.md).** There's also a Help tab inside the app.

## Install

Follow the [install guide](INSTALL.md). In Home Assistant 2026.11 or newer, add `https://github.com/MSakal767/ha-coin-catalog` under **Settings > Marketplace > Add from link**.

## Keys (all optional, each person uses their own)
- **PCGS:** free account, then a token from the PCGS Public API page.
- **Numista:** free API key (2,000 requests a month, price estimates included). Making the key means accepting Numista's API Terms of Use; see [how the app uses each provider's data](docs/DATA-TERMS.md).
- **metalpriceapi.com:** free key for spot prices (personal use only, with attribution; commercial use needs a paid plan).
- **UPCitemdb:** no key needed. Package barcode lookups use its free plan (100 a day, 6 a minute). Only barcodes your catalog hasn't saved are sent.

Without keys you can still catalog coins and type values yourself.

## Where data lives
`config/.storage/coin_catalog.catalog` (the catalog) and `config/coin_catalog/photos/`. Both are in Home Assistant backups. The app's own **Download backup** (Import and export tab) saves both as one zip file you can keep elsewhere.

## Personal use: the fine print, kept short
- **Made for collectors:** Coin Catalog is for keeping track of your own coins, for personal, non-commercial use.
- **Bring your own keys:** PCGS, Numista and MetalpriceAPI data are optional. Each person gets their own PCGS token, Numista key and metalpriceapi.com key and accepts that provider's terms; the app has no shared key. MetalpriceAPI's free plan is for personal use only, and commercial use needs a paid plan. PCGS's agreement in particular doesn't allow its data to be sold, published or passed to anyone else.
- **Bring your own AI:** the AI features use whatever AI you set up in Home Assistant, under that service's own terms. The app has no AI key of its own. PCGS data is never sent to the AI.
- **A good guess, not an appraisal:** values are estimates from price guides, melt value or your own figures.
- **Not official:** this project is not made, affiliated with or endorsed by PCGS, NGC, Numista, metalpriceapi.com or UPCitemdb.

These limits come from the price data providers' terms. The app's own code is under the MIT License (see [LICENSE](LICENSE)), which lets others use, change and share the code; it doesn't change what PCGS's or Numista's terms allow with their data.

## Problems and ideas

Something not working, or an idea to share? [Open an issue](https://github.com/MSakal767/ha-coin-catalog/issues/new/choose). Please don't post your keys or anything about your collection that you'd rather keep private.

## More to read

- [Change log](CHANGELOG.md): what changed in each version
- [Full feature list](docs/FEATURES.md)
- [How the app uses each provider's data](docs/DATA-TERMS.md): PCGS, Numista and MetalpriceAPI
- [Releasing a new version](RELEASING.md): the automatic checks and the steps

## Support

[![Buy me a coffee](https://img.shields.io/badge/Buy%20me%20a%20coffee-support%20the%20project-FFDD00?logo=buymeacoffee&logoColor=black)](https://buymeacoffee.com/msakal767)

If Coin Catalog earns a spot in your collection, you can [buy me a coffee](https://buymeacoffee.com/msakal767). It's optional and doesn't unlock anything; every feature stays free.

Values are estimates, not appraisals. This project is not made, affiliated with or endorsed by PCGS, NGC, Numista, metalpriceapi.com, UPCitemdb or any AI company.
