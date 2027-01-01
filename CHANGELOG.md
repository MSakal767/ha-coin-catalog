# Change log

What changed in each version of Coin Catalog, newest first.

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
