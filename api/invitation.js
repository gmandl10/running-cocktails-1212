import crypto from 'node:crypto';
import { getRows } from './_sheets.js';

// Two ways in:
//   ?code=K7QM2XRP  personal secret code from the invitation link -> full invitation incl. secret mission
//   ?phone=...      phone number -> invitation WITHOUT the secret mission (anyone may know a friend's number)
export default async function handler(req, res) {
  res.setHeader('Access-Control-Allow-Origin', '*');
  res.setHeader('Access-Control-Allow-Methods', 'GET, OPTIONS');
  res.setHeader('Access-Control-Allow-Headers', 'Content-Type');

  if (req.method === 'OPTIONS') {
    return res.status(200).end();
  }

  if (req.method !== 'GET') {
    return res.status(405).json({ error: 'Method not allowed' });
  }

  const { phone, code, lang } = req.query;
  if (!phone && !code) {
    return res.status(400).json({ error: 'Phone or code parameter is required' });
  }

  // Compare phone numbers by digits only, so "+49 123 456789" matches "0123 456789"
  const normalize = (v) => String(v || '').replace(/\D/g, '').replace(/^00/, '');
  const samePhone = (a, b) => {
    const x = normalize(a), y = normalize(b);
    if (!x || !y) return false;
    return x === y || (x.length >= 9 && y.length >= 9 && x.slice(-9) === y.slice(-9));
  };

  // Codes are compared case-insensitively, ignoring spaces/dashes, in constant time
  const cleanCode = (v) => String(v || '').toUpperCase().replace(/[^A-Z0-9]/g, '');
  const sameCode = (a, b) => {
    const x = Buffer.from(cleanCode(a)), y = Buffer.from(cleanCode(b));
    return x.length >= 8 && x.length === y.length && crypto.timingSafeEqual(x, y);
  };

  try {
    // Invitations live in their own tab: one row per person, filled from the assignment plan
    const allRows = await getRows(process.env.GOOGLE_INVITATIONS_TAB || 'invitations');

    const withCode = Boolean(code);
    const p = withCode
      ? allRows.find((r) => sameCode(r.code, code))
      : allRows.find((r) => samePhone(r.phone, phone));
    if (!p) {
      return res.status(404).json({
        error: withCode ? 'This invitation link is not valid.' : 'No registration found for this phone number.'
      });
    }

    // Responses with the secret mission are never cached anywhere; phone lookups may sit on the CDN for 60s
    res.setHeader('Cache-Control', withCode ? 'private, no-store' : 'public, s-maxage=60, stale-while-revalidate=300');

    // Return only the fields needed for this participant's invitation
    return res.status(200).json({
      firstName: p.firstName || 'Guest',
      assignedRole: p.assigned || '',
      starterLocation: p.starterLocation || '',
      starterExtra: p.starterExtra || '',
      mainLocation: p.mainLocation || '',
      mainExtra: p.mainExtra || '',
      hosting: p.hosting || '',
      secretMission: withCode ? ((lang === 'de' && p.secretMissionDe) || p.secretMission || '') : '',
      missionLocked: !withCode,
      // What the QR code on the invitation holds; only with the personal link, so nobody can pull up a friend's QR by phone number
      scanId: withCode ? (p.scanId || '') : '',
      // Team Red gets the guest pass scanner in their mission card; nobody else is told it exists
      canScan: withCode && p.team === 'red'
    });
  } catch (err) {
    console.error(err);
    return res.status(500).json({ error: 'Could not load invitation' });
  }
}
