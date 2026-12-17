// Helpers for text that must never be parsed as HTML: AI replies, place names
// from OpenStreetMap, anything a user typed.

const ENTITIES = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };

/** Use for every value interpolated into an HTML string, e.g. Leaflet divIcon. */
export const escapeHtml = (value) =>
  String(value ?? "").replace(/[&<>"']/g, (char) => ENTITIES[char]);

/** A web image address that cannot break out of url('…'), or "" when unusable. */
export const safeImageUrl = (value) => {
  if (!value) return "";
  const url = String(value);
  try {
    const { protocol } = new URL(url, "http://localhost");
    if (protocol !== "http:" && protocol !== "https:") return "";
  } catch {
    return "";
  }
  return url.replace(
    /['"()<>\\\s]/g,
    (char) => `%${char.charCodeAt(0).toString(16).padStart(2, "0").toUpperCase()}`,
  );
};

/** Splits **bold** markers so the text can be rendered as React nodes. */
export const splitBold = (text) =>
  String(text ?? "")
    .split(/(\*\*.+?\*\*)/g)
    .map((part, index) =>
      index % 2 ? { text: part.slice(2, -2), bold: true } : { text: part, bold: false },
    )
    .filter((part) => part.text);
