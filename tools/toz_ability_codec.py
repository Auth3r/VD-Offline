"""Recovered nonempty Ability wire and explicitly reviewed local initialization.

The two source DefaultGet flags support a bounded local engineering policy,
not reconstruction of unknown official server grant rules or progress.
"""
import json
from pathlib import Path
import struct

POLICY='local-fiona-default-skills-v1'
IMAGE_SHA='05b8d5f7994261f0641d7dd4d7bf2da1c090a8128b22d05e391bb49de79de437'
ROOT=Path(__file__).resolve().parents[1]
SEED=ROOT/'artifacts/reverse-cases/CASE-20261122-01/analysis/local-initial-ability-seed-v1.json'


def encode_initial_ability_pack(character_type,slot_ids):
    if type(character_type) is not int or character_type not in (1,2,3,4):raise ValueError('Reviewed playable CharacterType required')
    if not isinstance(slot_ids,tuple) or not 0<len(slot_ids)<=64 or len(set(slot_ids))!=len(slot_ids):raise ValueError('Explicit distinct initial slot IDs required')
    if any(type(value) is not int or not 0<value<=0x7fffffffffffffff for value in slot_ids):raise ValueError('Initial slot ID bounds')
    # AbilityInfo date format1, value0 exactly as native default constructor.
    infos=b''.join(bytes.fromhex('00428af159')+struct.pack('<QIQ',slot_id,1,0) for slot_id in slot_ids)
    character=(bytes.fromhex('00341c8138')+struct.pack('<IBI',character_type,0,len(slot_ids))+infos)
    return bytes.fromhex('0087e5e55a0001000000')+character


def load_initial_ability_policy(path=SEED):
    path=Path(path).resolve()
    if path!=SEED.resolve():raise ValueError('Only the reviewed project ability seed may be loaded')
    if path.stat().st_size>16384:raise ValueError('Initial ability seed too large')
    seed=json.loads(path.read_text(encoding='utf-8'))
    if seed.get('policy')!=POLICY or seed.get('character_type')!=2 or seed.get('source_image_sha256')!=IMAGE_SHA:
        raise ValueError('Ability policy identity mismatch')
    if seed.get('source_table_cache_rva')!='0xb0fb778' or seed.get('source_table_rows')!=125 or seed.get('create_date')!=0 or seed.get('official_grant_rule_restored') is not False:
        raise ValueError('Ability policy source metadata mismatch')
    digest=seed.get('source_catalog_sha256','')
    if len(digest)!=64 or any(c not in '0123456789abcdef' for c in digest):raise ValueError('Source evidence digest required')
    slots=seed.get('slots',[])
    if [r.get('slot_id') for r in slots]!=[20000,20400]:raise ValueError('Reviewed Type2 defaults changed; explicit new policy required')
    for row in slots:
        raw=bytes.fromhex(row['raw_row'])
        if len(raw)!=0x88 or raw[0x18]!=2 or raw[0x40]!=1 or raw[0x41]!=0:raise ValueError('Initial ability row flag mismatch')
        if struct.unpack_from('<Q',raw,0x10)[0]!=row['slot_id'] or struct.unpack_from('<Q',raw,0x48)[0]!=row['reference_id'] or row['reference_id']!=row['slot_id']:raise ValueError('Ability source ID mismatch')
        if struct.unpack_from('<i',raw,0x50)[0]!=0 or struct.unpack_from('<i',raw,0x60)[0]!=0 or any(struct.unpack_from('<q',raw,offset)[0]!=0 for offset in (0x68,0x70,0x80)):raise ValueError('Conditional or paid ability is outside the initial policy')
    ids=tuple(r['slot_id'] for r in slots)
    return {'policy':POLICY,'character_type':2,'slot_ids':ids,'source_sha256':digest,'pack':encode_initial_ability_pack(2,ids)}
