# Change log

What changed in each version of Coin Catalog, newest first.

## 0.8.3 (January 1, 2027)

**Fixed**

- **A garbled answer no longer stops the nightly update.** If PCGS or metalpriceapi.com sends back something the app can't read, such as a "down for maintenance" page, the app notes it and carries on. Numista lookups now show a clear message in the same case.

**New**

- **New name on the Marketplace page.** The page and the logo now say **My Coin Catalog**, the same as the top of the Coins page. In Home Assistant's settings the app is still listed as Coin Catalog.
- **Pictures of the app** on the main page, made with a sample collection.
- **A "Report a problem" form** on GitHub that asks for the details needed to help you.

**Changed**

- **A shorter main page.** The [full feature list](docs/FEATURES.md) and [how the app uses each provider's data](docs/DATA-TERMS.md) now have their own pages.
- The install guide no longer says to wait until the app is published.

Your catalog and photos are not changed by this update.

## 0.8.2 (January 1, 2027)

Fixes from the Marketplace (formerly HACS) review. Thanks to [Franck Nijhof](https://github.com/frenck) for the careful read.

- **Removing a key now works.** If you empty your PCGS, Numista or metalpriceapi.com key under **Configure**, the app stops using it and deletes it from its settings. Before, a key entered at setup stayed in use. If you tried to remove a key in an earlier version, open **Configure**, empty it once more and save.
- **A slow price service no longer stops the nightly update.** If PCGS, Numista or metalpriceapi.com takes too long to answer, the app notes it and carries on.
- **Safer photo credits.** Addresses in Numista's photo credits become links only when they are normal web addresses (`http://` or `https://`). Anything else is shown as plain text.
- **Deleting an item can't hold up Home Assistant.** All of the disk work now runs in the background, which helps on slow storage.

Your catalog and photos are not changed by this update.

## 0.8.1 (December 31, 2026)

First public release.

- New coin icon and logos, and a new README.
- The Assist tools are ready for Home Assistant 2027.10 and 2027.11.
