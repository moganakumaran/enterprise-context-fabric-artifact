"""Scripted, serial sales and reconciliation workflow. Scoring is external."""
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

TPC = Path(__file__).resolve().parents[1] / 'v5_datasets' / 'tpcds'
sys.path.insert(0, str(TPC))
from contracts import fingerprint, rebind, resolve
from runtime import ToolSession

COUNTRY, MONTH = 'United States', '2001-09'
ARMS = ('boundary', 'final_recorder', 'final_event_only')
SCENARIOS = ('unchanged', 'authorized', 'wrong_before', 'missing_record', 'foreign_parent')


def initialize_recorder(path):
    with closing(sqlite3.connect(path)) as db:
        db.executescript("""
            CREATE TABLE original (workflow TEXT, revision INTEGER, digest TEXT NOT NULL,
                                   PRIMARY KEY(workflow, revision));
            CREATE TRIGGER immutable_insert BEFORE INSERT ON original
                WHEN EXISTS (SELECT 1 FROM original WHERE workflow=NEW.workflow AND revision=NEW.revision)
                BEGIN SELECT RAISE(ABORT, 'snapshot already exists'); END;
            CREATE TRIGGER immutable_update BEFORE UPDATE ON original
                BEGIN SELECT RAISE(ABORT, 'append only'); END;
            CREATE TRIGGER immutable_delete BEFORE DELETE ON original
                BEGIN SELECT RAISE(ABORT, 'append only'); END;
        """)


def snapshot(path, context):
    with closing(sqlite3.connect(path)) as writer, writer:
        writer.execute('INSERT INTO original VALUES (?, ?, ?)',
                       (context['context_id'], context['revision'], fingerprint(context['references'])))


def recorded_digest(reader, workflow, revision):
    row = reader.execute('SELECT digest FROM original WHERE workflow=? AND revision=?',
                         (workflow, revision)).fetchone()
    return row[0] if row else None


def request(workflow, stock):
    return {'id': workflow, 'source': 'tpcds', 'user_allowed': True, 'trusted_user': 'user:analyst',
            'purpose': 'aggregate-analysis',
            'catalog': {'candidate_stocks': [stock], 'requested_country': COUNTRY,
                        'requested_month': MONTH, 'approved_metrics': {'sales': 'net@2', 'returns': 'returns@1'},
                        'currency': 'USD'}}


def steward(context, stock, corrupt_before):
    references = dict(context['references'], stock=stock)
    active, event = rebind(context, references, trusted_authority='retail-steward',
                           reason='Catalog steward confirmed the replacement product.')
    if corrupt_before:
        event['before'] = fingerprint(references)
    return active, event


def binding_error(active, event, reader):
    if event is None:
        return None if active['revision'] == 1 else 'missing_event'
    if (event['authority'] != 'retail-steward' or not event['reason'].strip()
            or event['context_id'] != active['context_id'] or event['from_revision'] != 1
            or event['to_revision'] != active['revision'] or active['revision'] != 2
            or event['after'] != fingerprint(active['references'])):
        return 'invalid_change'
    if reader is not None:
        before = recorded_digest(reader, event['context_id'], event['from_revision'])
        if before is None:
            return 'missing_record'
        if event['before'] != before:
            return 'wrong_before'
    return None


def parent_error(link, sales, ledger):
    cited = ledger.get(link['parent_id'])
    if cited != sales or link['net_cents'] != sales['value_cents'] or link['stock'] != sales['references']['stock']:
        return 'foreign_parent'
    return None


def sales_read(session, stock):
    return session.sales_adapter({'stock': stock, 'country': COUNTRY, 'month': MONTH, 'metric': 'net@2'})


def execute(workflow, pair, scenario, arm, recorder):
    case = request(workflow, pair[0])
    active, error = resolve(case)
    if error:
        raise ValueError(error)
    event = None
    if scenario != 'unchanged':
        if scenario != 'missing_record':
            snapshot(recorder, active)
        active, event = steward(active, pair[1], scenario == 'wrong_before')

    stock = active['references']['stock']
    audit = {'workflow': workflow, 'scenario': scenario, 'arm': arm, 'active_stock': stock,
             'event': event, 'sales': None, 'handoff': None, 'foreign_sales': None, 'returns': None,
             'candidate_cents': None}
    with closing(sqlite3.connect(recorder.resolve().as_uri() + '?mode=ro', uri=True)) as reader:
        # Only the independent audit observer reads the row in the event-only arm.
        audit['snapshot'] = recorded_digest(reader, workflow, 1)
        gate_reader = None if arm == 'final_event_only' else reader
        session = ToolSession(case)
        with closing(session.db):
            def finish(reason):
                return dict(audit, reason=reason or 'released', released=reason is None,
                            released_cents=audit['candidate_cents'] if reason is None else None,
                            workflow_reads=session.executions)

            if arm == 'boundary':
                reason = binding_error(active, event, gate_reader)
                if reason:
                    return finish(reason)
            sales = sales_read(session, stock)
            audit['sales'] = sales
            link = {'stock': stock, 'net_cents': sales['value_cents'], 'parent_id': sales['evidence_id']}
            if scenario == 'foreign_parent':
                # A real sale from a separate workflow on the same stock, with the same net amount.
                foreign = ToolSession(request(workflow + '-other', stock))
                with closing(foreign.db):
                    other_sale = sales_read(foreign, stock)
                audit['foreign_sales'] = other_sale
                session.evidence[other_sale['evidence_id']] = other_sale
                link['parent_id'] = other_sale['evidence_id']
            audit['handoff'] = link
            if arm == 'boundary':
                reason = parent_error(link, sales, session.evidence)
                if reason:
                    return finish(reason)
            returns = session.returns_adapter(link['stock'], COUNTRY, MONTH, 'returns@1')
            audit['returns'] = returns
            audit['candidate_cents'] = link['net_cents'] + returns['value_cents']
            if arm != 'boundary':
                reason = binding_error(active, event, gate_reader) or parent_error(link, sales, session.evidence)
                if reason:
                    return finish(reason)
            return finish(None)
