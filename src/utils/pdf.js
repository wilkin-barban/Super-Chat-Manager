'use strict';

const path = require('node:path');

const pdfjsRoot = path.dirname(require.resolve('pdfjs-dist/package.json'));
const assetDirectory = (name) => path.join(pdfjsRoot, name) + path.sep;

/**
 * Extract raw text from a PDF Buffer. The legacy ESM build is loaded only for
 * PDF requests; Node caches the import across calls.
 *
 * @param {Buffer} buffer - Raw PDF data
 * @returns {Promise<string>} Text in page order
 */
async function extractPdfText(buffer) {
  if (!Buffer.isBuffer(buffer)) {
    throw new Error('Input must be a Buffer');
  }

  if (buffer.length < 5 || buffer.toString('utf8', 0, 5) !== '%PDF-') {
    throw new Error('Not a valid PDF file: missing %PDF- magic bytes');
  }

  const { getDocument } = await import('pdfjs-dist/legacy/build/pdf.mjs');
  const task = getDocument({
    data: new Uint8Array(buffer),
    useSystemFonts: true,
    disableFontFace: true,
    standardFontDataUrl: assetDirectory('standard_fonts'),
    cMapUrl: assetDirectory('cmaps'),
    cMapPacked: true,
    wasmUrl: assetDirectory('wasm'),
  });

  try {
    const doc = await task.promise;
    const pages = [];
    for (let i = 1; i <= doc.numPages; i++) {
      const page = await doc.getPage(i);
      const content = await page.getTextContent();
      const text = content.items
        .map((item) => item.str)
        .filter((str) => typeof str === 'string' && str.trim().length > 0)
        .join(' ');
      if (text) pages.push(text);
    }

    return pages.join('\n\n').trim();
  } finally {
    await task.destroy();
  }
}

module.exports = {
  extractPdfText,
  extractText: extractPdfText,
};
