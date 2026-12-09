'use strict';

// Synthetic standard-font PDF with real byte offsets and stream lengths.
function makePdf(pages) {
  const objects = [
    '<< /Type /Catalog /Pages 2 0 R >>',
    '',
    '<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>',
  ];
  const kids = [];
  for (const text of pages) {
    const page = objects.length + 1;
    const content = page + 1;
    kids.push(page + ' 0 R');
    objects.push('<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 3 0 R >> >> /Contents ' + content + ' 0 R >>');
    const literal = text.replace(/[\\()]/g, '\\$&');
    const stream = 'BT /F1 16 Tf 40 700 Td (' + literal + ') Tj ET\n';
    objects.push('<< /Length ' + Buffer.byteLength(stream, 'latin1') + ' >>\nstream\n' + stream + 'endstream');
  }
  objects[1] = '<< /Type /Pages /Kids [' + kids.join(' ') + '] /Count ' + kids.length + ' >>';
  let pdf = '%PDF-1.4\n';
  const xrefRows = ['0000000000 65535 f \n'];
  for (const [index, object] of objects.entries()) {
    xrefRows.push(String(Buffer.byteLength(pdf, 'latin1')).padStart(10, '0') + ' 00000 n \n');
    pdf += (index + 1) + ' 0 obj\n' + object + '\nendobj\n';
  }
  const xref = Buffer.byteLength(pdf, 'latin1');
  pdf += 'xref\n0 ' + xrefRows.length + '\n' + xrefRows.join('') +
    'trailer\n<< /Size ' + xrefRows.length + ' /Root 1 0 R >>\nstartxref\n' + xref + '\n%%EOF\n';
  return Buffer.from(pdf, 'latin1');
}

module.exports = { makePdf };
