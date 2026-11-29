import { getRows } from './_sheets.js';

export default async function handler(req, res) {
  // CORS Headers
  res.setHeader('Access-Control-Allow-Origin', '*');
  res.setHeader('Access-Control-Allow-Methods', 'GET, OPTIONS');
  res.setHeader('Access-Control-Allow-Headers', 'Content-Type');

  if (req.method === 'OPTIONS') {
    return res.status(200).end();
  }

  if (req.method !== 'GET') {
    return res.status(405).json({ error: 'Method not allowed' });
  }

  try {
    const fullData = await getRows();

    // Privacy filter: return only first names (participant + teammate) to client
    const firstWord = (v) => String(v || "").trim().split(/\s+/)[0] || "";
    const safeGuests = fullData
      .filter(p => p.firstName || p.phone)
      .map(p => ({
        firstName: p.firstName || "Guest",
        teammateName: firstWord(p.teammateName)
      }));

    // Let Vercel's CDN serve this for 30s (and stale for up to 5 min while refreshing),
    // so page views don't each hit Google Sheets
    res.setHeader('Cache-Control', 'public, s-maxage=30, stale-while-revalidate=300');
    return res.status(200).json(safeGuests);
  } catch (err) {
    console.error(err);
    return res.status(500).json({ error: 'Could not load guest list' });
  }
}
