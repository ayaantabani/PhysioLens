/**
 * PhysioLens – Feedback API Server
 * Stack : Node.js + Express + mssql
 * Port  : 3000  (change via env PORT)
 *
 * Endpoints:
 *   POST /api/feedback  – submit feedback
 *   GET  /api/feedback  – list all feedback (admin)
 *   GET  /              – serves the feedback form (index.html)
 */

'use strict';

const express    = require('express');
const sql        = require('mssql');
const path       = require('path');
const rateLimit  = require('express-rate-limit');

const app  = express();
const PORT = process.env.PORT || 3000;

/* ── SQL Server config ──────────────────────────────────────────────
   Update the values below to match your SQL Server instance.
   Alternatively set environment variables (recommended for production).
   ─────────────────────────────────────────────────────────────────── */
const dbConfig = {
  user:     process.env.DB_USER     || 'sa',
  password: process.env.DB_PASSWORD || 'YourPasswordHere',
  server:   process.env.DB_SERVER   || 'localhost',       // e.g. 'DESKTOP-ABC\\SQLEXPRESS'
  database: process.env.DB_NAME     || 'PhysioLensDB',
  port:     parseInt(process.env.DB_PORT || '1433', 10),
  options: {
    encrypt:                true,
    trustServerCertificate: true,   // set false if you have a valid cert
    enableArithAbort:       true
  },
  pool: {
    max: 10,
    min: 0,
    idleTimeoutMillis: 30000
  }
};

/* ── Connection pool ── */
let pool;
async function getPool() {
  if (!pool) {
    pool = await sql.connect(dbConfig);
    console.log('Connected to SQL Server:', dbConfig.server, '/', dbConfig.database);
  }
  return pool;
}

/* ── Middleware ── */
app.use(express.json({ limit: '20kb' }));
app.use(express.static(path.join(__dirname)));   // serves index.html, style.css, form.js

/* Rate limiting – max 20 submissions per IP per 15 minutes */
const limiter = rateLimit({
  windowMs: 15 * 60 * 1000,
  max:      20,
  standardHeaders: true,
  legacyHeaders:   false,
  message: { success: false, message: 'Too many requests. Please try again later.' }
});
app.use('/api/feedback', limiter);

/* ── Input sanitiser ── */
function sanitise(str, maxLen = 1000) {
  if (str === null || str === undefined) return null;
  return String(str).trim().slice(0, maxLen);
}

/* ── POST /api/feedback ── */
app.post('/api/feedback', async (req, res) => {
  try {
    const { fullName, email, rating, category, comments, wouldRecommend } = req.body;

    /* --- Validation --- */
    const errors = [];

    const name = sanitise(fullName, 100);
    if (!name || name.length < 2) errors.push('Full name is required (min 2 chars).');

    const emailVal = sanitise(email, 150);
    if (emailVal && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(emailVal)) {
      errors.push('Invalid email address.');
    }

    const ratingVal = parseInt(rating, 10);
    if (isNaN(ratingVal) || ratingVal < 1 || ratingVal > 5) {
      errors.push('Rating must be between 1 and 5.');
    }

    const validCategories = ['UI', 'Accuracy', 'Performance', 'Features', 'General', 'Other'];
    const cat = sanitise(category, 50);
    if (!cat || !validCategories.includes(cat)) {
      errors.push('A valid category is required.');
    }

    const commentsVal   = sanitise(comments, 1000);
    const recommendVal  = wouldRecommend === true || wouldRecommend === 'true' || wouldRecommend === 1;

    if (errors.length) {
      return res.status(400).json({ success: false, errors });
    }

    /* --- Persist via stored procedure --- */
    const db = await getPool();
    const result = await db.request()
      .input('FullName',       sql.NVarChar(100),  name)
      .input('Email',          sql.NVarChar(150),  emailVal || null)
      .input('Rating',         sql.TinyInt,        ratingVal)
      .input('Category',       sql.NVarChar(50),   cat)
      .input('Comments',       sql.NVarChar(1000), commentsVal || null)
      .input('WouldRecommend', sql.Bit,            recommendVal)
      .execute('usp_InsertFeedback');

    const newId = result.recordset[0]?.NewFeedbackID ?? null;

    return res.status(201).json({
      success:    true,
      message:    'Feedback submitted successfully.',
      feedbackId: newId
    });

  } catch (err) {
    console.error('POST /api/feedback error:', err.message);
    return res.status(500).json({ success: false, message: 'Internal server error.' });
  }
});

/* ── GET /api/feedback  (admin listing) ── */
app.get('/api/feedback', async (req, res) => {
  try {
    const db     = await getPool();
    const result = await db.request().execute('usp_GetAllFeedback');
    return res.json({ success: true, data: result.recordset });
  } catch (err) {
    console.error('GET /api/feedback error:', err.message);
    return res.status(500).json({ success: false, message: 'Internal server error.' });
  }
});

/* ── Fallback: serve index.html for any unknown GET ── */
app.get('*', (req, res) => {
  res.sendFile(path.join(__dirname, 'index.html'));
});

/* ── Start ── */
app.listen(PORT, () => {
  console.log(`PhysioLens feedback server running → http://localhost:${PORT}`);
});

/* ── Graceful shutdown ── */
process.on('SIGINT',  shutdown);
process.on('SIGTERM', shutdown);
async function shutdown() {
  console.log('\nShutting down…');
  if (pool) await pool.close();
  process.exit(0);
}
