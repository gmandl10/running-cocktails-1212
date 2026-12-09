import { appendRow } from './_sheets.js';

export default async function handler(req, res) {
  // CORS Headers
  res.setHeader('Access-Control-Allow-Origin', '*');
  res.setHeader('Access-Control-Allow-Methods', 'POST, OPTIONS');
  res.setHeader('Access-Control-Allow-Headers', 'Content-Type');

  if (req.method === 'OPTIONS') {
    return res.status(200).end();
  }

  if (req.method !== 'POST') {
    return res.status(405).json({ error: 'Method not allowed' });
  }

  // Sign-up deadline: Dec 10th, 12:00 noon German time (CET = UTC+1). Checked on the server,
  // so old open tabs can't register after it.
  const DEADLINE = Date.parse('2026-12-10T12:00:00+01:00');
  if (Date.now() >= DEADLINE) {
    return res.status(403).json({ error: 'Registration is closed / Die Anmeldung ist geschlossen.' });
  }

  try {
    // Trim and length-limit every field so the sheet can't be filled with junk
    const clean = (v, max = 100) => String(v ?? '').trim().slice(0, max);
    const body = req.body || {};
    const firstName = clean(body.firstName);
    const phone = clean(body.phone, 30);

    if (!firstName || !phone) {
      return res.status(400).json({ error: 'Missing required fields' });
    }

    await appendRow({
      firstName,
      teammateName: clean(body.teammateName),
      phone,
      teammatePhone: clean(body.teammatePhone, 30),
      street: clean(body.street),
      houseNo: clean(body.houseNo, 20),
      coursePref: clean(body.coursePref, 50),
      timestamp: new Date().toLocaleString('de-DE', { timeZone: 'Europe/Berlin' })
    });

    return res.status(200).json({ success: true, message: 'Registration saved' });
  } catch (err) {
    console.error(err);
    return res.status(500).json({ error: 'Registration could not be saved' });
  }
}
