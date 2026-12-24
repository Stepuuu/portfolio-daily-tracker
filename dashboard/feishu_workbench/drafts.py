"""Private, per-user daily drafts with revision checks and recoverable commits."""
import json

from .store import Rejected, encode


class Drafts:
    def __init__(self, store):
        self.store = store
        with store.db() as db:
            db.executescript('''
                CREATE TABLE IF NOT EXISTS daily_edits (
                    id TEXT PRIMARY KEY, actor TEXT NOT NULL, result TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS daily_commits (
                    id TEXT PRIMARY KEY, actor TEXT NOT NULL, revision INTEGER NOT NULL,
                    preview TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'pending');
            ''')

            db.execute('BEGIN IMMEDIATE')
            schema = db.execute('PRAGMA table_info(daily_drafts)').fetchall()
            old = [c['name'] for c in schema if c['pk']] == ['actor']
            if old:
                db.execute('ALTER TABLE daily_drafts RENAME TO daily_drafts_single')
            db.execute("""CREATE TABLE IF NOT EXISTS daily_drafts (
                actor TEXT NOT NULL, date TEXT NOT NULL, items TEXT NOT NULL DEFAULT '[]',
                revision INTEGER NOT NULL DEFAULT 0, locked_by TEXT NOT NULL DEFAULT '',
                PRIMARY KEY(actor,date))""")
            if old:
                db.execute("""INSERT INTO daily_drafts(actor,date,items,revision,locked_by)
                              SELECT actor,date,items,revision,locked_by FROM daily_drafts_single""")
                db.execute('DROP TABLE daily_drafts_single')

    def pending(self, actor, except_day):
        with self.store.db() as db:
            return [row['date'] for row in db.execute(
                """SELECT date FROM daily_drafts WHERE actor=? AND date!=?
                   AND (items!='[]' OR locked_by!='') ORDER BY date DESC""", (actor, except_day))]

    @staticmethod
    def unpack(row):
        result = dict(row)
        result['items'] = json.loads(result['items'])
        return result

    def get(self, actor, day):
        with self.store.db() as db:
            db.execute('INSERT OR IGNORE INTO daily_drafts(actor,date) VALUES (?,?)', (actor, day))
            return self.unpack(db.execute('SELECT * FROM daily_drafts WHERE actor=? AND date=?', (actor, day)).fetchone())

    def edited(self, actor, key):
        with self.store.db() as db:
            row = db.execute('SELECT result FROM daily_edits WHERE id=? AND actor=?', (key, actor)).fetchone()
            return json.loads(row['result']) if row else None

    def save(self, actor, revision, key, day, items, *, from_day=None):
        source = from_day or day
        with self.store.db() as db:
            db.execute('BEGIN IMMEDIATE')
            existing = db.execute('SELECT result FROM daily_edits WHERE id=? AND actor=?', (key, actor)).fetchone()
            if existing:
                return json.loads(existing['result'])
            row = db.execute('SELECT * FROM daily_drafts WHERE actor=? AND date=?', (actor, source)).fetchone()
            if not row or row['revision'] != revision or row['locked_by']:
                raise Rejected('清单已在其他卡片中更新，请重新打开变动清单。')
            if source != day:
                db.execute('INSERT OR IGNORE INTO daily_drafts(actor,date) VALUES (?,?)', (actor, day))
                target = db.execute('SELECT * FROM daily_drafts WHERE actor=? AND date=?', (actor, day)).fetchone()
                if target['locked_by'] or json.loads(target['items']):
                    raise Rejected('目标日期已有待处理清单，请从每日更新分别打开。')
                db.execute("UPDATE daily_drafts SET items='[]',revision=revision+1 WHERE actor=? AND date=?",
                           (actor, source))
            db.execute('UPDATE daily_drafts SET items=?,revision=revision+1 WHERE actor=? AND date=?',
                       (encode(items), actor, day))
            result = self.unpack(db.execute('SELECT * FROM daily_drafts WHERE actor=? AND date=?', (actor, day)).fetchone())
            db.execute('INSERT INTO daily_edits VALUES (?,?,?)', (key, actor, encode(result)))
            return result

    def prune(self, limit=500):
        """Drop saved edit results whose command is gone and can never be retried.

        Commit records are recovery state for confirmed updates and are kept.
        """
        with self.store.db() as db:
            db.execute('BEGIN IMMEDIATE')
            return db.execute("""
                DELETE FROM daily_edits WHERE id IN (
                    SELECT id FROM daily_edits WHERE id NOT IN (SELECT id FROM commands)
                    AND (id NOT LIKE '%!_date' ESCAPE '!'
                         OR substr(id,1,length(id)-5) NOT IN (SELECT id FROM commands))
                    LIMIT ?)""", (limit,)).rowcount

    def commit(self, actor, key):
        with self.store.db() as db:
            row = db.execute('SELECT * FROM daily_commits WHERE id=? AND actor=?', (key, actor)).fetchone()
            return {**dict(row), 'preview': json.loads(row['preview'])} if row else None

    def begin(self, actor, revision, key, preview):
        day = preview['date']
        with self.store.db() as db:
            db.execute('BEGIN IMMEDIATE')
            previous = db.execute('SELECT * FROM daily_commits WHERE id=? AND actor=?', (key, actor)).fetchone()
            if previous:
                return {**dict(previous), 'preview': json.loads(previous['preview'])}
            row = db.execute('SELECT * FROM daily_drafts WHERE actor=? AND date=?', (actor, day)).fetchone()
            if not row or row['revision'] != revision or row['locked_by']:
                raise Rejected('变动清单已改变，请重新核对后确认。')
            db.execute('UPDATE daily_drafts SET locked_by=? WHERE actor=? AND date=?', (key, actor, day))
            db.execute('INSERT INTO daily_commits(id,actor,revision,preview) VALUES (?,?,?,?)',
                       (key, actor, revision, encode(preview)))
            return {'id': key, 'actor': actor, 'revision': revision, 'preview': preview, 'status': 'pending'}

    def complete(self, actor, key):
        with self.store.db() as db:
            db.execute('BEGIN IMMEDIATE')
            db.execute("UPDATE daily_drafts SET items='[]',revision=revision+1,locked_by='' WHERE actor=? AND locked_by=?",
                       (actor, key))
            db.execute("UPDATE daily_commits SET status='complete' WHERE actor=? AND id=?", (actor, key))

    def release_unwritten(self, actor, key):
        """Only called after the financial adapter confirms no write was prepared."""
        with self.store.db() as db:
            db.execute('BEGIN IMMEDIATE')
            db.execute("UPDATE daily_drafts SET locked_by='' WHERE actor=? AND locked_by=?", (actor, key))
            db.execute("UPDATE daily_commits SET status='rejected' WHERE actor=? AND id=?", (actor, key))
