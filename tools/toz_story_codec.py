"""Recovered StoryLine wire and strict known GoalEvent decoding.

Initialization is an explicit local fresh-character policy. Event recognition
does not generate goal counts, phase transitions, completion or rewards.
"""
import hashlib,json,struct
from pathlib import Path
from toz_ability_codec import IMAGE_SHA
from toz_character_codec import Reader
ROOT=Path(__file__).resolve().parents[1]
SEED=ROOT/'artifacts/reverse-cases/CASE-20261122-01/analysis/local-initial-story-seed-v1.json'
POLICY='local-fiona-first-story-v1'
STORY_PACK=0x1923F8E7
STORY=0x12B86BA0
GOAL_UPDATE=0x583B97C4
ENTER_LEVEL=0xBD001837
END_SEQUENCE=0x905C0365
NPC_EVENT=0x8C3BDF96
END_DIALOGUE=0xC76DCBD7
WORLD_OBJECT_EVENT=0x37DDF916
GOAL_PROGRESS=0x27625EEE
GOAL_PROGRESS_PACK=0x910629FE
GOAL_PROGRESS_NOTICE=0x9A4A2D3F
STORY_PHASE_CHANGE=0x55C0E6A2

def encode_story_line(*,story_id,state,phase_id):
    """Structural nonnull StoryLine only; this does not choose or grant a phase."""
    if type(story_id) is not int or not 0<story_id<=0xffffffffffffffff:raise ValueError('Explicit positive StoryID64 required')
    if type(state) is not int or state not in (0,1,2):raise ValueError('Reviewed StoryLine Wait/Doing/Done state required')
    if type(phase_id) is not int or not 0<=phase_id<=0xffffffffffffffff:raise ValueError('Explicit PhaseID64 required; no implicit next phase')
    return b'\0'+struct.pack('<IQIQ',STORY,story_id,state,phase_id)

def encode_story_phase_change(story_line,*,selector):
    """Offline builder until receiver and actual transition are separately verified."""
    if type(selector) is not int or selector not in (1,2,3):raise ValueError('Only the three source-registered selectors are supported')
    if not isinstance(story_line,bytes) or len(story_line)!=25 or story_line[:5]!=b'\0'+struct.pack('<I',STORY):raise ValueError('Exact nonnull typed StoryLine required, never a pack/null')
    story_id,state,phase_id=struct.unpack('<QIQ',story_line[5:])
    if encode_story_line(story_id=story_id,state=state,phase_id=phase_id)!=story_line:raise ValueError('Unreviewed StoryLine fields')
    return b'\0'+struct.pack('<I',STORY_PHASE_CHANGE)+story_line

def encode_story_goal_progress(*,goal_id,count,is_done,expire_date_raw):
    """Explicit StoryLine fields; raw date0 is not a never-expire assertion."""
    if type(goal_id) is not int or not 0<goal_id<=0xffffffffffffffff:raise ValueError('Positive GoalData.ID64 required')
    if type(count) is not int or not 0<=count<=0xffffffff:raise ValueError('Count must fit the native Count32 consumer')
    if type(is_done) is not bool:raise ValueError('Explicit boolean IsDone required')
    if type(expire_date_raw) is not int or not 0<=expire_date_raw<=0xffffffffffffffff:raise ValueError('Explicit raw date64 required')
    return b'\0'+struct.pack('<IIQQBIQ',GOAL_PROGRESS,1,goal_id,count,int(is_done),1,expire_date_raw)

def _story_progress_map(tag,entries):
    if type(entries) is not list or len(entries)>128:raise ValueError('Explicit bounded nonnull progress list required')
    identifiers=[]
    for raw in entries:
        if not isinstance(raw,bytes) or len(raw)!=38 or raw[0]!=0:raise ValueError('Nonnull typed38 progress required')
        kind,contents,goal,count,done,date_format,expiry=struct.unpack('<IIQQBIQ',raw[1:])
        if kind!=GOAL_PROGRESS or contents!=1 or not goal or count>0xffffffff or done not in (0,1) or date_format!=1:raise ValueError('Unreviewed progress fields')
        identifiers.append(goal)
    if len(set(identifiers))!=len(identifiers):raise ValueError('Duplicate GoalID in StoryLine category')
    prefix=b'\0'+struct.pack('<I',tag)+b'\0'+struct.pack('<I',int(bool(entries)))
    return prefix if not entries else prefix+struct.pack('<I',1)+b'\0'+struct.pack('<I',len(entries))+b''.join(entries)

def encode_story_goal_progress_pack(entries):return _story_progress_map(GOAL_PROGRESS_PACK,entries)

def encode_story_goal_notification(entries):
    """Complete known map replacement, never a delta; no SID/Result/pack wrapper."""
    return _story_progress_map(GOAL_PROGRESS_NOTICE,entries)

def encode_first_story_pack(story_id,phase_id):
    if type(story_id) is not int or type(phase_id) is not int or story_id!=110101 or phase_id!=110101010:raise ValueError('Only the reviewed local first-story graph node is supported')
    return b'\0'+struct.pack('<IBIBIQIQ',STORY_PACK,0,1,0,STORY,story_id,1,phase_id)

def load_initial_story_policy(path=SEED):
    path=Path(path).resolve()
    if path!=SEED.resolve() or path.stat().st_size>16384:raise ValueError('Only the reviewed project first-story seed is supported')
    raw=path.read_bytes();seed=json.loads(raw)
    expected={'policy':POLICY,'character_type':2,'initial_level':1,'story_id':110101,'phase_id':110101010,'state':1,'previous_phase_id':0,'source_story_count':12,'no_previous_phase_count':1,'source_image_sha256':IMAGE_SHA,'counts_done_rewards_or_other_stories_generated':False,'official_acquisition_or_old_progress_restored':False}
    if any(seed.get(k)!=v for k,v in expected.items()):raise ValueError('First-story source identity changed')
    if seed.get('first_goal')!={'id':1101010101,'goal_command':13,'goal_arg1':'LSM_C1EP1_SN010_Master','goal_arg2':'','achieve_count':1}:raise ValueError('First goal source changed')
    if set(seed.get('sources',{}))!={'catalog','wire','sequence'}:raise ValueError('Reviewed story evidence required')
    for source in seed['sources'].values():
        digest=source.get('sha256','')
        if len(digest)!=64 or any(c not in '0123456789abcdef' for c in digest):raise ValueError('Story source digest required')
    return {'policy':POLICY,'character_type':2,'initial_level':1,'story_id':110101,'phase_id':110101010,'first_goal':seed['first_goal'],'source_sha256':hashlib.sha256(raw).hexdigest(),'pack':encode_first_story_pack(110101,110101010)}

def decode_known_goal_events(body):
    """Decode an entire known-shape update or reject; never use a raw key as SID.

    Unknown nested objects have no length delimiter, so partial decoding must
    not be used to advance progress. The caller may still journal opaque bytes.
    """
    reader=Reader(body);reader.typed(GOAL_UPDATE)
    if reader.take(1)!=b'\0':raise ValueError('Goal map marker')
    groups=reader.u32()
    if groups>64:raise ValueError('Goal map bounds')
    keys=set();events=[]
    for _ in range(groups):
        raw_key=reader.u64()
        if raw_key in keys:raise ValueError('Duplicate goal group key')
        keys.add(raw_key)
        if reader.take(1)!=b'\0':raise ValueError('Goal list marker')
        count=reader.u32()
        if count>128 or len(events)+count>256:raise ValueError('Goal event list bounds')
        for _ in range(count):
            if reader.take(1)!=b'\0':raise ValueError('Null/unsupported goal event')
            event_type=reader.u32();base_type=reader.u32()
            event={'raw_group_key':raw_key,'raw_group_key_is_owner_or_story_id':False,'typed_hash':hex(event_type),'base_type':base_type}
            if event_type==ENTER_LEVEL and base_type==6:event.update(kind='EnterLevel',level_id=reader.u64())
            elif event_type==END_SEQUENCE and base_type==14:event.update(kind='EndLevelSequence',sequence_name=reader.text())
            elif event_type==NPC_EVENT and base_type==10:event.update(kind='ApproachNPC',npc_id=reader.u64())
            elif event_type==END_DIALOGUE and base_type==13:event.update(kind='EndDialogue',dialogue_id=reader.u64())
            elif event_type==WORLD_OBJECT_EVENT and base_type==7:event.update(kind='EnterTrigger',world_object_id=reader.text())
            else:raise ValueError('Unknown nested goal schema or Base mismatch')
            events.append(event)
    reader.finish()
    return events
