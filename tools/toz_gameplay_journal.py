"""Durable local intake of ONLY MonsterKilled/GoalEventUpdate gameplay bodies.

Not a reward calculator or a progress restoration implementation. EnterLevel,
EndLevelSequence, ApproachNPC, EndDialogue and EnterTrigger have strict typed fact decoders; unknown nested objects
remain opaque. Facts retain the raw group key without treating it as an owner.
Authentication packets, session keys and tokens are never accepted here.
"""
import hashlib
import sqlite3
import struct
from datetime import datetime, timezone
from pathlib import Path

from run_control import require_run

STATE = Path(__file__).resolve().parents[1] / 'artifacts/reverse-cases/CASE-20261122-01/runtime-state'
MONSTER_KILLED = 0xA9734E01
GOAL_EVENT_UPDATE = 0x583B97C4


def gameplay_metadata(outer_id, body):
    if not isinstance(body, bytes) or not 5 <= len(body) <= 65536:
        raise ValueError('Gameplay body is outside local bounds')
    if outer_id not in (MONSTER_KILLED, GOAL_EVENT_UPDATE):
        raise ValueError('Only the two identified gameplay event types may be journaled')
    if body[:5] != b'\x00' + struct.pack('<I', outer_id):
        raise ValueError('Gameplay body type does not match its outer ID')
    if outer_id == MONSTER_KILLED:
        if len(body) != 9:
            raise ValueError('MonsterKilled must contain exactly one uint32')
        return {'kind': 'MonsterKilled', 'body_bytes': 9}
    if len(body) < 10 or body[5] != 0:
        raise ValueError('Unsupported GoalEvents map marker')
    count = struct.unpack_from('<i', body, 6)[0]
    if not 0 <= count <= 4096 or (count == 0 and len(body) != 10):
        raise ValueError('GoalEvents map count is outside local bounds')
    if len(body) < 10 + 13 * count:
        raise ValueError('Truncated GoalEvents map entry prefix')
    if count:
        if body[18] != 0 or struct.unpack_from('<i', body, 19)[0] < 0:
            raise ValueError('Invalid first GoalEvents list prefix')
    return {'kind': 'GoalEventUpdate', 'body_bytes': len(body),
            'map_entries': count, 'nested_events_decoded': False}


class GameplayJournal:
    def __init__(self, path):
        require_run()
        path = Path(path).resolve()
        if not path.is_relative_to(STATE.resolve()) or path.suffix != '.sqlite3':
            raise ValueError('Gameplay journal must remain inside the F-drive case runtime-state directory')
        path.parent.mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(path, timeout=5)
        self.connection.execute('PRAGMA journal_mode=WAL')
        self.connection.execute('PRAGMA synchronous=FULL')
        self.connection.execute('''CREATE TABLE IF NOT EXISTS gameplay_intake (
            id INTEGER PRIMARY KEY, time_utc TEXT NOT NULL, local_uid TEXT NOT NULL,
            local_session TEXT NOT NULL, message_type INTEGER NOT NULL,
            body BLOB NOT NULL, body_sha256 TEXT NOT NULL)''')
        self.connection.execute('''CREATE TABLE IF NOT EXISTS gameplay_goal_facts (
            journal_id INTEGER NOT NULL,event_index INTEGER NOT NULL,
            raw_group_key TEXT NOT NULL,typed_hash INTEGER NOT NULL,base_type INTEGER NOT NULL,
            kind TEXT NOT NULL,level_id TEXT,sequence_name TEXT,
            PRIMARY KEY(journal_id,event_index))''')
        # Keep the original eight-column fact table compatible with the live
        # older observer. An additive child table holds the new NPC payload.
        self.connection.execute('''CREATE TABLE IF NOT EXISTS gameplay_goal_npcs (
            journal_id INTEGER NOT NULL,event_index INTEGER NOT NULL,npc_id TEXT NOT NULL,
            PRIMARY KEY(journal_id,event_index))''')
        self.connection.execute('''CREATE TABLE IF NOT EXISTS gameplay_goal_dialogues (
            journal_id INTEGER NOT NULL,event_index INTEGER NOT NULL,dialogue_id TEXT NOT NULL,
            PRIMARY KEY(journal_id,event_index))''')
        self.connection.execute('''CREATE TABLE IF NOT EXISTS gameplay_goal_world_objects (
            journal_id INTEGER NOT NULL,event_index INTEGER NOT NULL,world_object_id TEXT NOT NULL,
            PRIMARY KEY(journal_id,event_index))''')
        self.connection.execute('''CREATE TABLE IF NOT EXISTS gameplay_goal_decode_audit (
            journal_id INTEGER PRIMARY KEY,body_sha256 TEXT NOT NULL,
            decoder_policy TEXT NOT NULL,fact_count INTEGER NOT NULL,decoded_utc TEXT NOT NULL)''')
        self.connection.commit()

    def _store_goal_facts(self,event_id,facts,*,strict_existing=False):
        expected=[(event_id,index,str(f['raw_group_key']),int(f['typed_hash'],16),f['base_type'],f['kind'],str(f['level_id']) if 'level_id' in f else None,f.get('sequence_name')) for index,f in enumerate(facts)]
        old=self.connection.execute('SELECT * FROM gameplay_goal_facts WHERE journal_id=? ORDER BY event_index',(event_id,)).fetchall()
        if (old or strict_existing) and old!=expected:raise ValueError('Existing decoded facts disagree; no silent rewrite')
        if not old:
            self.connection.executemany('INSERT INTO gameplay_goal_facts(journal_id,event_index,raw_group_key,typed_hash,base_type,kind,level_id,sequence_name) VALUES(?,?,?,?,?,?,?,?)',expected)
        npcs=[(event_id,index,str(f['npc_id'])) for index,f in enumerate(facts) if 'npc_id' in f]
        old_npcs=self.connection.execute('SELECT * FROM gameplay_goal_npcs WHERE journal_id=? ORDER BY event_index',(event_id,)).fetchall()
        if (old_npcs or strict_existing) and old_npcs!=npcs:raise ValueError('Existing NPC facts disagree; no silent rewrite')
        if not old_npcs:self.connection.executemany('INSERT INTO gameplay_goal_npcs VALUES(?,?,?)',npcs)
        dialogues=[(event_id,index,str(f['dialogue_id'])) for index,f in enumerate(facts) if 'dialogue_id' in f]
        old_dialogues=self.connection.execute('SELECT * FROM gameplay_goal_dialogues WHERE journal_id=? ORDER BY event_index',(event_id,)).fetchall()
        if (old_dialogues or strict_existing) and old_dialogues!=dialogues:raise ValueError('Existing dialogue facts disagree; no silent rewrite')
        if not old_dialogues:self.connection.executemany('INSERT INTO gameplay_goal_dialogues VALUES(?,?,?)',dialogues)
        world_objects=[(event_id,index,f['world_object_id']) for index,f in enumerate(facts) if 'world_object_id' in f]
        old_world_objects=self.connection.execute('SELECT * FROM gameplay_goal_world_objects WHERE journal_id=? ORDER BY event_index',(event_id,)).fetchall()
        if (old_world_objects or strict_existing) and old_world_objects!=world_objects:raise ValueError('Existing world-object facts disagree; no silent rewrite')
        if not old_world_objects:self.connection.executemany('INSERT INTO gameplay_goal_world_objects VALUES(?,?,?)',world_objects)

    def decode_committed_goal(self,event_id):
        """Add source-backed facts for one immutable intake; never grant progress."""
        require_run()
        if type(event_id) is not int or event_id<=0:raise ValueError('Explicit committed journal ID required')
        self.connection.execute('BEGIN IMMEDIATE')
        try:
            row=self.connection.execute('SELECT message_type,body,body_sha256 FROM gameplay_intake WHERE id=?',(event_id,)).fetchone()
            if row is None or row[0]!=GOAL_EVENT_UPDATE:raise ValueError('Existing Goal intake required')
            if hashlib.sha256(row[1]).hexdigest()!=row[2]:raise ValueError('Immutable intake hash differs')
            from toz_story_codec import decode_known_goal_events
            facts=decode_known_goal_events(row[1])
            if not facts:raise ValueError('No known facts to decode')
            decoder_policy='typed-enter-sequence-approach-dialogue-v2' if any(f['kind']=='EndDialogue' for f in facts) else 'typed-enter-sequence-approach-v1'
            if any(f['kind']=='EnterTrigger' for f in facts):decoder_policy='typed-enter-sequence-approach-dialogue-world-object-v3'
            expected=(row[2],decoder_policy,len(facts))
            prior=self.connection.execute('SELECT body_sha256,decoder_policy,fact_count FROM gameplay_goal_decode_audit WHERE journal_id=?',(event_id,)).fetchone()
            if prior is not None and prior!=expected:raise ValueError('Decode audit differs; reviewed migration required')
            self._store_goal_facts(event_id,facts,strict_existing=prior is not None)
            if prior is None:self.connection.execute('INSERT INTO gameplay_goal_decode_audit VALUES(?,?,?,?,?)',(event_id,*expected,datetime.now(timezone.utc).isoformat()))
            self.connection.commit()
            return {'journal_event_id':event_id,'known_goal_event_count':len(facts),'known_goal_event_kinds':[f['kind'] for f in facts],'reused':prior is not None,'raw_intake_unchanged':True,'counts_done_rewards_generated':False}
        except BaseException:
            self.connection.rollback();raise

    def append(self, *, local_uid, local_session, outer_id, body):
        require_run()
        metadata = gameplay_metadata(outer_id, body)
        facts=[]
        if outer_id==GOAL_EVENT_UPDATE:
            from toz_story_codec import decode_known_goal_events
            try:
                facts=decode_known_goal_events(body)
                metadata.update(nested_events_decoded=True,known_goal_event_count=len(facts),known_goal_event_kinds=[f['kind'] for f in facts])
            except ValueError:
                metadata.update(nested_events_decoded=False,known_goal_event_count=0,nested_decode_status='opaque_unreviewed_schema')
        if type(local_uid) is not int or not 0 <= local_uid <= 0xFFFFFFFFFFFFFFFF:
            raise ValueError('An explicit local UID is required for gameplay intake')
        if not isinstance(local_session, str) or len(local_session) != 32 or any(c not in '0123456789abcdef' for c in local_session):
            raise ValueError('A locally generated diagnostic session is required')
        with self.connection:
            cursor = self.connection.execute('''INSERT INTO gameplay_intake
                (time_utc, local_uid, local_session, message_type, body, body_sha256)
                VALUES (?,?,?,?,?,?)''', (datetime.now(timezone.utc).isoformat(), str(local_uid),
                    local_session, outer_id, body, hashlib.sha256(body).hexdigest()))
            event_id=cursor.lastrowid
            self._store_goal_facts(event_id,facts)
        return {'journal_event_id': event_id, **metadata,
                'rewards_generated': False, 'progress_replay_implemented': False}

    def close(self):
        self.connection.close()
