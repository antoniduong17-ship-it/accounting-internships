// A letter as a PDF: text on letter-size pages in Times, which every reader has. It stays text, so that an applicant system can read it.
const WIDE = [250, 333, 408, 500, 500, 833, 778, 180, 333, 333, 500, 564, 250, 333, 250, 278, 500, 500, 500, 500, 500, 500, 500, 500, 500, 500, 278, 278, 564, 564, 564, 444, 921, 722, 667, 667, 722, 611, 556, 722, 722, 333, 389, 722, 611, 889, 722, 722, 556, 722, 667, 556, 611, 722, 722, 944, 722, 722, 611, 333, 278, 333, 469, 500,
  333, 444, 500, 444, 500, 444, 333, 500, 500, 278, 278, 500, 278, 778, 500, 500, 500, 500, 333, 389, 278, 500, 500, 722, 500, 500, 444, 480, 200, 480, 541];      // Times, from the space to the tilde, in thousandths of the size
const MORE = { "€": [128, 500], "…": [133, 1000], "‘": [145, 333], "’": [146, 333], "“": [147, 444], "”": [148, 444], "•": [149, 350], "–": [150, 500], "—": [151, 1000], "™": [153, 980], "\u00a0": [160, 250], "§": [167, 500], "©": [169, 760], "®": [174, 760], "°": [176, 400], "·": [183, 250], "½": [189, 750], "ß": [223, 500], "æ": [230, 667], "Æ": [198, 889], "ø": [248, 500], "Ø": [216, 722] };
const PLAIN = { "đ": "d", "Đ": "D", "ł": "l", "Ł": "L", "ı": "i", "\u2011": "-", "\u2010": "-", "\u2212": "–", "\u2009": " ", "\u202f": " ", "\t": " " };
const WIDTH = 612, HEIGHT = 792, EDGE = 72, SIZE = 11.5, LEAD = 15.5;

// [the letter's number in the font, its width], or nothing for what the font doesn't have. Those with an accent are as wide as without.
function glyph(c) {
  const n = c.charCodeAt(0);
  if (n >= 32 && n < 127) return [n, WIDE[n - 32]];
  if (MORE[c]) return MORE[c];
  const base = c.normalize("NFD")[0];
  return n >= 192 && n < 256 && base !== c ? [n, WIDE[base.charCodeAt(0) - 32]] : null;
}
// Letters of other languages lose their accents rather than turning into question marks.
const fit = text => [...text].map(c => glyph(c) ? c : PLAIN[c] ?? [...c.normalize("NFD")].filter(x => glyph(x)).join("")).join("");
const width = text => [...text].reduce((w, c) => w + glyph(c)[1], 0) * SIZE / 1000;
function wrap(line) {
  const out = [];
  let now = "";
  for (const word of line.split(/ +/)) {
    const more = now ? now + " " + word : word;
    if (now && width(more) > WIDTH - 2 * EDGE) { out.push(now); now = word; } else now = more;
  }
  return [...out, now];
}
export function letterPdf(text) {
  const lines = text.replace(/\r/g, "").trim().split("\n").flatMap(l => l.trim() ? wrap(fit(l.trim())) : [""]), room = Math.floor((HEIGHT - 2 * EDGE) / LEAD), pages = [];
  for (let i = 0; i < lines.length; i += room) { const page = lines.slice(i, i + room); while (page.length && !page[0]) page.shift(); if (page.length) pages.push(page); }
  if (!pages.length) pages.push([""]);
  const code = line => [...line].map(c => { const n = glyph(c)[0]; return n === 40 || n === 41 || n === 92 ? "\\" + c : n > 126 ? "\\" + n.toString(8).padStart(3, "0") : c; }).join("");
  const parts = ["<< /Type /Catalog /Pages 2 0 R /Lang (en-US) >>", `<< /Type /Pages /Kids [${pages.map((_, i) => `${4 + i * 2} 0 R`).join(" ")}] /Count ${pages.length} >>`, "<< /Type /Font /Subtype /Type1 /BaseFont /Times-Roman /Encoding /WinAnsiEncoding >>"];
  pages.forEach((page, i) => {
    const body = `BT /F1 ${SIZE} Tf ${LEAD} TL ${EDGE} ${HEIGHT - EDGE - SIZE} Td\n${page.map(l => `(${code(l)}) Tj T*`).join("\n")}\nET`;
    parts.push(`<< /Type /Page /Parent 2 0 R /MediaBox [0 0 ${WIDTH} ${HEIGHT}] /Resources << /Font << /F1 3 0 R >> >> /Contents ${5 + i * 2} 0 R >>`, `<< /Length ${body.length} >>\nstream\n${body}\nendstream`);
  });
  let file = "%PDF-1.4\n";
  const at = parts.map((p, i) => { const here = file.length; file += `${i + 1} 0 obj\n${p}\nendobj\n`; return here; }), table = file.length;
  file += `xref\n0 ${parts.length + 1}\n0000000000 65535 f \n${at.map(n => String(n).padStart(10, "0") + " 00000 n \n").join("")}trailer\n<< /Size ${parts.length + 1} /Root 1 0 R >>\nstartxref\n${table}\n%%EOF\n`;
  return Uint8Array.from(file, c => c.charCodeAt(0));      // only plain letters are left in it
}
