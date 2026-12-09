// ============================================================
// Tests for PDF Text Extractor Utility (pdfjs-dist ESM)
// ============================================================
'use strict';

const { describe, it } = require('node:test');
const assert = require('node:assert/strict');
const { extractPdfText } = require('../src/utils/pdf.js');

const { makePdf } = require('./helpers/pdf-fixture');

describe('PDF Extractor Utility (src/utils/pdf.js)', () => {
  it('rechaza entradas que no sean un Buffer válido', async () => {
    await assert.rejects(
      async () => await extractPdfText(null),
      /Input must be a Buffer/i
    );
    await assert.rejects(
      async () => await extractPdfText('cadena de texto'),
      /Input must be a Buffer/i
    );
  });

  it('valida la firma binaria mágica (%PDF-) al inicio del buffer', async () => {
    const invalidBuffer = Buffer.from('NOT-A-PDF content data');
    await assert.rejects(
      async () => await extractPdfText(invalidBuffer),
      /missing %PDF- magic bytes|not a valid PDF/i
    );
  });

  it('extrae el contenido de texto de un buffer PDF válido', async () => {
    const pdfBuffer = makePdf(['Manual de Usuario Super Chat Manager']);
    const text = await extractPdfText(pdfBuffer);
    assert.ok(typeof text === 'string', 'El resultado debe ser una cadena');
    assert.match(text, /Manual de Usuario Super Chat Manager/i);
  });

  it('extrae correctamente textos con caracteres de múltiples palabras', async () => {
    const pdfBuffer = makePdf(['Guia de configuracion y soporte tecnico RAG']);
    const text = await extractPdfText(pdfBuffer);
    assert.match(text, /Guia de configuracion y soporte tecnico RAG/i);
  });

  it('maneja buffers corruptos que inician con %PDF- pero tienen estructura inválida', async () => {
    const corruptPdf = Buffer.from('%PDF-1.4 corrupt data string without pdf structure');
    await assert.rejects(
      async () => await extractPdfText(corruptPdf)
    );
  });
  it('preserva el orden de páginas y los acentos sin incluir páginas vacías', async () => {
    const input = makePdf(['Introducción (prueba)', '', 'Configuração e ação']);
    assert.equal(await extractPdfText(input), ['Introducción (prueba)', 'Configuração e ação'].join('\n\n'));
  });

  it('devuelve texto vacío para un PDF sin contenido legible', async () => {
    assert.equal(await extractPdfText(makePdf([''])), '');
  });

  it('permite extraer un documento válido tras rechazar un documento corrupto', async () => {
    await assert.rejects(extractPdfText(Buffer.from('%PDF-1.4 corrupt')));
    assert.equal(await extractPdfText(makePdf(['Segundo documento'])), 'Segundo documento');
  });

});
