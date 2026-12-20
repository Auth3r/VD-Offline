"""Read-only Story SQL/Entry prefix consistency, without choosing progression.

Only the sourced nonnull StoryLine Goal category and StoryLine list are parsed.
Other Entry components remain opaque. This is not a transition/Goal-cause audit.
"""
from toz_character_codec import Reader
from toz_entry_codec import validate_enter_result_identity
from toz_story_codec import GOAL_PROGRESS_PACK,GOAL_PROGRESS,STORY_PACK,STORY
from run_control import require_run

MAX_ENTRIES=128


def decode_entry_story_prefix(response,*,sid,level_id):
    """Return precise component boundaries and values; never scan substrings."""
    validate_enter_result_identity(response,sid=sid,level_id=level_id)
    r=Reader(response)
    r.take(25)
    goal_start=r.position
    r.typed(GOAL_PROGRESS_PACK)
    if r.take(1)!=b'\0':raise ValueError('Unreviewed Goal category map marker')
    categories=r.u32()
    if categories not in (0,1):raise ValueError('Only empty or StoryLine Goal category reviewed')
    goals=[]
    if categories:
        if r.u32()!=1:raise ValueError('Unreviewed Goal category; no safe component boundary')
        if r.take(1)!=b'\0':raise ValueError('Unreviewed Goal list marker')
        count=r.u32()
        if not 0<count<=MAX_ENTRIES:raise ValueError('Goal list outside reviewed nonempty bound')
        seen=set()
        for _ in range(count):
            r.typed(GOAL_PROGRESS)
            if r.u32()!=1:raise ValueError('Unreviewed Goal item category')
            goal_id=r.u64();value=r.u64();done=r.take(1)
            if not goal_id or goal_id in seen or value>0xffffffff or done not in (b'\0',b'\1'):
                raise ValueError('Invalid/duplicate Goal prefix item')
            if r.u32()!=1:raise ValueError('Unreviewed Goal date format')
            expiry=r.u64();seen.add(goal_id)
            goals.append((goal_id,value,done==b'\1',expiry))
    story_start=r.position
    r.typed(STORY_PACK)
    if r.take(1)!=b'\0':raise ValueError('Unreviewed Story list marker')
    count=r.u32()
    if count>MAX_ENTRIES:raise ValueError('Story list outside reviewed bound')
    stories=[];seen=set()
    for _ in range(count):
        r.typed(STORY)
        story_id=r.u64();state=r.u32();phase_id=r.u64()
        if not story_id or story_id in seen or state not in (0,1,2):
            raise ValueError('Invalid/duplicate Story prefix item')
        seen.add(story_id);stories.append((story_id,state,phase_id))
    return {'goals':tuple(goals),'stories':tuple(stories),
        'goal_start':goal_start,'story_start':story_start,'story_end':r.position,
        'goal_component':response[goal_start:story_start],
        'story_component':response[story_start:r.position],
        'full_entry_validated':False,'goal_counts_or_transition_causes_validated':False}


def validate_saved_story_prefix(store,*,uid,sid,response,level_id):
    """Refuse mixed SQL/Entry Story versions during normal saved Entry replay.

    Uses a consistent read transaction and independently owned SID. No SQL,
    Entry, initialization, Goal count or other state is repaired by this check.
    """
    require_run()
    prefix=decode_entry_story_prefix(response,sid=sid,level_id=level_id)
    db=store.connection;own_transaction=not db.in_transaction
    if own_transaction:db.execute('BEGIN')
    try:
        if db.execute('SELECT local_uid FROM local_characters WHERE sid=?',(sid,)).fetchone()!=(store.uid(uid),):
            raise ValueError('Story replay requires independently owned SID')
        current=db.execute('SELECT level_id,response FROM local_entry_snapshots WHERE sid=?',(sid,)).fetchone()
        if current is None or current!=(str(level_id),response):
            raise ValueError('Current saved Entry changed before Story replay validation')
        tables={row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name IN ('local_story_states','local_story_initializations')")}
        if tables and len(tables)!=2:raise ValueError('Story initialization/state schema pair incomplete')
        rows=() if not tables else tuple(db.execute('SELECT story_id,state,phase_id FROM local_story_states WHERE sid=? ORDER BY story_id',(sid,)))
        if tables:
            initialized=db.execute('SELECT 1 FROM local_story_initializations WHERE sid=?',(sid,)).fetchone() is not None
            if initialized!=bool(rows):raise ValueError('Story initialization/current rows incomplete')
        if tuple(sorted(prefix['stories']))!=rows:
            raise ValueError('Saved Story SQL and Entry components differ; reviewed atomic migration required')
        if own_transaction:db.commit()
        return {'status':'story_rows_and_entry_prefix_consistent','story_count':len(rows),
            'goal_items_parsed':len(prefix['goals']),'full_entry_validated':False,
            'goal_counts_or_transition_causes_validated':False,'state_changed':False}
    except BaseException:
        if own_transaction:db.rollback()
        raise
