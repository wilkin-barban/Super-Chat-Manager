'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');

// No existing files or provider credentials are needed for this test.
process.env.DB_PATH = ':memory:';
const { db, initDb, closeDb } = require('../db');
const { createRagService } = require('../src/services/rag');
const { createHarness } = require('./admin-router-harness');
const { makePdf } = require('./helpers/pdf-fixture');

test('PDF de texto: carga autenticada, indexación SQLite y recuperación del contenido', async (t) => {
  await initDb();
  t.after(closeDb);
  const ragService = createRagService({ db });
  const { app } = createHarness({ ragService });
  const server = app.listen(0, '127.0.0.1');
  t.after(async () => new Promise((resolve) => server.close(resolve)));
  if (!server.listening) {
    await new Promise((resolve, reject) => {
      server.once('listening', resolve);
      server.once('error', reject);
    });
  }

  const text = 'La válvula sintética farolvioleta usa repuestos exclusivos.';
  const form = new FormData();
  form.append('file', new Blob([makePdf(['Manual ficticio', text])], { type: 'application/pdf' }), 'manual-sintetico.pdf');
  const response = await fetch('http://127.0.0.1:' + server.address().port + '/api/admin/rag/documents/file', {
    method: 'POST',
    headers: { authorization: 'Bearer admin' },
    body: form,
    signal: AbortSignal.timeout(8000),
  });
  const body = await response.json();
  assert.equal(response.status, 200, JSON.stringify(body));
  assert.equal(body.status, 'pending');
  assert.equal((await ragService.retrieve('farolvioleta')).length, 0);

  assert.deepEqual(await ragService.promotePending(), { indexed: 1, pending: 0 });
  const retrieved = await ragService.retrieve('válvula farolvioleta');
  assert.ok(retrieved.some((entry) => entry.documentId === body.documentId && entry.text.includes(text)));
});
