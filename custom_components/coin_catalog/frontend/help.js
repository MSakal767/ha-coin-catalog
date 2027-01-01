// Coin Catalog help: how to set the app up and use each part of it.
// Loaded by the Coins page only when the Help tab opens. Plain HTML strings,
// no outside content; keep the wording in step with what the app really does.
//
// Each topic: id (used for links between topics), title, tab (the page tab it
// belongs to, so the Help button opens the right topic), body.
// A link to another topic is <a href="#" data-help="ID">.

export function helpSections({ year = new Date().getFullYear() } = {}) {
  const t = (id) => `<a href="#" data-help="${id}">`;
  return [
    {
      id: "start",
      title: "Set it up",
      body: `
        <p>Coin Catalog keeps your coins and mint sets inside Home Assistant, with photos, values and reports. It adds <b>Coins</b> to the sidebar.</p>
        <h4>What you need</h4>
        <ul>
          <li>Home Assistant 2026.3 or newer.</li>
          <li>An administrator account in Home Assistant.</li>
          <li>Keys for value lookups are optional. Without them you can still catalog everything and type values yourself. See ${t("settings")}Settings and keys</a>.</li>
        </ul>
        <h4>1. Install the files</h4>
        <p><b>From the Marketplace (formerly HACS):</b> go to <b>Settings &gt; Marketplace</b>, find Coin Catalog (or use <b>Add from link</b> with the app's GitHub link), select <b>Install</b>, then restart Home Assistant.</p>
        <p><b>By hand:</b> unzip the download and copy the folder <code>custom_components/coin_catalog</code> into your Home Assistant <code>config/custom_components/</code> folder (create <code>custom_components</code> if it isn't there). The Samba share app or the File editor app makes this easy. Then restart Home Assistant: <b>Settings &gt; System</b>, the power button in the upper-right corner, <b>Restart Home Assistant</b>.</p>
        <h4>2. Add the integration</h4>
        <ol>
          <li>Go to <b>Settings &gt; Devices &amp; services &gt; Add integration</b> and search for <b>Coin Catalog</b>.</li>
          <li>Enter any keys you have, or leave them all blank and add them later.</li>
          <li><b>Coins</b> appears in the sidebar. Open it and start with ${t("coins")}Add coin</a> or ${t("mintsets")}Add ${year} set</a>.</li>
        </ol>
        <h4>Who can change things</h4>
        <p>Home Assistant administrators can add, edit, scan, import, delete and use AI help, and only they see the <b>Fill gaps</b> tab. Other people who use your Home Assistant can look through the catalog, export it and open reports, but the buttons that change things don't show for them.</p>
        <h4>AI help (optional)</h4>
        <p>To have an AI read photos, fill in missing details and answer questions in Assist, set up an AI in Home Assistant first. See ${t("ai")}AI help</a>.</p>
        <h4>Updating to a new version</h4>
        <p>Install the update (Marketplace) or copy the new <code>coin_catalog</code> folder over the old one, then restart Home Assistant. If the Coins page was open, it shows a notice with a <b>Reload</b> button; press it so the page uses the new version. Your catalog and photos are kept.</p>`,
    },
    {
      id: "settings",
      title: "Settings and keys",
      body: `
        <p>Change these any time at <b>Settings &gt; Devices &amp; services &gt; Coin Catalog &gt; Configure</b>. Every key is optional. Keys stay in your Home Assistant and are only sent to the service they belong to. Each person gets their own keys and accepts that service's terms.</p>
        <ul>
          <li><b>PCGS API token:</b> PCGS price guide values, and filling a coin in from its PCGS cert number or holder barcode. Make a free PCGS account, then generate a token on the PCGS Public API page (api.pcgs.com/publicapi). PCGS allows 100 lookups a day.</li>
          <li><b>Numista API key:</b> coin search, coin details and pictures, and price estimates. Make a free account at numista.com and request a key on Numista's API page. The free plan allows 2,000 requests a month.</li>
          <li><b>metalpriceapi.com key:</b> live gold, silver and platinum spot prices, which the app uses for melt values. Make a free account at metalpriceapi.com and copy your key. The free plan is for personal use.</li>
          <li><b>PCGS lookups to use each night:</b> how many of PCGS's 100 daily lookups the nightly refresh may use (80 to start). The rest are left for lookups you make yourself during the day.</li>
          <li><b>Hour of the nightly value refresh (0-23):</b> when the app gets new spot prices and PCGS values each night. 3 means a little after 3 AM.</li>
          <li><b>Look up new package barcodes on UPCitemdb:</b> on to start. It needs no key or account and allows 100 lookups a day. Turn it off if you'd rather the app only remember barcodes you've saved yourself. See ${t("package")}Scan package barcodes</a>.</li>
          <li><b>Gold, silver and platinum spot price (typed):</b> only on the Configure screen. A price typed here is used instead of the live one. Use these if you don't want a metalpriceapi.com key. Clear a box to go back to the live price.</li>
          <li><b>AI for photo reading and missing details:</b> only on the Configure screen. Pick one of your Home Assistant AI Tasks. Leave it blank to use the one picked under <b>Settings &gt; System &gt; AI</b>, or the only one you have. No key is needed here. See ${t("ai")}AI help</a>.</li>
        </ul>
        <p class="tip">The last line of the ${t("io")}Import and export</a> tab shows which services are connected and how many lookups are left.</p>`,
    },
    {
      id: "top",
      title: "The cards at the top",
      body: `
        <p>The cards at the top of the page sum up the collection. They count items whose status is Owned, For trade or Duplicate. Sold items and the want list don't count.</p>
        <ul>
          <li><b>Collection value:</b> the value of everything you hold. "Without a value" counts items the app can't value yet (see ${t("values")}How values work</a>).</li>
          <li><b>Cost:</b> what you paid, plus grading, shipping and fees.</li>
          <li><b>Gain or loss:</b> value minus cost, for the items that have a value. An item the app can't value yet isn't counted as a loss; what you paid for it still shows under Cost.</li>
          <li><b>Melt value:</b> what the precious metal in the collection is worth at today's spot prices.</li>
          <li><b>Coins</b> and <b>Mint sets:</b> how many you hold (quantities included), with the number on the want list.</li>
          <li><b>Spot (per oz):</b> gold, silver and platinum prices. See ${t("spot")}Spot prices</a>.</li>
          <li><b>Away for grading:</b> shows while coins are out at a grader. See ${t("grading")}Grading</a>.</li>
          <li><b>PCGS lookups left today:</b> shows when a PCGS token is set.</li>
        </ul>
        <p><b>Refresh values</b> (top right, administrators only) gets new spot prices and PCGS values right away, within today's PCGS lookups. Otherwise this happens on its own each night. The "Last refresh" line under the cards says what the last refresh did.</p>`,
    },
    {
      id: "coins",
      title: "Coins tab",
      tab: "collection",
      body: `
        <p>Every coin you own, have for trade, hold as a duplicate or have sold. Mint sets have their own tab.</p>
        <h4>Find a coin</h4>
        <ul>
          <li>Type in <b>Search coins</b> to search titles, years, mint marks, series, varieties, grades, PCGS and Numista numbers, cert numbers, where it's stored, tags and notes. Grades work with or without the dash, like <code>MS-65</code>, <code>ms65</code> or <code>PR-69 DCAM</code>. Several words find coins that have all of them, like <code>morgan 65</code>.</li>
          <li>Use the filters under the search box to narrow the list by <b>Status</b>, <b>Denomination</b>, <b>Stored in</b>, <b>Goal</b> and <b>Value</b>. "No value of my own" under Value lists coins with neither My value nor a Red Book value; "No value at all" lists coins the app can't value in any way.</li>
          <li>The list starts on <b>In my collection</b>: owned, for trade and duplicate coins. Sold coins are left out; the line above the list says how many, with a <b>Show sold</b> link. Pick "Sold" or "All, sold too" under Status to see them. Coins that aren't plain Owned get a small tag beside the name.</li>
          <li><b>Clear filters and search</b> above the list puts everything back.</li>
          <li>Click a column heading to sort by it. Click it again to reverse the order.</li>
          <li>On a keyboard, Tab moves through the headings and rows, and Enter opens the coin or sorts by the heading.</li>
          <li>Click a row to open the coin. A long list shows its first 150 coins and adds more as you scroll down.</li>
        </ul>
        <h4>On a phone</h4>
        <p>The list becomes simple rows with each coin's name, grade, year and value. Pick the order under <b>Sort by</b>, and the arrow beside it reverses it. <b>Filters</b> opens the filters. The top shows value, cost and gain; <b>More totals</b> shows the rest.</p>
        <h4>Add or change a coin</h4>
        <ol>
          <li>Press <b>Add coin</b>, or click a coin in the list.</li>
          <li>Only <b>Title</b> is required. Fill in what you know; everything else can wait.</li>
          <li>Press <b>Save</b>. <b>Close</b>, ✕ or Esc leave without saving; if you changed anything, the app asks first.</li>
        </ol>
        <p>The window is split into sections you can open and close: Identity, Catalog numbers, Grade and holder, Where it stands, Value, Purchase, Metal and size, Design, Sale and Notes. <b>Save</b> and <b>Close</b> stay in view at the bottom of the window while you scroll. On a phone the window fills the screen.</p>
        <h4>The Look up menu</h4>
        <p>Press <b>Look up</b> at the top of the window to fill in details from a photo or an outside source:</p>
        <ul>
          <li><b>Scan holder label:</b> read a PCGS or NGC holder label from a photo. See ${t("slab")}Scan a slab</a>.</li>
          <li><b>Scan package barcode:</b> read the barcode on a coin's package. See ${t("package")}Scan package barcodes</a>.</li>
          <li><b>Fill from PCGS cert</b> and <b>Refresh PCGS value:</b> need a PCGS token. See ${t("pcgs")}PCGS lookups</a>.</li>
          <li><b>Find on Numista</b> and <b>Numista details:</b> need a Numista key. See ${t("numista")}Numista</a>.</li>
          <li><b>Fill metal content:</b> fills composition, fineness and weight for standard US silver and gold coins, from the denomination and year.</li>
          <li><b>Fill from photo (AI)</b>, <b>Read my photos (AI)</b> and <b>Suggest missing details (AI)</b>: show when AI help is set up. See ${t("ai")}AI help</a>. Without it, the menu shows <b>Set up AI help</b>, which opens that topic.</li>
        </ul>
        <p class="tip">Fields a lookup fills in get a colored outline, so you can check them. Nothing is kept until you press <b>Save</b>.</p>
        <h4>Status and quantity</h4>
        <p>In <b>Where it stands</b>, <b>Status</b> is Owned, For trade, Duplicate, Sold or Want list. Owned, For trade and Duplicate count toward the collection's value. Want list moves the item to the Want list tab. <b>Quantity</b> is for several of the same coin; values and counts multiply by it. <b>Stored in</b> is where you keep it, like "Safe, box 2".</p>
        <h4>Delete and copy</h4>
        <p><b>Delete</b> removes the coin and its photos. <b>Copy for next year</b> adds a new item for the following year with the same type, series, denomination, metal, storage place and seller, ready for you to add the price and date.</p>`,
    },
    {
      id: "photos",
      title: "Photos",
      body: `
        <p>Each coin or set has six photo boxes. Save a new item once before adding photos.</p>
        <ul>
          <li><b>Coins:</b> obverse, reverse, edge, holder front, holder back and extra.</li>
          <li><b>Mint sets:</b> Front of package, Back of package, Certificate, Coins front, Coins back and Extra.</li>
        </ul>
        <h4>Add a photo</h4>
        <ul>
          <li>Use <b>Choose File</b> under a box. On a phone you can take the picture right then.</li>
          <li>On a computer you can also drag a photo onto its box.</li>
          <li>JPEG, PNG or WebP, up to 8 MB. Large photos are fine; the list shows small copies.</li>
          <li><b>Remove</b> under a photo deletes it.</li>
        </ul>
        <p>With AI help set up, <b>Look up &gt; Read my photos (AI)</b> reads the item's saved photos. See ${t("ai")}AI help</a>. Under <b>Media &gt; Coin Catalog</b> in Home Assistant's sidebar you can also browse every item's photos.</p>
        <h4>Look at photos</h4>
        <p>Click a photo to see it large. Use the arrows (or the arrow keys) to step through the item's other photos. Click the photo again to see it full size, and click the dark area or ✕ to close. The obverse photo (Front of package for a set) is the small picture in the list.</p>`,
    },
    {
      id: "mintsets",
      title: "Mint sets tab",
      tab: "mintsets",
      body: `
        <p>Packaged sets, like Uncirculated, Proof, Silver Proof, Prestige and Special Mint Sets, are kept as one item each.</p>
        <h4>Add sets</h4>
        <ul>
          <li><b>Add ${year} set:</b> opens a new Uncirculated Mint Set for this year, marked as bought from the United States Mint in original packaging with its certificate. Change <b>Item</b> for another kind of set.</li>
          <li><b>Add several years:</b> pick the kind of set and a run of years, with an optional price each. Years you already have are skipped.</li>
          <li><b>Scan package:</b> read the barcode on the set's box. See ${t("package")}Scan package barcodes</a>.</li>
        </ul>
        <h4>The Mint set section</h4>
        <p>Who issued it, whether you kept the original packaging, the certificate and the outer mailing box, the packaging's condition, the Mint product code and order number, how many coins are in it, and the coins inside, one per line.</p>
        <p>Photos sit right under the Mint set section. A new set stays open after <b>Save</b>, so you can add its photos straight away.</p>
        <h4>Good to know</h4>
        <ul>
          <li>Two of the same set, like two Proof Sets bought together, are two items, each with its own photos, price and date. Add the second the same way you added the first.</li>
          <li>The search box and filters work as on the ${t("coins")}Coins tab</a>, with <b>Set type</b> in place of denomination.</li>
          <li>The <b>Item</b> field decides the tab: any set type puts it here, "Coin" puts it on the Coins tab.</li>
          <li>For a set's melt value, fill <b>Pure metal, all coins (troy oz)</b> and <b>Composition</b> under Metal and size.</li>
          <li><b>Copy for next year</b> makes next year's set from this one.</li>
        </ul>`,
    },
    {
      id: "wanted",
      title: "Want list",
      tab: "wanted",
      body: `
        <p>Coins and sets you're looking for. They don't count toward the collection's value.</p>
        <ol>
          <li>Press <b>Add wanted item</b> and give it a title.</li>
          <li>Under <b>Where it stands</b>, set <b>Target grade</b> and <b>Budget</b> if you like. The list's "Value now" column shows what it's worth today, when the app can value it.</li>
          <li>When you buy it, open it, change <b>Status</b> to Owned, fill in the purchase details and save. It moves to the Coins or Mint sets tab.</li>
        </ol>`,
    },
    {
      id: "goals",
      title: "Goals",
      tab: "sets",
      body: `
        <p>A goal tracks how close you are to finishing a run of coins, like "Lincoln cents 1909–1958".</p>
        <ol>
          <li>Press <b>Add goal</b>. Give it a name and the number of coins needed to finish it.</li>
          <li>Open each coin that belongs to it and pick the goal in <b>Where it stands &gt; Collecting goal</b>.</li>
          <li>The bar shows how many you have out of the number needed. Coins you've sold or only want don't count.</li>
        </ol>
        <p>Click a goal to rename it or delete it. Deleting a goal keeps its coins.</p>`,
    },
    {
      id: "grading",
      title: "Grading",
      tab: "grading",
      body: `
        <p>Track coins you send to PCGS, NGC or another grader, and copy the results back when they return.</p>
        <h4>When you send coins</h4>
        <ol>
          <li>Press <b>Add grading submission</b>. Pick the service and fill in the submission number, service level, dates, tracking numbers and costs you know.</li>
          <li>Under <b>Coins in this submission</b>, press <b>Add a coin</b> for each coin, and pick what you asked for (grading, crossover, regrade and so on), the declared value and the fee.</li>
          <li>Save. Update <b>Status</b> as it moves along: Preparing, Sent, Received by grader, Being graded, Shipped back, Back home.</li>
        </ol>
        <h4>When they come back</h4>
        <ol>
          <li>Open the submission. For each coin fill in the grade received, designation, new cert number and any grader's notes. Tick <b>Details grade</b> if the grader noted a problem.</li>
          <li>Press <b>Copy results to coins</b>. It saves the submission, then writes each coin's new grade and cert number and adds its fee to the coin's costs. A coin's PCGS value is looked up again at the next refresh.</li>
        </ol>
        <p>Each coin's window shows any submission it's in. The <b>Away for grading</b> card counts coins in submissions that aren't back home yet.</p>`,
    },
    {
      id: "values",
      title: "How values work",
      body: `
        <p>Each item's value comes from the <b>Value to use</b> field in its Value section:</p>
        <ul>
          <li><b>Auto</b> (the usual choice): your own value if you've typed one, otherwise your Red Book value, otherwise the PCGS price guide, otherwise melt value. It never shows less than melt value.</li>
          <li><b>Manual:</b> only <b>My value (each)</b>.</li>
          <li><b>Red Book:</b> only <b>Red Book value (each)</b>.</li>
          <li><b>PCGS:</b> only the PCGS price guide value.</li>
          <li><b>Melt:</b> only the metal value.</li>
        </ul>
        <p>The small tag beside a value in the list says where it came from: mine, Red Book, pcgs or melt. Values are for one coin and multiply by the quantity.</p>
        <h4>Where values come from</h4>
        <ul>
          <li><b>Your value:</b> type it in <b>My value (each)</b>.</li>
          <li><b>Red Book:</b> type the number from your copy of the Red Book (A Guide Book of United States Coins) into <b>Red Book number</b> under Catalog numbers, and its value for your coin's grade into <b>Red Book value (each)</b>. The app can't look these up, because there's no free source for Red Book values. Note the edition in Notes if you like, since values change each year. The coin window shows your Red Book value beside the PCGS value and under Numista's estimates. It counts as your own value, so it also carries the insurance report.</li>
          <li><b>PCGS price guide:</b> needs a PCGS token, the coin's <b>PCGS number</b> and its <b>Grade</b>. See ${t("pcgs")}PCGS lookups</a>.</li>
          <li><b>Melt value:</b> needs <b>Composition</b> set to silver, gold or platinum, plus <b>Fineness</b> and <b>Weight</b> (or <b>Pure metal, all coins</b>), and spot prices. <b>Look up &gt; Fill metal content</b> does the first part for standard US coins.</li>
          <li><b>Numista estimates</b> are shown in Numista details but never saved. Type one into My value if you want to use it.</li>
        </ul>
        <p><b>Cost</b> is <b>Price paid</b> plus <b>Grading, shipping, fees</b>. Values are estimates, not appraisals.</p>`,
    },
    {
      id: "spot",
      title: "Spot prices",
      body: `
        <p>The <b>Spot (per oz)</b> card shows gold, silver and platinum prices per troy ounce. The app uses them for melt values.</p>
        <ul>
          <li><b>Live prices:</b> add a metalpriceapi.com key in ${t("settings")}Settings</a>. Prices update with the nightly refresh and when you press <b>Refresh values</b>. "Powered by MetalpriceAPI.com" shows while their prices are in use, as their free plan asks.</li>
          <li><b>Typed prices:</b> or type your own prices on the Configure screen. A typed price is used instead of the live one.</li>
        </ul>
        <p>With neither, the card shows dashes and melt values stay blank.</p>`,
    },
    {
      id: "slab",
      title: "Scan a slab",
      tab: "collection",
      body: `
        <p>Take a photo of a PCGS or NGC holder label and the app reads its QR code or barcode.</p>
        <ol>
          <li>On the Coins tab press <b>Scan a slab</b> (it opens a new coin), or pick <b>Look up &gt; Scan holder label</b> in any item's window.</li>
          <li>On a phone the camera opens; on a computer, pick a photo of the label.</li>
          <li>The app fills in the cert number, the barcode, the grading service and "In a grading holder".</li>
          <li>With a PCGS token it goes on to fill the rest from PCGS CoinFacts: title, year, denomination, grade, the price guide value and more. It tries this for NGC holders too.</li>
          <li>Check the outlined fields, then press <b>Save</b>.</li>
        </ol>
        <h4>Tips</h4>
        <ul>
          <li>Hold the phone close, with the label flat, in good light and without glare.</li>
          <li>Older PCGS labels with only a long barcode: the app sends the barcode to PCGS. If it has to fall back to a cert number read from the barcode, it says so; check that number against the label.</li>
          <li>If the scan finds nothing, type the cert number into <b>Cert number</b> and pick <b>Look up &gt; Fill from PCGS cert</b>.</li>
          <li>For an NGC coin, use ${t("ngc")}Verify on NGC</a> to check it on NGC's site.</li>
        </ul>`,
    },
    {
      id: "package",
      title: "Scan package barcodes",
      tab: "mintsets",
      body: `
        <p>Read the UPC or EAN barcode on a coin's or set's package to fill in its details.</p>
        <ol>
          <li>Press <b>Scan package</b> on the Coins or Mint sets tab (it opens a new item), or pick <b>Look up &gt; Scan package barcode</b> in any item's window.</li>
          <li>Take or pick a photo with the barcode flat and filling a good part of the picture.</li>
        </ol>
        <h4>What it fills in</h4>
        <ul>
          <li><b>A barcode you've saved before:</b> copies type, year, title, set details, metal and design from your own catalog, even if that item was later sold or deleted. Never price, dates, grade or photos.</li>
          <li><b>A new barcode:</b> looked up on UPCitemdb (free, 100 a day) if that's turned on in ${t("settings")}Settings</a>. Sellers write those product names, so the app only fills plain facts like the kind of set and the year, and only into empty fields. For a new item it may offer the package picture; leave the box ticked to save it as Front of package (sets) or Extra (coins).</li>
          <li><b>An unknown barcode:</b> fill in the details and save. The app knows that barcode next time.</li>
        </ul>
        <p>You can also type the numbers under the bars into <b>Package barcode</b> (in Identity) on a new item; the app looks them up the same way. Each answer is kept, so a barcode is only looked up once. Many older sets carry a dealer's barcode rather than the Mint's, and UPCitemdb may not know those.</p>`,
    },
    {
      id: "ngc",
      title: "Verify on NGC",
      body: `
        <p>For any coin or set whose <b>Grading service</b> is NGC, a <b>Verify on NGC</b> button shows under the buttons at the top of its window. It opens NGC's own cert check in a new tab.</p>
        <ul>
          <li>If the label's QR code was scanned, it opens that exact page.</li>
          <li>Otherwise type the <b>Cert number</b> (like 1234567-001; ten digits typed without the dash are fixed for you) and pick the <b>Grade</b>. It opens NGC's page for that cert and grade.</li>
          <li>Without a grade, it opens NGC's lookup page, where you type both.</li>
        </ul>
        <p>NGC only shares its data with dealers, so nothing is copied from NGC. Check the coin and grade on NGC's page, then fill them in here.</p>`,
    },
    {
      id: "pcgs",
      title: "PCGS lookups",
      body: `
        <p>With a PCGS token (see ${t("settings")}Settings</a>), the coin window's <b>Look up</b> menu has two PCGS choices:</p>
        <ul>
          <li><b>Fill from PCGS cert:</b> type the number from the holder into <b>Cert number</b> (in Grade and holder), then pick it from the menu. It fills the title, year, denomination, mint mark, series, variety, designation, mintage, designer, edge, metal, weight, size, grade, the price guide value and a link to the coin's CoinFacts page.</li>
          <li><b>Refresh PCGS value:</b> gets today's price guide value for a saved coin. If you changed its PCGS number or grade, save first.</li>
          <li><b>Nightly refresh:</b> each night the app refreshes PCGS values, using up to the number of lookups you set in Settings.</li>
        </ul>
        <p>PCGS allows 100 lookups a day, counted from midnight in your Home Assistant's time zone. The <b>PCGS lookups left today</b> card shows what's left.</p>
        <h4>What PCGS's terms ask for</h4>
        <ul>
          <li><b>Your own agreement:</b> each person who uses PCGS makes their own PCGS account and token, and agrees to PCGS's End User License Agreement there. The app never shares a token or PCGS data.</li>
          <li><b>A credit wherever PCGS data shows:</b> a link to www.pcgs.com and the sentence "the Data is obtained from and is subject to a license agreement with Collectors Universe, Inc. and its divisions PCGS and PSA." It appears at the bottom of the page, in the coin window and on every printed page of a report that includes PCGS values.</li>
          <li><b>PCGS's logo:</b> the agreement also asks for PCGS's logo (its Exhibit A), which the app can't include. If PCGS gives you the file, put it in your Home Assistant <code>config/coin_catalog/</code> folder named <code>pcgs_logo.png</code> (or <code>.svg</code>, <code>.jpg</code>, <code>.webp</code>) and reload the page. The credit then shows it.</li>
          <li><b>Not passed on:</b> PCGS data can't be given to anyone else. Reports leave PCGS values out unless you tick the box. CSV exports and backups that hold PCGS data say at the top that they're for your own use only.</li>
          <li><b>When you stop:</b> ${t("io")}Remove all PCGS data</a> deletes PCGS's data from the catalog. Also delete any exports or backups you saved that hold it.</li>
        </ul>`,
    },
    {
      id: "numista",
      title: "Numista",
      body: `
        <p>With a Numista key (see ${t("settings")}Settings</a>):</p>
        <ol>
          <li>Pick <b>Look up &gt; Find on Numista</b> in a coin's window. It suggests a search from the series and denomination; change it if you like and press <b>Search</b>.</li>
          <li>Press <b>Use</b> beside the right coin. Its Numista number (N#) goes into Catalog numbers and its details show.</li>
          <li><b>Numista details</b> shows pictures, design, metal, size and the issues for the coin's year. <b>Price estimates</b> beside an issue shows Numista's estimates by grade.</li>
        </ol>
        <p>Numista's details are shown live and never saved; only the N# is kept. Numista allows 15 detail lookups for each search, so if the app asks, use Find on Numista first. The free plan has 2,000 requests a month, and the ${t("io")}Import and export</a> tab shows how many are left.</p>`,
    },
    {
      id: "reports",
      title: "Value and reports",
      tab: "reports",
      body: `
        <h4>Value over time</h4>
        <p>The chart shows the collection's value (gold line) against what you paid (dashed line). Pick 1M, 3M, 1Y or All. The app saves one point a day, on days the catalog or a value changes. The Collection value and Collection cost sensors also keep history in Home Assistant's own History page.</p>
        <h4>Inventory report for insurance</h4>
        <ol>
          <li>Pick <b>Group by</b>: year, type, denomination, where stored, or no grouping. Each group gets a subtotal.</li>
          <li>Add who it's for if you like, such as your insurer.</li>
          <li>Tick what to include: photos, sold items, where each item is stored, PCGS price guide values.</li>
          <li>Press <b>Open report</b>. It opens in a new tab. Print it, or choose "Save as PDF" on the print screen.</li>
        </ol>
        <p class="tip">Leave storage places off any copy you send to someone else. Leave PCGS values off too: PCGS's terms don't allow passing its data on. Without them, each item uses your own value, then your Red Book value, then melt value.</p>
        <h4>Items with no value of your own</h4>
        <p>Under the report options, the app lists every item that has neither <b>My value</b> nor a <b>Red Book value</b>. Without PCGS values, the report shows these at melt value or $0, which can leave them underinsured. Each row says what the report shows now, and the PCGS price guide value if the item has one, as a guide.</p>
        <ol>
          <li>Pick <b>My value</b> or <b>Red Book</b> beside the item.</li>
          <li>Type the value for one piece and press <b>Save</b> or Enter. The item leaves the list and the cursor moves to the next one.</li>
          <li>Click an item's name to open its window instead.</li>
        </ol>
        <p>Items whose <b>Value to use</b> is set to Melt, like bullion, aren't listed. On the Coins tab, the <b>Value</b> filter's "No value of my own" shows the same coins.</p>
        <p>If the browser blocks the new tab, an <b>Open the report</b> link appears beside the button. The report's link works for an hour; press Open report again for a fresh one.</p>`,
    },
    {
      id: "io",
      title: "Import, export and backups",
      tab: "io",
      body: `
        <h4>Export</h4>
        <p><b>Collection</b> (items you hold), <b>Want list</b> or <b>Everything</b> saves a CSV file that opens in Excel or Google Sheets. Exports include PCGS values and are for your own records. When the catalog holds PCGS data, the file's first two lines say it's for your own use only and give PCGS's credit; importing the file skips those lines. For a list to send to an insurer, use the ${t("reports")}inventory report</a>.</p>
        <h4>Import</h4>
        <ul>
          <li>Pick a CSV file with a header row. Name the columns like an export does, for example title, year, mint_mark, denomination, grade, price_paid. Export once to see every column name.</li>
          <li>Every exported row has an <b>id</b> column: the item's own number in the catalog. A row whose id is an item you have updates that item, so importing an export again doesn't add anything twice. Only the columns in the file change; a cell you emptied clears that field.</li>
          <li>A row with no id is always added as a new item, even if it matches one you have. Two of the same coin or set stay two separate items, each with its own photos, price and date.</li>
          <li>To add another copy of an item in a spreadsheet, copy its row and clear the id cell. If you forget, the copy is still added as a new item, since an id can only update one item per import.</li>
          <li>A row with no title gets one from its year, mint mark and denomination. A row with none of those is skipped.</li>
          <li>When it finishes, the page says how many items were added and how many were updated.</li>
        </ul>
        <h4>Full backup</h4>
        <p><b>Download backup</b> saves one zip file with every coin and set, all their photos, your goals, grading submissions, value history and remembered package barcodes. Your keys and settings aren't in it; they stay in Home Assistant. Keep a copy somewhere other than Home Assistant, like your computer or a cloud folder. Only an administrator can download or restore a backup. A backup of a catalog with PCGS data holds a file named PCGS-DATA-OWN-USE-ONLY.txt that says it's for your own use only.</p>
        <h4>Restore a backup</h4>
        <ul>
          <li>Pick a backup zip under <b>Restore a backup</b>. Nothing in the catalog is deleted.</li>
          <li><b>Keep the items I have now</b> adds only what's missing: deleted items come back with their photos, and empty photo boxes are filled. Items you have now stay as they are.</li>
          <li><b>Replace items I have now</b> changes items that are in both back to the backup's copy. Items added since the backup stay.</li>
          <li>Items are matched by their id, so restoring the same backup twice doesn't double anything, and your two copies of the same set stay two items.</li>
        </ul>
        <h4>Home Assistant backups</h4>
        <p>The catalog is kept in <code>config/.storage/coin_catalog.catalog</code> and photos in <code>config/coin_catalog/photos/</code>. Both are part of Home Assistant's own backups (<b>Settings &gt; System &gt; Backups</b>). Removing the integration doesn't delete your catalog or photos.</p>
        <h4>Remove all PCGS data</h4>
        <p>Deletes every PCGS value, CoinFacts link and detail a PCGS lookup filled in, and takes PCGS values out of the value history. Items set to use the PCGS value go back to Auto. PCGS numbers, grades and cert numbers stay, since they're on your own holders. Use it if you stop using PCGS or your agreement ends, and also delete exports and backups you saved that hold PCGS data. It asks first, and can't be undone except from a backup.</p>`,
    },
    {
      id: "ai",
      title: "AI help",
      tab: "gaps",
      body: `
        <p>Coin Catalog can use the AI you already have in Home Assistant, like Ollama on your own computer, or OpenAI, Google Gemini or Anthropic. The app has no AI of its own and needs no AI key.</p>
        <ul>
          <li><b>Photo to details:</b> take a photo of a coin, a label, a set's package, a flip or a bag, and the AI fills in what it can read.</li>
          <li><b>Fill gaps:</b> the AI suggests empty details, like metal, weight, size, series and designers, from what each item already has.</li>
          <li><b>Ask in Assist:</b> ask your voice assistant things like "How many Silver Eagles do I have?" or "What's my gold worth?"</li>
        </ul>
        <h4>Set up an AI in Home Assistant first</h4>
        <ol>
          <li>Add an AI integration at <b>Settings &gt; Devices &amp; services &gt; Add integration</b>: for example <b>Ollama</b> (runs on your own computer), <b>OpenAI</b>, <b>Google Gemini</b> or <b>Anthropic</b>.</li>
          <li>Make sure it has an <b>AI Task</b>. Some integrations add one by themselves; for Ollama, open the integration and use <b>Add AI task</b>. For reading photos, pick a model that understands pictures. With Ollama that's a vision model, such as one with "vision" or "vl" in its name.</li>
          <li>Optional: pick it as the default at <b>Settings &gt; System &gt; AI</b>, under AI suggestions, Data generation tasks. If you have more than one AI Task, pick the one for coins at <b>Settings &gt; Devices &amp; services &gt; Coin Catalog &gt; Configure &gt; AI for photo reading and missing details</b>.</li>
          <li>Reload the Coins page. The ${t("gaps")}Fill gaps</a> tab names the AI the app uses.</li>
        </ol>
        <h4>Photo to details</h4>
        <ol>
          <li>Open a coin or set, or start a new one, and pick <b>Look up &gt; Fill from photo (AI)</b>. On a phone the camera can open; on a computer, pick up to six photos. For a saved item with photos, <b>Read my photos (AI)</b> uses those instead.</li>
          <li>Wait while the AI reads. A local AI on a laptop can take a minute or two; you can keep typing meanwhile.</li>
          <li>A list shows what it read. Empty fields are ticked. A field you've already filled is shown with what you have and left unticked, so nothing is overwritten unless you tick it.</li>
          <li>A seller's product number (like an APMEX number on a bag) can go into Notes. Other text it read is under <b>Other text the AI read</b>.</li>
          <li>Press <b>Fill in ticked</b>, check the outlined fields, then press <b>Save</b>.</li>
        </ol>
        <p>It reads dates, mint marks, denominations, series, metal, set types, Mint product codes and the cert number and grading company on a holder label. Sharp, close photos in good light work best. Cloud AIs read small mint marks better than most local ones.</p>
        <h4>Fill gaps</h4>
        <p>In an item's window, <b>Look up &gt; Suggest missing details (AI)</b> works on what's saved, so save first if you changed something. The ${t("gaps")}Fill gaps</a> tab does the same for the whole catalog.</p>
        <h4>Ask in Assist</h4>
        <ol>
          <li>Open <b>Settings &gt; Devices &amp; services</b>, your AI integration, and the conversation agent's settings (the gear or <b>Reconfigure</b>).</li>
          <li>Under <b>Control Home Assistant</b>, tick <b>Coin Catalog</b> (keep <b>Assist</b> ticked if you use it for your home too). The AI needs to support tools; with Ollama, pick a model that does.</li>
          <li>Use that conversation agent in your voice assistant at <b>Settings &gt; Voice assistants</b>, then ask away.</li>
        </ol>
        <p>Assist can tell you counts, values, ounces of gold, silver and platinum, today's spot prices, and which coins match, by year, mint mark, metal, series or set type, and your want list.</p>
        <h4>What the AI never does, and what it never sees</h4>
        <ul>
          <li>It never sets a grade or a value. AI guesses at grades aren't reliable.</li>
          <li>Nothing it suggests is saved until you tick it and save.</li>
          <li>PCGS data is never sent to it, since PCGS's terms don't allow passing its data on: no PCGS values, numbers or details a PCGS lookup filled in. Assist's values leave PCGS values out too, so an item valued only by PCGS counts as having no value.</li>
          <li>What you paid, sellers, notes and where you keep things are never sent. Assist never says where coins are stored, since anyone near a voice assistant can hear it.</li>
          <li>Photos are sent as small copies and deleted from Home Assistant as soon as the AI answers. A cloud AI handles them under its own terms; with Ollama they stay on your network.</li>
        </ul>`,
    },
    {
      id: "gaps",
      title: "Fill gaps tab",
      tab: "gaps",
      body: `
        <p>For administrators. It needs ${t("ai")}AI help</a> set up; until then it says what's missing.</p>
        <ol>
          <li>The tab lists every item missing details the AI could suggest, with what's missing. Items need a title, a series, or a year and denomination for the AI to go on.</li>
          <li>Press <b>Suggest</b> beside one item, or <b>Suggest for all</b>. <b>Stop</b> stops after the item it's on. Untick <b>Let the AI look at each item's photos too</b> for a faster run.</li>
          <li>Each item shows its suggestions, all ticked. Untick any that are wrong, then press <b>Save ticked</b>, or <b>Skip</b>. <b>Save all ticked</b> saves every item at once.</li>
        </ol>
        <p>Only empty fields are filled. Click an item's name to open it.</p>
        <h4>Items with no value</h4>
        <p>Under the list, the tab names every item you hold that has no value at all, so it counts as $0. Add My value, a Red Book value, or the metal content for a melt value. The AI doesn't value coins. For the insurance report, see ${t("reports")}Items with no value of your own</a>.</p>`,
    },
    {
      id: "sensors",
      title: "Dashboards and automations",
      body: `
        <p>Coin Catalog adds sensors you can put on any dashboard or use in automations: Collection value, Collection cost, Gain or loss, Melt value, Coins, Mint sets, Want list, Coins away for grading, Gold spot price, Silver spot price, PCGS lookups left today, Numista requests left this month and Last value refresh. Find them at <b>Settings &gt; Devices &amp; services &gt; Coin Catalog</b>.</p>
        <p>Two actions are available to automations and scripts: <code>coin_catalog.refresh_values</code> (spot prices and PCGS values now) and <code>coin_catalog.refresh_spot</code> (spot prices only).</p>
        <p>To ask about the collection by voice or in chat, see ${t("ai")}AI help</a>, Ask in Assist.</p>`,
    },
    {
      id: "problems",
      title: "Common problems",
      body: `
        <dl>
          <dt>Coins isn't in the sidebar</dt>
          <dd>Check the folder is <code>config/custom_components/coin_catalog</code>, not one level deeper. Restart Home Assistant, then add the integration (see ${t("start")}Set it up</a>).</dd>
          <dt>A button is missing</dt>
          <dd>Buttons that change things, and the Fill gaps tab, only show for Home Assistant administrators. PCGS and Numista buttons only show once their key is set. AI choices only show once an AI Task is set up.</dd>
          <dt>The page looks the same after an update</dt>
          <dd>Press <b>Reload</b> on the notice at the top, or reload the page (Ctrl+F5 on a computer). In the phone app, close it fully and open it again.</dd>
          <dt>"PCGS refused the token"</dt>
          <dd>Generate a new token on the PCGS Public API page and enter it under Configure.</dd>
          <dt>"PCGS's 100 lookups for today are used up"</dt>
          <dd>They come back at midnight. To keep more for daytime use, lower <b>PCGS lookups to use each night</b>.</dd>
          <dt>Numista says to search first</dt>
          <dd>Numista allows 15 detail lookups per search. Pick <b>Look up &gt; Find on Numista</b>, search, then open the details.</dd>
          <dt>"No barcode or QR code found"</dt>
          <dd>Take the photo again closer, flat and in good light, or type the number in by hand.</dd>
          <dt>A photo won't upload</dt>
          <dd>Use a JPEG, PNG or WebP under 8 MB. If it says to sign in again, reload the page and try once more. Only administrators can add photos.</dd>
          <dt>A value shows "–"</dt>
          <dd>The app has nothing to value it with yet. Type <b>My value</b> or a <b>Red Book value</b>, add a PCGS number and grade (with a PCGS token), or add metal content. Also check <b>Value to use</b>; Manual, Red Book, PCGS or Melt use only that one source.</dd>
          <dt>Melt value is blank</dt>
          <dd>The item needs Composition (silver, gold or platinum), Fineness and Weight, or Pure metal in troy oz, and there must be spot prices (see ${t("spot")}Spot prices</a>).</dd>
          <dt>An item is on the wrong tab</dt>
          <dd><b>Item</b> decides Coins or Mint sets, and <b>Status</b> Want list puts it on the Want list.</dd>
          <dt>There are no AI choices in the Look up menu</dt>
          <dd>AI help needs an AI Task in Home Assistant. The menu then shows <b>Set up AI help</b>, and the ${t("gaps")}Fill gaps</a> tab says what's missing. See ${t("ai")}AI help</a>. After adding one, reload the Coins page.</dd>
          <dt>"can't read photos"</dt>
          <dd>The AI Task picked for Coin Catalog doesn't take pictures. Pick a vision model, or another AI Task, on Coin Catalog's Configure screen.</dd>
          <dt>The AI takes long, or "didn't answer within 5 minutes"</dt>
          <dd>A local model on a laptop can be slow, above all with photos. Try one photo at a time, a smaller model, or untick photos on the Fill gaps tab.</dd>
          <dt>The AI read something wrong</dt>
          <dd>Untick it before pressing <b>Fill in ticked</b> or <b>Save ticked</b>, or fix the field before saving. A closer, sharper photo helps.</dd>
          <dt>Assist doesn't know about my coins</dt>
          <dd>Tick <b>Coin Catalog</b> under <b>Control Home Assistant</b> in the conversation agent's settings, and use a model that supports tools. The built-in Home Assistant agent without an AI can't answer these questions.</dd>
          <dt>The report doesn't open</dt>
          <dd>The browser may have blocked the new tab. Use the <b>Open the report</b> link that appears, or allow pop-ups for your Home Assistant.</dd>
        </dl>`,
    },
    {
      id: "personal",
      title: "Personal use and sources",
      body: `
        <ul>
          <li>Coin Catalog is for managing your own collection, for personal, non-commercial use.</li>
          <li>Each person uses their own PCGS, Numista and metalpriceapi.com keys and accepts those services' terms. MetalpriceAPI's free plan is for personal use only.</li>
          <li>Values are estimates, not appraisals.</li>
          <li>AI help uses the AI you set up in Home Assistant, under that service's own terms. AI suggestions can be wrong; check them before saving.</li>
          <li>Coin Catalog is not made, affiliated with or endorsed by PCGS, NGC, Numista, metalpriceapi.com, UPCitemdb, or any AI company.</li>
        </ul>
        <h4>Support the project</h4>
        <p>Coin Catalog is free. If it's useful to you, you can <a href="https://buymeacoffee.com/msakal767" target="_blank" rel="noopener noreferrer">buy me a coffee</a>. It's optional and doesn't unlock anything.</p>`,
    },
  ];
}
