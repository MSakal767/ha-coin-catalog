// Reads the barcode or QR code on a grading holder label from a photo.
// Works over plain http (no live camera needed): the phone's camera app
// takes the photo and the decoding happens here in the browser.

const ZXING_URL = new URL("vendor/zxing.min.js", import.meta.url).href;

// What a label code tells us. PCGS QR codes link to pcgs.com/cert/<number>;
// NGC QR codes link to ngccoin.com/certlookup/<number>-<number>. Older PCGS
// labels carry a long number (16 to 24 digits) that holds the coin number,
// grade and cert number; the cert number is usually its last 8 digits, so
// that one is marked as a guess for the owner to check against the label.
export function certFromText(text) {
  const raw = String(text ?? "").trim();
  if (!raw) return null;
  let m = raw.match(/ngccoin\.[a-z.]+\/certlookup\/(\d{5,10}-\d{1,4})/i);
  if (m) return { cert: m[1], service: "NGC", guessed: false, raw };
  m = raw.match(/pcgs\.com\/cert\/(?:verification\/)?(\d{5,10})/i) || raw.match(/[?&]cert(?:no|number)?=(\d{5,10})/i);
  if (m) return { cert: m[1], service: /pcgs/i.test(raw) ? "PCGS" : null, guessed: false, raw };
  const digits = raw.replace(/\D/g, "");
  if (digits.length === raw.replace(/[\s-]/g, "").length) {
    if (digits.length >= 5 && digits.length <= 10) return { cert: digits, service: null, guessed: false, raw };
    if (digits.length >= 12) return { cert: digits.slice(-8), service: "PCGS", guessed: true, raw };
  }
  return { cert: null, service: null, guessed: false, raw };
}

// Product barcodes on packages (UPC and EAN), as the panel sends them on.
const PACKAGE_FORMATS = ["UPC_A", "EAN_13", "UPC_E", "EAN_8"];
const LABEL_FORMATS = ["QR_CODE", "CODE_128", "CODE_39", "CODE_93", "ITF", "DATA_MATRIX"];

// The digits of a UPC or EAN barcode if its check digit is right, or null.
export function gtinFromText(text) {
  const digits = String(text ?? "").replace(/\D/g, "");
  if (![8, 12, 13, 14].includes(digits.length)) return null;
  const body = digits.slice(0, -1);
  let sum = 0;
  for (let i = 0; i < body.length; i++) sum += Number(body[body.length - 1 - i]) * (i % 2 === 0 ? 3 : 1);
  if ((10 - (sum % 10)) % 10 === Number(digits.at(-1))) return digits;
  // A UPC-E code's check digit belongs to its long form, so let the app check it.
  return digits.length === 8 && /^[01]/.test(digits) ? digits : null;
}

// Decode one grayscale picture (one byte per pixel) with ZXing.
// Returns the text, or with full=true { text, format } (format like "UPC_A").
export function decodeLuminance(ZXing, lum, width, height, formats = LABEL_FORMATS, full = false) {
  const hints = new Map();
  hints.set(ZXing.DecodeHintType.TRY_HARDER, true);
  hints.set(ZXing.DecodeHintType.POSSIBLE_FORMATS, formats.map((f) => ZXing.BarcodeFormat[f]));
  const reader = new ZXing.MultiFormatReader();
  reader.setHints(hints);
  const attempt = (l, w, h) => {
    try {
      const source = new ZXing.RGBLuminanceSource(l, w, h);
      const r = reader.decode(new ZXing.BinaryBitmap(new ZXing.HybridBinarizer(source)));
      return full ? { text: r.getText(), format: ZXing.BarcodeFormat[r.getBarcodeFormat()] } : r.getText();
    } catch (e) {
      return null;
    }
  };
  let text = attempt(lum, width, height);
  if (text) return text;
  // A label photographed sideways: turn it a quarter turn and try again.
  const turned = new Uint8ClampedArray(width * height);
  for (let y = 0; y < height; y++) {
    for (let x = 0; x < width; x++) turned[x * height + (height - 1 - y)] = lum[y * width + x];
  }
  return attempt(turned, height, width);
}

function loadZXing() {
  if (globalThis.ZXing) return Promise.resolve(globalThis.ZXing);
  return new Promise((resolve, reject) => {
    const s = document.createElement("script");
    s.src = ZXING_URL;
    s.onload = () => resolve(globalThis.ZXing);
    s.onerror = () => reject(new Error("Could not load the barcode reader"));
    document.head.appendChild(s);
  });
}

function luminanceAt(bitmap, maxSide) {
  const scale = Math.min(1, maxSide / Math.max(bitmap.width, bitmap.height));
  const w = Math.max(1, Math.round(bitmap.width * scale));
  const h = Math.max(1, Math.round(bitmap.height * scale));
  const canvas = document.createElement("canvas");
  canvas.width = w; canvas.height = h;
  const ctx = canvas.getContext("2d", { willReadFrequently: true });
  ctx.drawImage(bitmap, 0, 0, w, h);
  const rgba = ctx.getImageData(0, 0, w, h).data;
  const lum = new Uint8ClampedArray(w * h);
  for (let i = 0, j = 0; i < rgba.length; i += 4, j++) {
    lum[j] = (rgba[i] * 299 + rgba[i + 1] * 587 + rgba[i + 2] * 114) / 1000;
  }
  return { lum, w, h };
}

// Read a photo file and return what certFromText finds, or null.
export async function readLabelPhoto(file) {
  const bitmap = await createImageBitmap(file, { imageOrientation: "from-image" });
  try {
    if ("BarcodeDetector" in globalThis) {
      try {
        const found = await new globalThis.BarcodeDetector().detect(bitmap);
        const best = found.map((f) => certFromText(f.rawValue)).find((r) => r && r.cert);
        if (best) return best;
      } catch (e) { /* fall back to ZXing */ }
    }
    const ZXing = await loadZXing();
    for (const side of [1600, 1000, 2400]) {
      const { lum, w, h } = luminanceAt(bitmap, side);
      const text = decodeLuminance(ZXing, lum, w, h);
      if (text) return certFromText(text);
    }
    return null;
  } finally {
    bitmap.close?.();
  }
}

// Read a photo of a package's barcode. Returns { code, upcE } or null.
export async function readPackagePhoto(file) {
  const bitmap = await createImageBitmap(file, { imageOrientation: "from-image" });
  try {
    if ("BarcodeDetector" in globalThis) {
      try {
        const want = ["upc_a", "ean_13", "upc_e", "ean_8"];
        const have = await globalThis.BarcodeDetector.getSupportedFormats?.() ?? want;
        const formats = want.filter((f) => have.includes(f));
        if (formats.length) {
          const found = await new globalThis.BarcodeDetector({ formats }).detect(bitmap);
          for (const f of found) {
            const code = gtinFromText(f.rawValue);
            if (code) return { code, upcE: f.format === "upc_e" };
          }
        }
      } catch (e) { /* fall back to ZXing */ }
    }
    const ZXing = await loadZXing();
    for (const side of [1600, 1000, 2400]) {
      const { lum, w, h } = luminanceAt(bitmap, side);
      const r = decodeLuminance(ZXing, lum, w, h, PACKAGE_FORMATS, true);
      const code = r && gtinFromText(r.text);
      if (code) return { code, upcE: r.format === "UPC_E" };
    }
    return null;
  } finally {
    bitmap.close?.();
  }
}
