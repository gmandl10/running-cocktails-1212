import crypto from 'node:crypto';
import { getRows, appendRow } from './_sheets.js';

// Two callers:
//   scanner.js (the scan button in a Team Red invitation) sends { t, by: own invitation code }
//   pass.html (QR opened with a normal camera app) sends only { t }
// Only scans by a Team Red player are logged, to the sheet's `scans` tab
// (time, name, team, scanId, scannedBy); everything else gets the same reply and is ignored,
// so Blue players scanning codes can't cost Red points. The team is only written
// to the sheet, never sent back, so scanning someone never tells you their team.
// Score for Team Red = unique scanIds with team "red" minus unique scanIds with team "blue"
// (count scanIds, not names: two guests are called Paul and two Greta).

// Scans count until midnight after the party, German time (CET = UTC+1)
const CUTOFF = Date.parse('2026-12-13T00:00:00+01:00');

export default async function handler(req, res) {
  res.setHeader('Access-Control-Allow-Origin', '*');
  res.setHeader('Access-Control-Allow-Methods', 'POST, OPTIONS');
  res.setHeader('Access-Control-Allow-Headers', 'Content-Type');
  res.setHeader('Cache-Control', 'no-store');

  if (req.method === 'OPTIONS') {
    return res.status(200).end();
  }

  // POST only, so link previews (e.g. WhatsApp) fetching the page never count as a scan
  if (req.method !== 'POST') {
    return res.status(405).json({ error: 'Method not allowed' });
  }

  const clean = (v) => String(v || '').toUpperCase().replace(/[^A-Z0-9]/g, '');
  const sameCode = (a, b) => {
    const x = Buffer.from(clean(a)), y = Buffer.from(clean(b));
    return x.length >= 8 && x.length === y.length && crypto.timingSafeEqual(x, y);
  };
  const id = clean((req.body || {}).t);
  const by = (req.body || {}).by;
  if (id.length !== 8) {
    return res.status(400).json({ error: 'This guest pass is not valid.' });
  }

  try {
    const rows = await getRows(process.env.GOOGLE_INVITATIONS_TAB || 'invitations');
    const p = rows.find((r) => String(r.scanId || '').toUpperCase() === id);
    if (!p) {
      return res.status(404).json({ error: 'This guest pass is not valid.' });
    }
    if (Date.now() >= CUTOFF) {
      return res.status(200).json({ firstName: p.firstName || '', expired: true });
    }

    const scanner = by ? rows.find((r) => sameCode(r.code, by)) : null;
    if (!scanner || scanner.team !== 'red') {
      return res.status(200).json({ firstName: p.firstName || '', expired: false });
    }

    await appendRow({
      time: new Date().toLocaleString('de-DE', { timeZone: 'Europe/Berlin' }),
      name: p.firstName || '',
      team: p.team || '',
      scanId: id,
      scannedBy: scanner.firstName || ''
    }, process.env.GOOGLE_SCANS_TAB || 'scans');

    return res.status(200).json({ firstName: p.firstName || '', expired: false });
  } catch (err) {
    console.error(err);
    return res.status(500).json({ error: 'Could not check the guest pass' });
  }
}
