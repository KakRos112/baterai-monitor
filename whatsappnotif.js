#!/usr/bin/env node
/**
 * whatsappnotif.js
 *
 * Purpose:
 *  - Read the daily summary JSON (06:00 – 05:59 WIB window) from ./data
 *  - Format a WhatsApp-friendly message
 *  - Send to your WA API endpoint for a group or contact
 *
 * Defaults are taken from environment variables but can be overridden via CLI flags.
 *
 * Env (or CLI) config:
 *  - WA_BASE_URL (default: https://wa.segogoreng.my.id)
 *  - WA_SESSION_ID (default: session-cn9pnb1ceezaklj5)
 *  - WA_API_KEY (default: api123@7586948RtHgg)
 *  - WA_TARGET (default: 120363422174561529@g.us)
 *
 * CLI examples:
 *  - node whatsappnotif.js                        # send for yesterday's 06:00 window
 *  - node whatsappnotif.js --date 2025-09-14      # send for 2025-09-14 (06:00..next 05:59)
 *  - node whatsappnotif.js --dry-run              # print message only, do not send
 *  - node whatsappnotif.js --text "Tes kirim WA"   # send a custom text (skip reading summary)
 *  - node whatsappnotif.js --dummy                 # send a dummy summary (no file needed)
 *  - node whatsappnotif.js --target 62xxx@c.us    # override target
 *  - node whatsappnotif.js --base http://host:3020 --session my-session --key key-xxx
 */

const fs = require('fs');
const path = require('path');

// Minimal HTTP(S) JSON POST helper using built-in modules (no fetch dependency)
const http = require('http');
const https = require('https');
const { URL } = require('url');

function httpJsonPost(urlStr, headers, bodyObj) {
  return new Promise((resolve, reject) => {
    const u = new URL(urlStr);
    const isHttps = u.protocol === 'https:';
    const lib = isHttps ? https : http;
    const payload = Buffer.from(JSON.stringify(bodyObj || {}));
    const opts = {
      method: 'POST',
      hostname: u.hostname,
      port: u.port || (isHttps ? 443 : 80),
      path: `${u.pathname}${u.search || ''}`,
      headers: Object.assign({
        'Content-Type': 'application/json',
        'Content-Length': payload.length,
      }, headers || {}),
      timeout: 15000,
    };
    const req = lib.request(opts, (res) => {
      let data = '';
      res.setEncoding('utf8');
      res.on('data', (chunk) => (data += chunk));
      res.on('end', () => {
        const status = res.statusCode || 0;
        if (status < 200 || status >= 300) {
          return reject(new Error(`WA API error ${status}: ${data}`));
        }
        try {
          resolve(JSON.parse(data));
        } catch {
          resolve({ raw: data });
        }
      });
    });
    req.on('error', reject);
    req.on('timeout', () => {
      req.destroy(new Error('Request timeout'));
    });
    req.write(payload);
    req.end();
  });
}

function parseArgs(argv) {
  const args = {};
  for (let i = 2; i < argv.length; i++) {
    const a = argv[i];
    if (a === '--dry-run') args.dryRun = true;
    else if (a === '--date') args.date = argv[++i];
    else if (a === '--target') args.target = argv[++i];
    else if (a === '--base') args.base = argv[++i];
    else if (a === '--session') args.session = argv[++i];
    else if (a === '--key') args.key = argv[++i];
    else if (a === '--text') args.text = argv[++i];
  else if (a === '--dummy') args.dummy = true;
  }
  return args;
}

function getConfigFromEnvAndArgs(args) {
  return {
  baseUrl: args.base || process.env.WA_BASE_URL || 'https://wa.segogoreng.my.id',
    sessionId: args.session || process.env.WA_SESSION_ID || 'session-cn9pnb1ceezaklj5',
    apiKey: args.key || process.env.WA_API_KEY || 'api123@7586948RtHgg',
    target: args.target || process.env.WA_TARGET || '120363422174561529@g.us',
    dryRun: Boolean(args.dryRun),
    date: args.date || null,
    text: args.text || null,
    dummy: Boolean(args.dummy),
  };
}

function getSummaryDate(configDate) {
  // If user passes --date YYYY-MM-DD, use that as the 06:00 start date
  if (configDate) return configDate;
  // Else, compute 'yesterday' date string in Asia/Jakarta terms.
  // For simplicity on Node side, we’ll use local system time; adjust if needed.
  const now = new Date();
  // Get yesterday in local time
  const y = new Date(now.getTime() - 24 * 60 * 60 * 1000);
  const yyyy = y.getFullYear();
  const mm = String(y.getMonth() + 1).padStart(2, '0');
  const dd = String(y.getDate()).padStart(2, '0');
  return `${yyyy}-${mm}-${dd}`;
}

function readSummaryJson(startDateStr) {
  const summaryFile = path.resolve(__dirname, 'data', `daily-summary-${startDateStr}.json`);
  if (!fs.existsSync(summaryFile)) {
    throw new Error(`Summary file not found: ${summaryFile}\nTip: generate via http://localhost:5000/api/daily-summary/generate?start_date=${startDateStr}`);
  }
  const raw = fs.readFileSync(summaryFile, 'utf-8');
  return JSON.parse(raw);
}

function formatNumber(n, fraction = 2) {
  if (n === null || n === undefined) return '-';
  return Number(n).toFixed(fraction);
}

function formatMessage(startDateStr, summary) {
  // Example message template (you can tweak wording/emoji as desired)
  const lines = [];
  lines.push(`🔋 Ringkasan Konsumsi Energi`);
  lines.push(`Periode: ${summary.period_start} → ${summary.period_end} (WIB)`);
  lines.push('');
  lines.push(`Total Energy: ${formatNumber(summary.total_energy_kwh, 3)} kWh`);
  lines.push(`Estimasi Biaya: Rp${Number(summary.estimated_revenue_rp).toLocaleString('id-ID')}`);
  lines.push('');
  lines.push(`Power (W): Min ${formatNumber(summary.min_power)} • Avg ${formatNumber(summary.avg_power)} • Max ${formatNumber(summary.max_power)}`);
  lines.push(`Voltage (V): Min ${formatNumber(summary.min_voltage, 3)} • Max ${formatNumber(summary.max_voltage, 3)}`);
  lines.push(`Current (A): Min ${formatNumber(summary.min_current, 3)} • Max ${formatNumber(summary.max_current, 3)}`);
  lines.push('');
  lines.push(`Records: ${summary.readings_count}`);
  lines.push(`Generated at: ${summary.generated_at}`);
  return lines.join('\n');
}

async function sendToWhatsApp(cfg, message) {
  const url = `${cfg.baseUrl.replace(/\/$/, '')}/api/external/sessions/${encodeURIComponent(cfg.sessionId)}/send-message`;
  const body = { number: cfg.target, message };
  const headers = { 'X-API-Key': cfg.apiKey };
  return httpJsonPost(url, headers, body);
}

async function main() {
  try {
    const args = parseArgs(process.argv);
    const cfg = getConfigFromEnvAndArgs(args);
    const date = getSummaryDate(cfg.date);
    let message;
    if (cfg.text) {
      message = cfg.text;
    } else if (cfg.dummy) {
      const dummy = {
        period_start: `${date} 06:00:00`,
        period_end: `${date} 06:00:00`,
        readings_count: 1234,
        total_energy_kwh: 1.234,
        estimated_revenue_rp: 9876,
        min_power: 321.45,
        avg_power: 456.78,
        max_power: 789.01,
        min_voltage: 49.111,
        max_voltage: 50.222,
        min_current: 5.555,
        max_current: 10.123,
        generated_at: `${date} 06:05:00`,
      };
      message = formatMessage(date, dummy);
    } else {
      const result = readSummaryJson(date);
      const summary = result.summary || result; // support direct summary object
      message = formatMessage(date, summary);
    }

    if (cfg.dryRun) {
      console.log('--- DRY RUN (no send) ---');
      console.log(message);
      return;
    }

    const resp = await sendToWhatsApp(cfg, message);
    console.log('Message sent successfully:', resp);
  } catch (err) {
    console.error('Failed to send WhatsApp summary:', err.message || err);
    process.exitCode = 1;
  }
}

if (require.main === module) {
  main();
}

module.exports = { readSummaryJson, formatMessage, sendToWhatsApp };
