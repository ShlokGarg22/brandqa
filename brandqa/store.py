"""SQLite storage for immutable report snapshots and their original assets."""
from __future__ import annotations

import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

DEFAULT_DB = Path(__file__).resolve().parent.parent / "data" / "reports.sqlite3"


class ReportStore:
    def __init__(self, path=DEFAULT_DB):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS reports (
                    id TEXT PRIMARY KEY, created_at TEXT NOT NULL, payload TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS assets (
                    report_id TEXT NOT NULL REFERENCES reports(id) ON DELETE CASCADE,
                    position INTEGER NOT NULL, filename TEXT NOT NULL, data BLOB NOT NULL,
                    PRIMARY KEY (report_id, position)
                );
                CREATE TABLE IF NOT EXISTS brand_profiles (
                    id TEXT PRIMARY KEY, payload TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS guideline_documents (
                    sha256 TEXT PRIMARY KEY, filename TEXT NOT NULL, data BLOB NOT NULL
                );
                CREATE TABLE IF NOT EXISTS monitoring_datasets (
                    id TEXT PRIMARY KEY, created_at TEXT NOT NULL, name TEXT NOT NULL,
                    rows_json TEXT NOT NULL, config_json TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS historical_campaigns (
                    id TEXT PRIMARY KEY, brand_id TEXT NOT NULL REFERENCES brand_profiles(id),
                    created_at TEXT NOT NULL, digest TEXT NOT NULL, payload TEXT NOT NULL,
                    UNIQUE(brand_id, digest)
                );
                CREATE TABLE IF NOT EXISTS historical_assets (
                    campaign_id TEXT NOT NULL REFERENCES historical_campaigns(id) ON DELETE CASCADE,
                    creative_id TEXT NOT NULL, filename TEXT NOT NULL, data BLOB NOT NULL,
                    PRIMARY KEY(campaign_id, creative_id)
                );
                CREATE TABLE IF NOT EXISTS trend_research (
                    id TEXT PRIMARY KEY, brand_id TEXT NOT NULL REFERENCES brand_profiles(id),
                    created_at TEXT NOT NULL, payload TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS trend_monitors (
                    brand_id TEXT PRIMARY KEY REFERENCES brand_profiles(id),
                    research_id TEXT NOT NULL REFERENCES trend_research(id),
                    latest_id TEXT NOT NULL REFERENCES trend_research(id),
                    next_run TEXT NOT NULL, last_success TEXT NOT NULL,
                    status TEXT NOT NULL, message TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS impact_experiments (
                    id TEXT PRIMARY KEY, brand_id TEXT NOT NULL REFERENCES brand_profiles(id),
                    created_at TEXT NOT NULL, digest TEXT NOT NULL, payload TEXT NOT NULL,
                    UNIQUE(brand_id, digest)
                );
                CREATE TABLE IF NOT EXISTS competitors (
                    id TEXT PRIMARY KEY, brand_id TEXT NOT NULL REFERENCES brand_profiles(id),
                    identity TEXT NOT NULL, created_at TEXT NOT NULL, payload TEXT NOT NULL,
                    UNIQUE(brand_id, identity)
                );
                CREATE TABLE IF NOT EXISTS competitor_discoveries (
                    id TEXT PRIMARY KEY, competitor_id TEXT NOT NULL REFERENCES competitors(id),
                    created_at TEXT NOT NULL, payload TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS competitor_website_research (
                    id TEXT PRIMARY KEY, brand_id TEXT NOT NULL REFERENCES brand_profiles(id) ON DELETE CASCADE,
                    created_at TEXT NOT NULL, payload TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS competitor_creatives (
                    id TEXT PRIMARY KEY, competitor_id TEXT NOT NULL REFERENCES competitors(id),
                    digest TEXT NOT NULL, created_at TEXT NOT NULL, last_seen TEXT NOT NULL,
                    payload TEXT NOT NULL, image BLOB,
                    UNIQUE(competitor_id, digest)
                );
                CREATE TABLE IF NOT EXISTS customer_voice (
                    brand_id TEXT PRIMARY KEY REFERENCES brand_profiles(id) ON DELETE CASCADE,
                    payload TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS landing_audits (
                    id TEXT PRIMARY KEY, brand_id TEXT NOT NULL REFERENCES brand_profiles(id),
                    payload TEXT NOT NULL, desktop BLOB, mobile BLOB
                );
                CREATE INDEX IF NOT EXISTS landing_audits_brand_idx ON landing_audits(brand_id);
            """)

    @contextmanager
    def _connect(self):
        conn = sqlite3.connect(self.path, timeout=10)
        conn.execute("PRAGMA foreign_keys=ON")
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def save(self, payload, assets):
        if len(payload.get("images", [])) != len(assets):
            raise ValueError("Each report image must have one stored original.")
        report_id = str(uuid.uuid4())
        created_at = datetime.now(timezone.utc).isoformat()
        serialized = json.dumps(payload, ensure_ascii=False, allow_nan=False)
        with self._connect() as conn:
            conn.execute("INSERT INTO reports VALUES (?, ?, ?)", (report_id, created_at, serialized))
            conn.executemany("INSERT INTO assets VALUES (?, ?, ?, ?)",
                             [(report_id, i, name, data) for i, (name, data) in enumerate(assets)])
        return report_id

    def list_reports(self, brand_id=None):
        with self._connect() as conn:
            rows = conn.execute("""
                SELECT r.id, r.created_at, COUNT(a.position),
                       json_extract(r.payload, '$.brand_profile.id'),
                       json_extract(r.payload, '$.images[0].name'),
                       (SELECT json_group_array(json_extract(value, '$.name'))
                          FROM json_each(r.payload, '$.images'))
                FROM reports r LEFT JOIN assets a ON a.report_id=r.id
                WHERE (? IS NULL OR COALESCE(json_extract(r.payload, '$.brand_profile.id'), '') = ?)
                GROUP BY r.id ORDER BY r.created_at DESC
            """, (brand_id, brand_id))
            return [{"id": row[0], "created_at": row[1], "image_count": row[2],
                     "brand_id": row[3], "name": row[4], "image_names": json.loads(row[5])} for row in rows]

    def save_brand(self, profile, brand_id=None):
        brand_id = brand_id or str(uuid.uuid4())
        with self._connect() as conn:
            conn.execute('INSERT INTO brand_profiles VALUES (?, ?) ON CONFLICT(id) DO UPDATE SET payload=excluded.payload',
                         (brand_id, json.dumps(profile, ensure_ascii=False)))
        return {'id': brand_id, **profile}

    def save_guideline(self, digest, filename, data):
        with self._connect() as conn:
            conn.execute('INSERT OR IGNORE INTO guideline_documents VALUES (?, ?, ?)', (digest, filename, data))

    def get_guideline(self, digest):
        with self._connect() as conn:
            row = conn.execute('SELECT filename,data FROM guideline_documents WHERE sha256=?', (digest,)).fetchone()
            if not row:
                raise KeyError('Guideline document not found')
            return row

    def list_brands(self):
        with self._connect() as conn:
            return [{'id': row[0], **json.loads(row[1])} for row in conn.execute('SELECT id, payload FROM brand_profiles ORDER BY rowid DESC')]

    def get_brand(self, brand_id):
        with self._connect() as conn:
            row = conn.execute('SELECT payload FROM brand_profiles WHERE id=?', (brand_id,)).fetchone()
            if not row:
                raise KeyError('Brand not found')
            return {'id': brand_id, **json.loads(row[0])}

    def save_monitoring(self, name, rows, config):
        dataset_id = str(uuid.uuid4())
        created_at = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            conn.execute('INSERT INTO monitoring_datasets VALUES (?, ?, ?, ?, ?)',
                         (dataset_id, created_at, name, json.dumps(rows, ensure_ascii=False), json.dumps(config, ensure_ascii=False, allow_nan=False)))
        return dataset_id

    def list_monitoring(self, brand_id=None):
        with self._connect() as conn:
            return [{'id': row[0], 'created_at': row[1], 'name': row[2]} for row in conn.execute(
                "SELECT id, created_at, name FROM monitoring_datasets WHERE (? IS NULL OR COALESCE(json_extract(config_json, '$.brand_id'), '') = ?) ORDER BY created_at DESC", (brand_id, brand_id))]

    def list_report_creatives(self, brand_id=None):
        with self._connect() as conn:
            rows = conn.execute("SELECT id, created_at, payload FROM reports WHERE (? IS NULL OR COALESCE(json_extract(payload, '$.brand_profile.id'), '') = ?) ORDER BY created_at DESC", (brand_id, brand_id)).fetchall()
        return [{'report_id': row[0], 'created_at': row[1], 'image_index': i, 'name': img.get('name', f'Creative {i + 1}')}
                for row in rows for i, img in enumerate(json.loads(row[2]).get('images', []))]

    def get_monitoring(self, dataset_id):
        with self._connect() as conn:
            row = conn.execute('SELECT created_at, name, rows_json, config_json FROM monitoring_datasets WHERE id=?', (dataset_id,)).fetchone()
            if not row:
                raise KeyError('Dataset not found')
            return {'id': dataset_id, 'created_at': row[0], 'name': row[1], 'rows': json.loads(row[2]), 'config': json.loads(row[3])}

    def update_monitoring(self, dataset_id, config, brand_id=None):
        from .monitoring import MonitoringConfig, validate_config
        with self._connect() as conn:
            conn.execute('BEGIN IMMEDIATE')
            row = conn.execute('SELECT rows_json,config_json FROM monitoring_datasets WHERE id=?', (dataset_id,)).fetchone()
            if not row:
                raise KeyError('Dataset not found')
            old_brand = json.loads(row[1]).get('brand_id', '')
            if brand_id is not None and old_brand != brand_id:
                raise KeyError('Dataset not found')
            if old_brand != config.get('brand_id', ''):
                raise ValueError('The company workspace of an imported campaign cannot be changed.')
            old_config = json.loads(row[1])
            if old_config.get('meta_account_id', '') != config.get('meta_account_id', ''):
                raise ValueError('The source account of an imported campaign cannot be changed.')
            if old_config.get('meta_account_id') and (config.get('sample_data') or config.get('currency') != old_config.get('currency')):
                raise ValueError('Meta data uses the connected account currency and real-data status.')
            config = validate_config(MonitoringConfig.model_validate(config), json.loads(row[0]), self)
            result = conn.execute('UPDATE monitoring_datasets SET config_json=? WHERE id=?',
                                  (json.dumps(config, ensure_ascii=False, allow_nan=False), dataset_id))
            if not result.rowcount:
                raise KeyError('Dataset not found')

    def append_monitoring(self, dataset_id, incoming, brand_id=None):
        """Merge daily rows transactionally; identical CSV retries are idempotent."""
        from decimal import Decimal
        from .monitoring import baseline_for
        with self._connect() as conn:
            conn.execute('BEGIN IMMEDIATE')
            row = conn.execute('SELECT rows_json,config_json FROM monitoring_datasets WHERE id=?', (dataset_id,)).fetchone()
            if not row:
                raise KeyError('Dataset not found')
            rows, config = json.loads(row[0]), json.loads(row[1])
            if brand_id is not None and config.get('brand_id', '') != brand_id:
                raise KeyError('Dataset not found')
            if config.get('meta_account_id'):
                raise ValueError('Fetch a new Meta snapshot to refresh this account.')
            existing = {(r['creative'], r['date']): r for r in rows}
            added = 0
            for r in incoming:
                key = (r['creative'], r['date'])
                if key in existing:
                    if any(Decimal(str(r[k])) != Decimal(str(existing[key][k])) for k in ('impressions', 'clicks', 'conversions', 'spend', 'revenue')):
                        raise ValueError(f'Conflicting existing data for {r["creative"]} on {r["date"]}. Upload only new daily records.')
                    continue
                existing[key] = r
                added += 1
            if len(existing) > 20000:
                raise ValueError('Campaign may contain at most 20,000 rows.')
            merged = sorted(existing.values(), key=lambda r: (r['date'], r['creative']))
            baseline_for(config, merged, self)
            conn.execute('UPDATE monitoring_datasets SET rows_json=? WHERE id=?', (json.dumps(merged, ensure_ascii=False), dataset_id))
        return added

    def load(self, report_id):
        with self._connect() as conn:
            row = conn.execute("SELECT payload FROM reports WHERE id=?", (report_id,)).fetchone()
            if not row:
                raise KeyError("Report not found")
            assets = [(name, data) for name, data in conn.execute("SELECT filename,data FROM assets WHERE report_id=? ORDER BY position", (report_id,))]
        return json.loads(row[0]), assets

    def save_report_claim_review(self, report_id, index, review):
        self._save_report_image_data(report_id, index, 'claim_review', review)

    def save_report_revision_plan(self, report_id, index, plan):
        self._save_report_image_data(report_id, index, 'revision_plan', plan)

    def save_report_revision_review(self, report_id, index, review):
        self._save_report_image_data(report_id, index, 'revision_review', review)

    def _save_report_image_data(self, report_id, index, field, value):
        path = f'$.images[{index}].{field}'
        with self._connect() as conn:
            changed = conn.execute(
                "UPDATE reports SET payload=json_set(payload, ?, json(?)) WHERE id=? AND json_type(payload, ?)='object'",
                (path, json.dumps(value, ensure_ascii=False, allow_nan=False), report_id, f'$.images[{index}]'),
            ).rowcount
            if not changed:
                raise KeyError(report_id)

    def save_landing_audit(self, brand_id, payload, images):
        audit_id = str(uuid.uuid4())
        with self._connect() as conn:
            conn.execute("INSERT INTO landing_audits VALUES (?,?,?,?,?)", (
                audit_id, brand_id, json.dumps(payload, ensure_ascii=False, allow_nan=False),
                images.get("desktop"), images.get("mobile"),
            ))
        return {"id": audit_id, **payload}

    def list_landing_audits(self, brand_id):
        with self._connect() as conn:
            rows = conn.execute("""SELECT id, json_extract(payload,'$.url'),
                    json_extract(payload,'$.captured_at'), json_extract(payload,'$.creative.name')
                    FROM landing_audits WHERE brand_id=? ORDER BY rowid DESC""", (brand_id,)).fetchall()
        return [{"id": row[0], "url": row[1], "captured_at": row[2], "creative_name": row[3]} for row in rows]

    def get_landing_audit(self, brand_id, audit_id):
        with self._connect() as conn:
            row = conn.execute("SELECT payload FROM landing_audits WHERE brand_id=? AND id=?",
                               (brand_id, audit_id)).fetchone()
        if not row:
            raise KeyError("Landing page audit not found.")
        return {"id": audit_id, **json.loads(row[0])}

    def save_landing_pagespeed(self, brand_id, audit_id, pagespeed):
        with self._connect() as conn:
            updated = conn.execute("""UPDATE landing_audits SET payload=json_set(payload, '$.pagespeed', json(?))
                    WHERE brand_id=? AND id=?""",
                    (json.dumps(pagespeed, allow_nan=False), brand_id, audit_id))
            if not updated.rowcount:
                raise KeyError("Landing page audit not found.")

    def landing_screenshot(self, brand_id, audit_id, device):
        column = {"desktop": "desktop", "mobile": "mobile"}[device]
        with self._connect() as conn:
            row = conn.execute(f"SELECT {column} FROM landing_audits WHERE brand_id=? AND id=?",
                               (brand_id, audit_id)).fetchone()
        if not row or row[0] is None:
            raise KeyError("Screenshot not found.")
        return row[0]

    def save_historical_campaign(self, brand_id, digest, payload, assets):
        campaign_id = str(uuid.uuid4())
        created_at = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            inserted = conn.execute('INSERT OR IGNORE INTO historical_campaigns VALUES (?,?,?,?,?)',
                (campaign_id,brand_id,created_at,digest,json.dumps(payload,ensure_ascii=False,allow_nan=False)))
            if inserted.rowcount:
                conn.executemany('INSERT INTO historical_assets VALUES (?,?,?,?)',
                    [(campaign_id, creative_id, name, data) for creative_id,name,data in assets])
            else:
                campaign_id = conn.execute('SELECT id FROM historical_campaigns WHERE brand_id=? AND digest=?', (brand_id,digest)).fetchone()[0]
        return self.get_historical_campaign(brand_id, campaign_id)

    def list_historical_campaigns(self, brand_id):
        with self._connect() as conn:
            rows = conn.execute('SELECT id,created_at,payload FROM historical_campaigns WHERE brand_id=? ORDER BY created_at DESC,id DESC', (brand_id,)).fetchall()
        return [{'id':row[0], 'created_at':row[1], **json.loads(row[2])} for row in rows]

    def get_historical_campaign(self, brand_id, campaign_id):
        with self._connect() as conn:
            row = conn.execute('SELECT created_at,payload FROM historical_campaigns WHERE brand_id=? AND id=?', (brand_id,campaign_id)).fetchone()
            if not row:
                raise KeyError('Historical campaign not found')
        return {'id':campaign_id,'created_at':row[0],**json.loads(row[1])}

    def get_historical_asset(self, brand_id, campaign_id, creative_id):
        with self._connect() as conn:
            row = conn.execute('SELECT a.filename,a.data FROM historical_assets a JOIN historical_campaigns c ON c.id=a.campaign_id WHERE c.brand_id=? AND a.campaign_id=? AND a.creative_id=?', (brand_id,campaign_id,creative_id)).fetchone()
            if not row:
                raise KeyError('Historical creative not found')
        return row

    def save_trend_research(self, brand_id, payload):
        research_id = str(uuid.uuid4())
        created_at = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            conn.execute('INSERT INTO trend_research VALUES (?,?,?,?)',
                         (research_id,brand_id,created_at,json.dumps(payload,ensure_ascii=False,allow_nan=False)))
        return {'id':research_id,'created_at':created_at,**payload}

    def trend_monitor(self, brand_id):
        with self._connect() as conn:
            row = conn.execute("""SELECT research_id,latest_id,next_run,last_success,status,message
                    FROM trend_monitors WHERE brand_id=?""", (brand_id,)).fetchone()
        keys = ('research_id', 'latest_id', 'next_run', 'last_success', 'status', 'message')
        return dict(zip(keys, row)) if row else None

    def set_trend_monitor(self, brand_id, research_id, next_run, last_success):
        with self._connect() as conn:
            if research_id is None:
                conn.execute("DELETE FROM trend_monitors WHERE brand_id=?", (brand_id,))
            else:
                conn.execute("""INSERT INTO trend_monitors VALUES (?,?,?,?,?,'scheduled','')
                    ON CONFLICT(brand_id) DO UPDATE SET research_id=excluded.research_id,
                    latest_id=excluded.latest_id,next_run=excluded.next_run,last_success=excluded.last_success,
                    status='scheduled',message='' WHERE trend_monitors.research_id<>excluded.research_id""",
                    (brand_id, research_id, research_id, next_run, last_success))
        return self.trend_monitor(brand_id)

    def due_trend_monitors(self, now):
        with self._connect() as conn:
            rows = conn.execute("SELECT brand_id FROM trend_monitors WHERE next_run<=? ORDER BY next_run", (now,))
            return [row[0] for row in rows]

    def claim_trend_monitor(self, brand_id, now, lease, force):
        with self._connect() as conn:
            claimed = conn.execute("""UPDATE trend_monitors SET next_run=?,status='running',message=''
                    WHERE brand_id=? AND (next_run<=? OR (? AND status<>'running'))
                    RETURNING research_id,latest_id""", (lease, brand_id, now, force)).fetchone()
        return claimed

    def finish_trend_monitor(self, brand_id, lease, next_run, status, message, payload=None):
        with self._connect() as conn:
            updated = conn.execute("""UPDATE trend_monitors SET next_run=?,status=?,message=?
                    WHERE brand_id=? AND next_run=? AND status='running'""",
                    (next_run, status, message, brand_id, lease)).rowcount
            if updated and payload is not None:
                research_id = str(uuid.uuid4())
                created_at = datetime.now(timezone.utc).isoformat()
                conn.execute("INSERT INTO trend_research VALUES (?,?,?,?)",
                             (research_id, brand_id, created_at, json.dumps(payload, ensure_ascii=False, allow_nan=False)))
                conn.execute("UPDATE trend_monitors SET latest_id=?,last_success=? WHERE brand_id=?",
                             (research_id, created_at, brand_id))
        return self.trend_monitor(brand_id)

    def save_impact(self, brand_id, digest, payload):
        experiment_id = str(uuid.uuid4())
        created_at = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            conn.execute('INSERT OR IGNORE INTO impact_experiments VALUES (?,?,?,?,?)',
                         (experiment_id, brand_id, created_at, digest, json.dumps(payload, ensure_ascii=False, allow_nan=False)))
            experiment_id = conn.execute('SELECT id FROM impact_experiments WHERE brand_id=? AND digest=?', (brand_id, digest)).fetchone()[0]
        return self.get_impact(brand_id, experiment_id)

    def list_impact(self, brand_id):
        with self._connect() as conn:
            rows = conn.execute('SELECT id,created_at,payload FROM impact_experiments WHERE brand_id=? ORDER BY created_at DESC,id DESC', (brand_id,)).fetchall()
        return [{'id': row[0], 'created_at': row[1], **json.loads(row[2])} for row in rows]

    def save_competitor(self, brand_id, identity, profile, competitor_id=None):
        timestamp = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            if competitor_id:
                try:
                    result = conn.execute('UPDATE competitors SET identity=?,payload=? WHERE brand_id=? AND id=?',
                                          (identity,json.dumps(profile,ensure_ascii=False),brand_id,competitor_id))
                except sqlite3.IntegrityError as exc:
                    raise ValueError('This company already tracks that competitor in this market.') from exc
                if not result.rowcount:
                    raise KeyError('Competitor not found')
            else:
                conn.execute('INSERT OR IGNORE INTO competitors VALUES (?,?,?,?,?)',
                             (str(uuid.uuid4()),brand_id,identity,timestamp,json.dumps(profile,ensure_ascii=False)))
                competitor_id = conn.execute('SELECT id FROM competitors WHERE brand_id=? AND identity=?',(brand_id,identity)).fetchone()[0]
        return self.get_competitor(brand_id,competitor_id)

    def list_competitors(self, brand_id):
        with self._connect() as conn:
            rows = conn.execute('SELECT id,created_at,payload FROM competitors WHERE brand_id=? ORDER BY created_at DESC,id DESC',(brand_id,)).fetchall()
        return [{'id':r[0],'created_at':r[1],**json.loads(r[2])} for r in rows]

    def get_competitor(self, brand_id, competitor_id):
        with self._connect() as conn:
            row = conn.execute('SELECT created_at,payload FROM competitors WHERE brand_id=? AND id=?',(brand_id,competitor_id)).fetchone()
        if not row:
            raise KeyError('Competitor not found')
        return {'id':competitor_id,'created_at':row[0],**json.loads(row[1])}

    def save_competitor_discovery(self, brand_id, competitor_id, payload):
        self.get_competitor(brand_id,competitor_id)
        discovery_id, created_at = str(uuid.uuid4()), datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            conn.execute('INSERT INTO competitor_discoveries VALUES (?,?,?,?)',(discovery_id,competitor_id,created_at,json.dumps(payload,ensure_ascii=False)))
        return {'id':discovery_id,'created_at':created_at,**payload}

    def save_website_research(self, brand_id, payload):
        research_id, created_at = str(uuid.uuid4()), datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            conn.execute('INSERT INTO competitor_website_research VALUES (?,?,?,?)',
                         (research_id, brand_id, created_at, json.dumps(payload, ensure_ascii=False)))
        return {'id':research_id, 'created_at':created_at, **payload}

    def get_website_research(self, brand_id, research_id=None):
        with self._connect() as conn:
            if research_id is None:
                row = conn.execute('SELECT id,created_at,payload FROM competitor_website_research WHERE brand_id=? ORDER BY created_at DESC LIMIT 1', (brand_id,)).fetchone()
                if not row:
                    return None
            else:
                row = conn.execute('SELECT id,created_at,payload FROM competitor_website_research WHERE brand_id=? AND id=?', (brand_id,research_id)).fetchone()
                if not row:
                    raise KeyError('Website research not found')
        return {'id':row[0], 'created_at':row[1], **json.loads(row[2])}

    def save_website_benchmark(self, brand_id, research_id, benchmark):
        with self._connect() as conn:
            updated = conn.execute("UPDATE competitor_website_research SET payload=json_set(payload,'$.benchmark',json(?)) WHERE brand_id=? AND id=?",
                                   (json.dumps(benchmark, ensure_ascii=False),brand_id,research_id))
            if not updated.rowcount:
                raise KeyError('Website research not found')
        return self.get_website_research(brand_id, research_id)

    def list_competitor_discoveries(self, brand_id, competitor_id):
        self.get_competitor(brand_id,competitor_id)
        with self._connect() as conn:
            rows = conn.execute('SELECT id,created_at,payload FROM competitor_discoveries WHERE competitor_id=? ORDER BY created_at DESC,id DESC',(competitor_id,)).fetchall()
        return [{'id':r[0],'created_at':r[1],**json.loads(r[2])} for r in rows]

    def save_competitor_creative(self, brand_id, competitor_id, digest, payload, image=None):
        self.get_competitor(brand_id,competitor_id)
        timestamp = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            conn.execute('INSERT INTO competitor_creatives VALUES (?,?,?,?,?,?,?) ON CONFLICT(competitor_id,digest) DO UPDATE SET last_seen=excluded.last_seen',
                         (str(uuid.uuid4()),competitor_id,digest,timestamp,timestamp,json.dumps(payload,ensure_ascii=False,allow_nan=False),image))
            record_id = conn.execute('SELECT id FROM competitor_creatives WHERE competitor_id=? AND digest=?',(competitor_id,digest)).fetchone()[0]
        return self.get_competitor_creative(brand_id,competitor_id,record_id)[0]

    def list_competitor_creatives(self, brand_id, competitor_id):
        self.get_competitor(brand_id,competitor_id)
        with self._connect() as conn:
            rows = conn.execute('SELECT id,created_at,last_seen,payload,image IS NOT NULL FROM competitor_creatives WHERE competitor_id=? ORDER BY last_seen DESC,id DESC',(competitor_id,)).fetchall()
        return [{'id':r[0],'created_at':r[1],'last_seen':r[2],'has_image':bool(r[4]),**json.loads(r[3])} for r in rows]

    def get_competitor_creative(self, brand_id, competitor_id, record_id):
        self.get_competitor(brand_id,competitor_id)
        with self._connect() as conn:
            row = conn.execute('SELECT created_at,last_seen,payload,image FROM competitor_creatives WHERE competitor_id=? AND id=?',(competitor_id,record_id)).fetchone()
        if not row:
            raise KeyError('Competitor creative not found')
        return {'id':record_id,'created_at':row[0],'last_seen':row[1],'has_image':row[3] is not None,**json.loads(row[2])},row[3]

    def set_competitor_analysis(self, brand_id, competitor_id, record_id, analysis):
        self.get_competitor(brand_id,competitor_id)
        with self._connect() as conn:
            conn.execute('BEGIN IMMEDIATE')
            row = conn.execute('SELECT payload FROM competitor_creatives WHERE competitor_id=? AND id=?',(competitor_id,record_id)).fetchone()
            if not row:
                raise KeyError('Competitor creative not found')
            payload = json.loads(row[0])
            payload['analysis'] = analysis
            conn.execute('UPDATE competitor_creatives SET payload=? WHERE competitor_id=? AND id=?',(json.dumps(payload,ensure_ascii=False,allow_nan=False),competitor_id,record_id))
        return self.get_competitor_creative(brand_id,competitor_id,record_id)[0]

    def get_impact(self, brand_id, experiment_id):
        with self._connect() as conn:
            row = conn.execute('SELECT created_at,payload FROM impact_experiments WHERE brand_id=? AND id=?', (brand_id, experiment_id)).fetchone()
            if not row:
                raise KeyError('Impact experiment not found')
        return {'id': experiment_id, 'created_at': row[0], **json.loads(row[1])}

    def finish_impact(self, brand_id, experiment_id, result):
        with self._connect() as conn:
            conn.execute('BEGIN IMMEDIATE')
            row = conn.execute('SELECT payload FROM impact_experiments WHERE brand_id=? AND id=?', (brand_id, experiment_id)).fetchone()
            if not row:
                raise KeyError('Impact experiment not found')
            payload = json.loads(row[0])
            previous = payload.get('result')
            if previous and previous['digest'] != result['digest']:
                raise ValueError('This result is finalized. Create a separate experiment for a new data window.')
            if not previous:
                payload['result'] = result
                conn.execute('UPDATE impact_experiments SET payload=? WHERE brand_id=? AND id=?',
                             (json.dumps(payload, ensure_ascii=False, allow_nan=False), brand_id, experiment_id))
        return self.get_impact(brand_id, experiment_id)

    def review_impact(self, brand_id, experiment_id, status, notes):
        with self._connect() as conn:
            conn.execute('BEGIN IMMEDIATE')
            row = conn.execute('SELECT payload FROM impact_experiments WHERE brand_id=? AND id=?', (brand_id, experiment_id)).fetchone()
            if not row:
                raise KeyError('Impact experiment not found')
            payload = json.loads(row[0])
            if not payload.get('result'):
                raise ValueError('Upload final performance data first.')
            if status == 'approved' and not payload['result']['learning_eligible']:
                raise ValueError('The result does not meet the requirements for reusable learning.')
            payload['review'] = {'status': status, 'notes': notes, 'reviewed_at': datetime.now(timezone.utc).isoformat()}
            conn.execute('UPDATE impact_experiments SET payload=? WHERE brand_id=? AND id=?',
                         (json.dumps(payload, ensure_ascii=False, allow_nan=False), brand_id, experiment_id))
        return self.get_impact(brand_id, experiment_id)

    def list_trend_research(self, brand_id):
        with self._connect() as conn:
            rows = conn.execute('SELECT id,created_at,payload FROM trend_research WHERE brand_id=? ORDER BY created_at DESC,id DESC',(brand_id,)).fetchall()
        return [{'id':row[0],'created_at':row[1],**json.loads(row[2])} for row in rows]

    def get_trend_research(self, brand_id, research_id):
        with self._connect() as conn:
            row = conn.execute('SELECT created_at,payload FROM trend_research WHERE brand_id=? AND id=?',(brand_id,research_id)).fetchone()
            if not row:
                raise KeyError('Trend research not found')
        return {'id':research_id,'created_at':row[0],**json.loads(row[1])}

