import { getRows } from './_sheets.js';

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

  const { phone } = req.query;
  if (!phone) {
    return res.status(400).json({ error: 'Phone parameter is required' });
  }

  // Compare phone numbers by digits only, so "+49 123 456789" matches "0123 456789"
  const normalize = (v) => String(v || '').replace(/\D/g, '').replace(/^00/, '');
  const samePhone = (a, b) => {
    const x = normalize(a), y = normalize(b);
    if (!x || !y) return false;
    return x === y || (x.length >= 9 && y.length >= 9 && x.slice(-9) === y.slice(-9));
  };

  try {
    // Invitations live in their own tab: one row per person, filled from the assignment plan
    const allRows = await getRows(process.env.GOOGLE_INVITATIONS_TAB || 'invitations');
    const rows = allRows.filter((r) => samePhone(r.phone, phone));
    if (rows.length === 0) {
      return res.status(404).json({ error: 'No registration found for this phone number.' });
    }

    const p = rows[0];

    // Cache per phone number on Vercel's CDN for 60s so repeated reloads don't hit Google Sheets
    res.setHeader('Cache-Control', 'public, s-maxage=60, stale-while-revalidate=300');

    // Return only the fields needed for this participant's invitation
    return res.status(200).json({
      firstName: p.firstName || 'Guest',
      assignedRole: p.assigned || '',
      starterLocation: p.starterLocation || '',
      starterExtra: p.starterExtra || '',
      mainLocation: p.mainLocation || '',
      mainExtra: p.mainExtra || '',
      hosting: p.hosting || '',
      secretMission: p.secretMission || ''
    });
  } catch (err) {
    console.error(err);
    return res.status(500).json({ error: 'Could not load invitation' });
  }
}
