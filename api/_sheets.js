// Minimal Google Sheets client for Vercel functions (no npm dependencies).
// Authenticates as a Google service account; credentials live only in Vercel env vars.
// Files starting with "_" in /api are not exposed as routes by Vercel.
import crypto from 'node:crypto';

const SCOPE = 'https://www.googleapis.com/auth/spreadsheets';
const TOKEN_URL = 'https://oauth2.googleapis.com/token';

let cachedToken = null; // { token, expiresAt } — reused while the function instance stays warm

function config() {
  const email = process.env.GOOGLE_SERVICE_ACCOUNT_EMAIL;
  const key = process.env.GOOGLE_PRIVATE_KEY;
  const sheetId = process.env.GOOGLE_SHEET_ID;
  const tab = process.env.GOOGLE_SHEET_TAB || 'Sheet1';
  if (!email || !key || !sheetId) {
    throw new Error('Google Sheets environment variables are missing on Vercel');
  }
  // Vercel may store the key with literal "\n" sequences; turn them back into newlines
  return { email, key: key.replace(/\\n/g, '\n'), sheetId, tab };
}

const b64url = (input) => Buffer.from(input).toString('base64url');

async function getAccessToken() {
  if (cachedToken && cachedToken.expiresAt > Date.now() + 60_000) return cachedToken.token;

  const { email, key } = config();
  const now = Math.floor(Date.now() / 1000);
  const header = b64url(JSON.stringify({ alg: 'RS256', typ: 'JWT' }));
  const claims = b64url(JSON.stringify({ iss: email, scope: SCOPE, aud: TOKEN_URL, iat: now, exp: now + 3600 }));
  const signature = crypto.createSign('RSA-SHA256').update(`${header}.${claims}`).sign(key, 'base64url');

  const response = await fetch(TOKEN_URL, {
    method: 'POST',
    headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    body: new URLSearchParams({
      grant_type: 'urn:ietf:params:oauth:grant-type:jwt-bearer',
      assertion: `${header}.${claims}.${signature}`
    })
  });
  if (!response.ok) throw new Error('Google authentication failed');

  const data = await response.json();
  cachedToken = { token: data.access_token, expiresAt: Date.now() + data.expires_in * 1000 };
  return cachedToken.token;
}

async function sheetsRequest(path, options = {}) {
  const { sheetId } = config();
  const token = await getAccessToken();
  const response = await fetch(`https://sheets.googleapis.com/v4/spreadsheets/${sheetId}/values/${path}`, {
    ...options,
    headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json', ...options.headers }
  });
  if (!response.ok) throw new Error(`Google Sheets request failed (${response.status})`);
  return response.json();
}

// Returns every data row as an object keyed by the header row (same shape SheetDB returned).
// Reads the sign-up tab unless another tab name is given.
export async function getRows(tabName) {
  const tab = tabName || config().tab;
  const data = await sheetsRequest(encodeURIComponent(tab));
  const [headers = [], ...rows] = data.values || [];
  return rows.map((row) =>
    Object.fromEntries(headers.map((h, i) => [h, row[i] ?? '']))
  );
}

// Appends one row, placing each value under the column whose header matches its key.
// Writes to the sign-up tab unless another tab name is given. An empty tab gets the record's keys as its header row.
export async function appendRow(record, tabName) {
  const tab = tabName || config().tab;
  const headerData = await sheetsRequest(encodeURIComponent(`${tab}!1:1`));
  let headers = (headerData.values && headerData.values[0]) || [];
  if (headers.length === 0) {
    if (!tabName) throw new Error('Sheet has no header row');
    headers = Object.keys(record);
    await sheetsRequest(
      `${encodeURIComponent(`${tab}!A1`)}:append?valueInputOption=RAW&insertDataOption=INSERT_ROWS`,
      { method: 'POST', body: JSON.stringify({ values: [headers] }) }
    );
  }

  const row = headers.map((h) => (record[h] ?? '').toString());
  // RAW = values are stored as plain text, never evaluated as formulas
  await sheetsRequest(
    `${encodeURIComponent(`${tab}!A1`)}:append?valueInputOption=RAW&insertDataOption=INSERT_ROWS`,
    { method: 'POST', body: JSON.stringify({ values: [row] }) }
  );
}
